import copy
import http.server
import json
import queue
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from pathlib import Path

from local_harness.config import RuntimeConfig
from local_harness.models import LMStudioModels, ModelError, ModelManager
from local_harness.model_operations import ACTIVE, ModelOperations
from local_harness.model_transport import AdapterError
from local_harness.runtime import BusyError

GIB = 1024 ** 3
SDK_CONFIG = {"contextLength": 32768, "autoFit": False, "gpu": {"ratio": .22}, "flashAttention": True,
    "evalBatchSize": 2048, "offloadKVCacheToGpu": True, "llamaKCacheQuantizationType": "q8_0",
    "llamaVCacheQuantizationType": "q8_0", "maxParallelPredictions": 1,
    "speculativeDraftMtp": False, "speculativeDraftSimple": False}


def model(key, quantization="Q4_K_M", **extra):
    return {"key": key, "display_name": key, "type": "llm", "format": "gguf",
            "quantization": {"name": quantization}, "max_context_length": 131072,
            "loaded_instances": [], "capabilities": {"reasoning": {"allowed_options": ["off", "on"], "default": "on"}}, **extra}


def instance(identifier, context=32768):
    return {"id": identifier, "config": {"context_length": context}}


def healthy_host():
    return {"available_ram": 16 * GIB, "gpus": [{"available": 6 * GIB}]}


class Backend:
    def __init__(self, models):
        self.models, self.calls = models, []
    def request(self, path, body=None):
        self.calls.append((path, body))
        if path:
            raise AssertionError("Lifecycle mutations must use the SDK, not REST")
        return {"models": copy.deepcopy(self.models)}


class FakeAdapter:
    def __init__(self, backend):
        self.backend, self.calls = backend, []
        self.entered, self.release = threading.Event(), threading.Event()
        self.release.set()
        self.ignore_cancel = False
        self.fail_load = False
        self.server_failure = False
        self.loaded_context = 32768
        self.estimate = {"memory": {"totalBytes": GIB, "totalVramBytes": GIB // 2, "confidence": "high"}, "passesGuardrails": True}
        self.requests = {}
    def call(self, action, **args):
        self.calls.append((action, args))
        if action == 'estimate': return copy.deepcopy(self.estimate)
        if action == 'snapshot':
            return [{"info": {"identifier": i['id'], "modelKey": m['key']},
                     "config": {**SDK_CONFIG, "contextLength": i['config']['context_length'], **i.get('sdk_config', {})}}
                    for m in self.backend.models for i in m['loaded_instances']]
        if action == 'unload':
            for m in self.backend.models: m['loaded_instances'] = [i for i in m['loaded_instances'] if i['id'] != args['identifier']]
            return {"unloaded": args['identifier']}
        if action == 'cancel':
            request = self.requests.get(args['operation_id'])
            if request and not self.ignore_cancel:
                request['cancel'].set(); self.release.set()
            return {"requested": bool(request)}
        raise AssertionError(action)
    def begin(self, action, *, request_id=None, progress=None, **args):
        self.calls.append((action, args)); self.entered.set()
        request_id = request_id or 'rpc-load'
        result, cancel = queue.Queue(), threading.Event()
        self.requests[request_id] = {'cancel': cancel}
        def run():
            if progress: progress(.25)
            self.release.wait(3)
            if cancel.is_set(): result.put({'result': {'outcome': 'cancelled'}}); return
            if self.fail_load: result.put({'error': 'Fixture transport failure'}); return
            if self.server_failure: result.put({'result': {'outcome':'failed','error':'LM Studio rejected the model load'}}); return
            entry = next(m for m in self.backend.models if m['key'] == args['key'])
            entry['loaded_instances'].append(instance(args['identifier'], self.loaded_context))
            result.put({'result': {'outcome': 'loaded'}})
        threading.Thread(target=run, daemon=True).start()
        return request_id, result
    def finish(self, identifier, result, timeout):
        value = result.get(timeout=timeout)
        if 'error' in value: raise AdapterError(value['error'])
        return value['result']
    def close(self): self.release.set()


class Runtime:
    def __init__(self, selected='qode'): self.selected, self.effort = selected, 'medium'
    def status(self): return {'model': self.selected, 'reasoning_effort': self.effort}
    def set_model(self, selected, *, reasoning_effort=None): self.selected, self.effort = selected, reasoning_effort or self.effort


class ModelTests(unittest.TestCase):
    def manager(self, models, **settings):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        backend = Backend(models); adapter = FakeAdapter(backend)
        config = RuntimeConfig(state_dir=temp.name, model_load_timeout=1, model_cancel_grace=1, **settings)
        manager = ModelManager(config, backend, adapter, healthy_host)
        return manager, backend
    def operations(self, manager, selected='qode'):
        operations = ModelOperations(manager, Runtime(selected)); self.addCleanup(operations.close); return operations
    def wait(self, operations, phase=None):
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            value = operations.snapshot()
            if phase and value['phase'] == phase or not phase and value['phase'] not in ACTIVE: return value
            time.sleep(.01)
        self.fail(str(operations.snapshot()))

    def test_backend_quantization_is_not_restricted_and_rest_is_read_only(self):
        manager, backend = self.manager([model('q4'), model('q8', 'Q8_0', loaded_instances=[instance('existing-q8')]), model('embedding', type='embedding')])
        self.assertEqual([m['key'] for m in manager.inventory('qode')['models']], ['q4', 'q8'])
        operations = self.operations(manager); operations.start('q8')
        self.assertEqual(self.wait(operations)['phase'], 'succeeded')
        self.assertEqual(operations.runtime.selected, 'existing-q8')
        self.assertFalse(any(action == 'load' for action, _ in manager.adapter.calls))
        for key in ('embedding', 'missing', [], 'q4\n'):
            with self.assertRaises(ValueError):manager.resolve(key)
        self.assertFalse(any(path for path, _ in backend.calls))

    def test_preferred_native_preset_and_reasoning_controls_share_one_row(self):
        preset = model('preset', capabilities={'reasoning': {'allowed_options': ['off','low','medium','xhigh','on'], 'default':'medium'}})
        manager, _ = self.manager([model('base'), preset], model_aliases={'preset':'base'}, model_load_presets={'base':'preset'})
        rows = manager.inventory('qode')['models']; self.assertEqual(len(rows),1); self.assertEqual(rows[0]['name'],'base')
        operations = self.operations(manager); operations.start('base'); self.assertEqual(self.wait(operations)['phase'],'succeeded')
        self.assertEqual(next(a['key'] for action,a in manager.adapter.calls if action=='load'),'preset')
        self.assertEqual(manager.validate_effort('xhigh', operations.runtime.selected),'xhigh')
        self.assertEqual(len(manager.inventory(operations.runtime.selected)['models']),1)
        self.assertFalse(any('config' in args for action,args in manager.adapter.calls if action=='load'))

    def test_switch_unloads_selected_instance_then_checks_actual_settings(self):
        manager, backend = self.manager([model('old',loaded_instances=[instance('qode')]),model('new')])
        operations = self.operations(manager); operations.start('new'); job=self.wait(operations)
        self.assertEqual(job['phase'],'succeeded'); self.assertEqual(job['previous_key'],'old')
        actions=[a for a,_ in manager.adapter.calls]; self.assertLess(actions.index('unload'),actions.index('load'))
        self.assertTrue(manager.state(operations.runtime.selected)['ready'])
        self.assertEqual(backend.models[0]['loaded_instances'],[])

    def test_memory_warnings_require_review_and_recheck_after_unload(self):
        manager, backend = self.manager([model('old',loaded_instances=[instance('qode')]), model('new')])
        manager.probe=lambda:{'available_ram':3*GIB,'gpus':[{'available':6*GIB}]}
        manager.adapter.estimate['memory']['totalBytes']=4*GIB
        operations=self.operations(manager); operations.start('new'); job=self.wait(operations)
        self.assertEqual(job['phase'],'needs_confirmation'); self.assertTrue(backend.models[0]['loaded_instances'])
        with self.assertRaises(ValueError):operations.start('new',accept_warnings=True)
        operations.start('new',assessment_id=job['assessment']['id'],accept_warnings=True)
        self.assertEqual(self.wait(operations)['phase'],'succeeded')

    def test_cancellation_is_scoped_and_waits_for_loader_completion(self):
        manager, backend=self.manager([model('new')]); manager.adapter.release.clear()
        operations=self.operations(manager); job=operations.start('new'); self.assertTrue(manager.adapter.entered.wait(1))
        with self.assertRaises(ValueError):operations.cancel('stale-id')
        operations.cancel(job['id']); self.assertEqual(self.wait(operations)['phase'],'cancelled')
        self.assertFalse(backend.models[0]['loaded_instances']); self.assertEqual(operations.runtime.selected,'qode')

    def test_cancel_during_verification_cleans_up_only_a_new_owned_instance(self):
        for reuse in (False,True):
            with self.subTest(reuse=reuse):
                existing=[instance('external-instance')] if reuse else []
                manager,backend=self.manager([model('new',loaded_instances=existing)])
                operations=self.operations(manager)
                entered,release=threading.Event(),threading.Event()
                verify=manager.verify_instance;calls=[]
                def delayed_verify(*args,**kwargs):
                    calls.append(True)
                    # Reuse verifies in preflight, then verifies again before adoption.
                    if len(calls)==(2 if reuse else 1):
                        entered.set();release.wait(3)
                    return verify(*args,**kwargs)
                manager.verify_instance=delayed_verify
                job=operations.start('new')
                try:
                    self.assertTrue(entered.wait(1))
                    operations.cancel(job['id'])
                finally:release.set()
                self.assertEqual(self.wait(operations)['phase'],'cancelled')
                self.assertEqual(operations.runtime.selected,'qode')
                self.assertEqual([i['id'] for i in backend.models[0]['loaded_instances']],
                                 ['external-instance'] if reuse else [])
                self.assertEqual(any(a=='unload' for a,_ in manager.adapter.calls),not reuse)

    def test_cancellation_after_atomic_adoption_keeps_completed_outcome(self):
        manager,_=self.manager([model('new')]);operations=self.operations(manager)
        operations.start('new');job=self.wait(operations)
        result=operations.cancel(job['id'])
        self.assertEqual(result['phase'],'succeeded')
        self.assertFalse(result['cancel_requested'])
        self.assertEqual(operations.runtime.selected,job['identifier'])

    def test_cancel_during_verification_takes_precedence_over_profile_mismatch(self):
        manager,backend=self.manager([model('new')]);manager.adapter.loaded_context=8192
        operations=self.operations(manager)
        entered,release=threading.Event(),threading.Event()
        verify=manager.verify_instance
        def delayed_verify(*args,**kwargs):
            entered.set();release.wait(3);return verify(*args,**kwargs)
        manager.verify_instance=delayed_verify
        job=operations.start('new')
        try:
            self.assertTrue(entered.wait(1))
            operations.cancel(job['id'])
        finally:release.set()
        self.assertEqual(self.wait(operations)['phase'],'cancelled')
        self.assertEqual(operations.runtime.selected,'qode')
        self.assertEqual(backend.models[0]['loaded_instances'],[])

    def test_active_save_failure_still_cancels_and_keeps_unresolved_load_reserved(self):
        manager,_=self.manager([model('new')]);adapter=manager.adapter
        adapter.release.clear();adapter.ignore_cancel=True
        manager.probe=lambda:({'available_ram':512*1024**2,'gpus':[]} if adapter.entered.is_set() else healthy_host())
        operations=self.operations(manager)
        replace=Path.replace
        def failed_save(path,target):
            if adapter.entered.is_set():raise OSError('Fixture disk full')
            return replace(path,target)
        try:
            with patch.object(Path,'replace',failed_save):
                operations.start('new');job=self.wait(operations,'unknown')
                self.assertTrue(any(a=='cancel' for a,_ in adapter.calls))
                self.assertTrue(job['cancel_requested'])
                self.assertIn('disk full',job['persistence_error'])
                self.assertIn('Cannot save',job['message'])
                self.assertTrue(operations.busy)
                self.assertEqual(json.loads(operations._record.read_text())['phase'],'loading')
                with self.assertRaises(BusyError):operations.start('new')
                self.assertEqual(sum(a=='load' for a,_ in adapter.calls),1)
        finally:adapter.release.set()

    def test_low_ram_requests_cancellation_and_timeout_stays_unknown(self):
        manager,_=self.manager([model('new')]); manager.adapter.release.clear()
        operations=self.operations(manager); assessment=operations.preflight('new')
        manager.probe=lambda:{'available_ram':512*1024**2,'gpus':[{'available':6*GIB}]}
        # Explicitly review current warnings before attempting the guarded load.
        assessment=operations.preflight('new'); operations.start('new',assessment_id=assessment['id'],accept_warnings=True)
        job=self.wait(operations); self.assertEqual(job['phase'],'cancelled'); self.assertIn('critical',job['cancel_reason'])
        manager.adapter.ignore_cancel=True; manager.adapter.release.clear(); manager.probe=healthy_host
        job=operations.start('new'); self.assertEqual(self.wait(operations, 'unknown')['phase'],'unknown')
        with self.assertRaises(BusyError):operations.start('new')
        operations.reconcile(job['id'],confirm_stopped=True); self.assertFalse(operations.busy)

    def test_failed_load_wrong_profile_and_restart_recovery(self):
        manager,_=self.manager([model('native')],model_load_presets={'native':'native'})
        manager.adapter.loaded_context=8192
        operations=self.operations(manager); operations.start('native'); job=self.wait(operations)
        self.assertEqual(job['phase'],'failed'); self.assertEqual(operations.runtime.selected,'qode')
        self.assertFalse(manager.state(job['identifier'])['ready'])
        operations._update(phase='loading')
        restarted=ModelOperations(manager,Runtime()); self.assertEqual(restarted.snapshot()['phase'],'unknown')
        restarted._update(cancel_requested=True); self.assertEqual(restarted.reconcile(job['id'])['phase'],'cancelled')

    def test_unrelated_models_and_invalid_configuration_have_no_effects(self):
        manager,backend=self.manager([model('new'),model('external',loaded_instances=[instance('other')])])
        operations=self.operations(manager); operations.start('new'); self.assertEqual(self.wait(operations)['phase'],'failed')
        self.assertFalse(any(a in ('load','unload') for a,_ in manager.adapter.calls))
        for aliases in ([], {'one':'one'}, {'one':'two','two':'three'}, {'one':[]}):
            with self.assertRaises(ValueError):RuntimeConfig(model_aliases=aliases)
        with self.assertRaises(ValueError):RuntimeConfig(model_host_probe={'node':'node.exe'})
        self.assertEqual(len(backend.models[1]['loaded_instances']),1)

    def test_late_completion_is_verified_before_recovery_and_old_cancel_cannot_hit_new_job(self):
        manager,_=self.manager([model('new')])
        operations=self.operations(manager)
        operations.start('new'); first=self.wait(operations)
        operations._update(phase='unknown')
        self.assertEqual(operations.reconcile(first['id'])['phase'],'succeeded')
        operations.start('new'); second=self.wait(operations)
        self.assertNotEqual(first['id'],second['id'])
        with self.assertRaises(ValueError):operations.cancel(first['id'])

    def test_reconcile_reserves_its_identity_without_blocking_status_or_cancel(self):
        manager, backend = self.manager([model('old'), model('new')])
        operations = self.operations(manager)
        old = operations.start('old'); operations._thread.join(3)
        self.assertEqual(operations.snapshot()['phase'], 'succeeded')
        operations._update(phase='unknown')
        entered, release = threading.Event(), threading.Event()
        finishing, finish_release = threading.Event(), threading.Event()
        request, update = backend.request, operations._update
        results, errors = [], []
        def slow_inventory(*args, **kwargs):
            if not entered.is_set():
                entered.set(); release.wait(3)
            return request(*args, **kwargs)
        def slow_final_state(**changes):
            update(**changes)
            if changes.get('phase') == 'cancelled':
                finishing.set(); finish_release.wait(3)
        def reconcile():
            try: results.append(operations.reconcile(old['id'], confirm_stopped=True))
            except Exception as exc: errors.append(exc)
        def controls():
            results.append(operations.snapshot())
            results.append(operations.cancel(old['id']))
        with patch.object(backend, 'request', slow_inventory), patch.object(operations, '_update', slow_final_state):
            worker = threading.Thread(target=reconcile, daemon=True); worker.start()
            controller = threading.Thread(target=controls, daemon=True)
            try:
                self.assertTrue(entered.wait(1))
                controller.start(); controller.join(1)
                self.assertFalse(controller.is_alive(), 'Status and Cancel must not wait for provider I/O')
                self.assertTrue(results[-1]['cancel_requested'])
                with self.assertRaises(BusyError): operations.reconcile(old['id'], confirm_stopped=True)
                with self.assertRaises(BusyError): operations.start('new')
                release.set(); self.assertTrue(finishing.wait(1))
                self.assertEqual(operations.snapshot()['phase'], 'cancelled')
                self.assertTrue(operations.busy, 'Keep the reservation until reconciliation exits')
                with self.assertRaises(BusyError): operations.start('new')
                with self.assertRaises(BusyError): operations.reconcile(old['id'], confirm_stopped=True)
            finally:
                release.set(); finish_release.set(); worker.join(3)
                if controller.ident is not None: controller.join(3)
        self.assertFalse(errors)
        self.assertFalse(worker.is_alive())
        self.assertFalse(operations.busy)
        self.assertFalse(backend.models[0]['loaded_instances'])
        manager.adapter.release.clear(); manager.adapter.entered.clear()
        try:
            new = operations.start('new'); self.assertTrue(manager.adapter.entered.wait(1))
            with self.assertRaises(ValueError): operations.reconcile(old['id'], confirm_stopped=True)
            self.assertEqual(operations.snapshot()['id'], new['id'])
            self.assertEqual(operations.snapshot()['phase'], 'loading')
            self.assertTrue(operations.busy)
        finally:
            manager.adapter.release.set(); operations._thread.join(3)
        self.assertEqual(operations.snapshot()['phase'], 'succeeded')

    def test_failed_reconcile_releases_its_reservation_but_keeps_unknown_state(self):
        for fail_after_unload in (False, True):
            with self.subTest(fail_after_unload=fail_after_unload):
                manager, backend = self.manager([model('new')])
                operations = self.operations(manager)
                old = operations.start('new'); operations._thread.join(3)
                operations._update(phase='unknown', cancel_requested=True)
                request = backend.request
                def failed_inventory(*args, **kwargs):
                    if not fail_after_unload or not backend.models[0]['loaded_instances']:
                        raise ModelError('Fixture inventory unavailable')
                    return request(*args, **kwargs)
                with patch.object(backend, 'request', failed_inventory):
                    with self.assertRaisesRegex(ModelError, 'inventory unavailable'):
                        operations.reconcile(old['id'], confirm_stopped=True)
                self.assertEqual(operations.snapshot()['phase'], 'unknown')
                self.assertTrue(operations.busy)
                with self.assertRaises(BusyError): operations.start('new')
                # A provider failure releases only the temporary reconciliation reservation.
                self.assertEqual(operations.reconcile(old['id'], confirm_stopped=True)['phase'], 'cancelled')
                self.assertFalse(operations.busy)
                self.assertFalse(backend.models[0]['loaded_instances'])

    def test_new_warning_after_unloading_keeps_previous_recovery_target(self):
        manager,backend=self.manager([model('old',loaded_instances=[instance('qode')]),model('new')])
        calls=[]
        def probe():
            calls.append(True)
            return healthy_host() if len(calls)==1 else {'error':'probe disconnected'}
        manager.probe=probe
        operations=self.operations(manager); operations.start('new'); job=self.wait(operations)
        self.assertEqual(job['phase'],'needs_confirmation')
        self.assertEqual(job['previous_key'],'old')
        self.assertEqual(backend.models[0]['loaded_instances'],[])
        self.assertFalse(any(a=='load' for a,_ in manager.adapter.calls))

    def test_failed_owned_instance_can_be_replaced_with_previous_model_explicitly(self):
        manager,backend=self.manager([model('old',loaded_instances=[instance('qode')]),model('new')])
        manager.adapter.loaded_context=8192
        operations=self.operations(manager);operations.start('new');job=self.wait(operations)
        self.assertEqual(job['phase'],'failed'); self.assertTrue(job['owned_loaded'])
        manager.adapter.loaded_context=32768
        operations.start(job['previous_key']); self.assertEqual(self.wait(operations)['phase'],'succeeded')
        self.assertEqual(backend.models[1]['loaded_instances'],[])

    def test_server_rejection_is_failed_and_recovery_never_targets_another_host(self):
        manager,_=self.manager([model('new')]);manager.adapter.server_failure=True
        operations=self.operations(manager); operations.start('new'); job=self.wait(operations)
        self.assertEqual(job['phase'],'failed')
        operations._update(phase='unknown',endpoint='http://127.0.0.1:9999/v1')
        before=len(manager.adapter.calls)
        with self.assertRaisesRegex(ModelError,'different endpoint'):operations.reconcile(job['id'])
        self.assertEqual(len(manager.adapter.calls),before)
        self.assertEqual(operations.reconcile(job['id'],confirm_stopped=True)['phase'],'cancelled')

    def test_failed_operation_save_cannot_start_or_reserve_a_load(self):
        manager,_=self.manager([model('new')])
        operations=self.operations(manager)
        with patch.object(Path,'replace',side_effect=OSError('Fixture disk failure')):
            with self.assertRaises(OSError):operations.start('new')
        self.assertFalse(operations.busy)
        self.assertIsNone(operations.snapshot())
        self.assertFalse(any(a in ('load','unload') for a,_ in manager.adapter.calls))
        operations.start('new');self.assertEqual(self.wait(operations)['phase'],'succeeded')

    def test_native_rest_transport_and_redirect_rejection(self):
        received = []
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                received.append(self.path)
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"models": []}')

            def do_POST(self):
                received.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
                self.send_response(302)
                self.send_header("Location", "https://untrusted.example")
                self.end_headers()

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            backend = LMStudioModels(f"http://127.0.0.1:{server.server_port}/v1")
            self.assertEqual(backend.request(""), {"models": []})
            with self.assertRaisesRegex(ModelError, "HTTP 302"):
                backend.request("/load", {"model": "q4"})
            self.assertEqual(received, ["/api/v1/models", ("/api/v1/models/load", {"model": "q4"})])
        finally:
            server.shutdown()
            server.server_close()
            worker.join(2)
