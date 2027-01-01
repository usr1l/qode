"""DeepSeek native web/headless lifecycle with Qode's coordinated provider."""

from contextlib import nullcontext
from dataclasses import replace
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time

from .deepseek_runtime import bundled_skill_directory, patch_runtime
from .harnesses import executable_version
from .model_relay import ModelRelay
from .model_selection import selected_config
from .models import validate_model_key
from .executables import linux_node
from .process_output import BufferedProcessOutput, ProcessOutput
from .session_identity import validate_session_id
from .terminal_text import terminal_text
from .state import atomic_write, browser_server_lease, prepare_state_directory


def launch_patch(config, endpoint, *, web, catalog, settings_path=None, runtime_package=None, thread_settings=None,
                 terminal_events=False, turn_settings=None, session_id=None, fast_hint=None):
    # JSON is a YAML subset. Values are data, never interpolated JS or shell code.
    root = Path(__file__).resolve().parents[1]
    entries = [
        {"id": "agent-default-model", "config": {"provider": "qode-local", "model": catalog.selected}},
        {"id": "llm-pi-ai", "config": {"providers": {"qode-local": {
            "api": "openai-completions", "baseURL": endpoint, "apiKeyEnv": "QODE_RELAY_TOKEN",
            "displayName": "LM Studio",
            "timeoutMs": 0, "streamIdleTimeoutMs": 0,
            "retryPolicy": {"mode": "normal", "maxRetries": 0},
            "compat": {"supportsDeveloperRole": False, "maxTokensField": "max_tokens"},
            "models": catalog.entries,
        }}}},
        # Background title generation has a hard deadline upstream. Use local fallback titles.
        {"id": "session-title-llm", "disabled": True},
        # The headless and Minimal compositions omit the native clock. Mount
        # it once at the host; the pinned adapter deduplicates preset readings.
        {'insert': [{'id': 'qode-time-context', 'name': '@deepseek-ai/dsh-time-context'}]},
        {'insert': [{'id': 'qode-shared-model', 'name': str(root / 'scripts/deepseek_runtime/shared-model/index.mjs'),
                     'config': {'endpoint': endpoint}}]},
    ]
    from .executables import deepseek_install_directory
    from .profile_store import source_path
    from .model_profiles import thread_execution_overrides
    from .thread_settings import thread_defaults, validate_thread_settings
    binding = catalog.bindings.get(catalog.selected, {})
    preferences = {
        'python': sys.executable, 'helper': str(root / 'scripts/thread_settings.py'),
        'path': str(settings_path or source_path(config)) if hasattr(config, '_source_path') else '',
        'stateDir': config.state_dir, 'web': web,
        'runtimePackage': str(runtime_package or deepseek_install_directory() / 'node_modules/@deepseek-ai/dsh/package.json'),
        'defaults': thread_defaults(config, binding.get('key')),
        'overrides': thread_execution_overrides(config),
    }
    if callable(thread_settings):
        # Per-chat policy is resolved against the actual loaded model at launch.
        # Fold execution overrides into this snapshot so they cannot undo its cap.
        effective = {**preferences['defaults'], **preferences['overrides']}
        thread_settings = thread_settings(effective, binding.get('reasoning') or {})
        preferences['overrides'] = {}
    if thread_settings is not None:
        preferences['initialSettings'] = validate_thread_settings(thread_settings)
    if turn_settings is not None:
        from .thread_settings import view_thread
        initial = preferences.get('initialSettings', preferences['defaults'])
        saved = view_thread(config, session_id, initial)['settings'] if session_id else initial
        effective = {**saved, **preferences['overrides']}
        preferences['overrides'].update(turn_settings(effective, binding.get('reasoning') or {}))
    entries.extend([
        {'insert': [{'id': 'qode-programming-tutor',
                     'name': str(root / 'scripts/deepseek_runtime/programming-tutor/index.mjs'),
                     'config': {'python': sys.executable, 'runtimePackage': preferences['runtimePackage']}}]},
        {'insert': [{'id': 'qode-thread-settings',
                     'name': str(root / 'scripts/deepseek_runtime/thread-settings/index.mjs'),
                     'config': preferences}]},
    ])
    if fast_hint is None:
        entries.append({'insert': [{'id': 'qode-tool-discovery',
            'name': str(root / 'scripts/deepseek_runtime/tool-discovery/index.mjs'),
            'config': {'runtimePackage': preferences['runtimePackage']}}]})
    else:
        entries.extend(fast_hint.plugins(root, preferences['runtimePackage']))
    entries.append({'insert': [{'id': 'qode-task-progress',
        'name': str(root / 'scripts/deepseek_runtime/task-progress/index.mjs'),
        'config': {'web': web, 'terminalEvents': terminal_events, 'endpoint': endpoint}}]})
    entries.append({'insert': [{'id': 'qode-retrieval-policy',
        'name': str(root / 'scripts/deepseek_runtime/retrieval-policy/index.mjs'),
        'config': {'runtimePackage': preferences['runtimePackage']}}]})
    entries.extend([
        {'id': 'web', 'config': {'searchProvider': 'qode-bing-rss', 'fetchProvider': 'http'}},
        # Retain complete source bodies up to the native web tool's output cap.
        {'id': 'web-fetch-http', 'config': {'maxBodyChars': 200000}},
        {'insert': [{'id': 'qode-web-search', 'name': str(root / 'scripts/deepseek_runtime/web-search/index.mjs'),
                     'config': {'python': sys.executable, 'helper': str(root / 'scripts/search_results.py')}}]},
    ])
    entries.append({'insert': [{'id': 'qode-browser', 'name': str(root / 'scripts/deepseek_runtime/browser/index.mjs'),
        'inject': ['tools', 'systemPrompt', 'approval', 'sandboxPolicy'] + (['connection'] if web else []),
        'config': {'python': sys.executable, 'helper': str(root / 'scripts/browser_bridge.py'),
                   'stateDir': config.state_dir, 'node': config.model_service_node, 'web': web,
                   'runtimePackage': str(runtime_package or deepseek_install_directory() / 'node_modules/@deepseek-ai/dsh/package.json')}}]})
    if web:
        entries.append({'insert': [{'id': 'qode-interface-presentation',
            'name': str(root / 'scripts/deepseek_runtime/interface-presentation/index.mjs')}]})
        entries.append({'id': 'ui-model-selection', 'disabled': True})
        models = {}
        for binding in catalog.bindings.values():
            if binding['key'] is not None:
                key = config.model_aliases.get(binding['key'], binding['key'])
                models[key] = {'key': key, 'name': binding['name'], 'reasoning': binding.get('reasoning')}
        entries.append({'insert': [{'id': 'qode-model-settings', 'name': str(root / 'scripts/deepseek_runtime/model-settings/index.mjs'),
                        'config': {'python': sys.executable, 'helper': str(root / 'scripts/model_settings.py'),
                                   'path': str(settings_path or source_path(config)), 'models': list(models.values())}}]})
    return entries


def runtime_environment(home, runtime, node, *, clock_context_model=None):
    return {**os.environ, 'DSH_HOME': str(home), 'DSH_TELEMETRY_DISABLED': '1',
            'DSH_BUNDLED_SKILL_DIR': bundled_skill_directory(),
            'QODE_THREAD_CONTEXT': '1',
            'QODE_TIME_CONTEXT': '1',
            'QODE_CLOCK_CONTEXT_MODEL': clock_context_model or '',
            'QODE_RELAY_TOKEN': 'local-only',
            'QODE_DSH_PACKAGE': str(runtime / '@deepseek-ai/dsh/package.json'),
            'PATH': str(Path(node).parent) + os.pathsep + os.environ.get('PATH', '')}


def run_child(arguments, environment, *, output=None, workspace=None, control=None, timeout=None, compaction_fd=None):
    """Own a child process group, forward interruption, and wait before relay cleanup."""
    pipes = {"stdin": subprocess.DEVNULL, "stdout": subprocess.PIPE,
             "stderr": subprocess.PIPE} if output is not None else {}
    environment = dict(environment)
    environment.pop('QODE_COMPACTION_FD', None)
    if control is not None:
        environment = {**environment, 'QODE_TERMINAL_CONTROL_FD': str(control.child.fileno())}
        pipes['pass_fds'] = (control.child.fileno(),)
    if compaction_fd is not None:
        environment = {**environment, 'QODE_COMPACTION_FD': str(compaction_fd)}
        pipes['pass_fds'] = (*pipes.get('pass_fds', ()), compaction_fd)
    try:
        child = subprocess.Popen(arguments, env=environment, cwd=workspace, start_new_session=True, **pipes)
    except BaseException:
        if control is not None:
            control.close()
        raise
    reader = None
    handlers = {}
    stopped = []
    started = time.monotonic()
    def forward(sig, _frame):
        if not stopped:
            stopped.append((sig, time.monotonic()))
        if control is not None:
            control.cancel()
        if child.poll() is None:
            try:
                os.killpg(child.pid, sig)
            except ProcessLookupError:
                pass
        if control is not None and control.prompting:
            raise KeyboardInterrupt
    try:
        if control is not None:
            control.start(child)
        if output is not None:
            reader = (BufferedProcessOutput(child, output, control.fail) if control is not None
                      else ProcessOutput(child, output))
        for sig in (signal.SIGINT, signal.SIGTERM):
            handlers[sig] = signal.signal(sig, forward)
        while child.poll() is None:
            if timeout is not None and time.monotonic() - started > timeout:
                raise ValueError('DeepSeek permission operation timed out')
            if control is not None and not control.ready and time.monotonic() - started > 15:
                raise ValueError('DeepSeek terminal permission controls did not start')
            if reader is not None:
                reader.poll()
            if control is not None:
                control.poll()
            try:
                child.wait(timeout=.2)
            except subprocess.TimeoutExpired:
                if stopped and time.monotonic() - stopped[0][1] > 10:
                    os.killpg(child.pid, signal.SIGKILL)
        if reader is not None:
            reader.finish()
        if control is not None:
            control.finish()
        return 128 + stopped[0][0] if stopped else child.returncode
    finally:
        try:
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGTERM)
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    os.killpg(child.pid, signal.SIGKILL)
                    child.wait(timeout=5)
            # Reap descendants that outlived the harness.
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        finally:
            if reader is not None:
                reader.close()
            if control is not None:
                control.close()
            for sig, handler in handlers.items():
                signal.signal(sig, handler)


def launch(config, *, prompt=None, session_id=None, web=True, port=8765, no_open=False,
           json_events=False, output=None, model_override=None, workspace=None, web_output=None,
           terminal_control=None, permission_preset=None, thread_settings=None, native_state_dir=None, turn_settings=None,
           fast_tutor_hint=False):
    from .profile_store import source_path
    settings_path = source_path(config)
    if fast_tutor_hint and (web or session_id is not None):
        raise ValueError("A fast tutor hint requires a fresh one-shot question")
    if web and json_events:
        raise ValueError("--json requires a headless task prompt")
    if output is not None and (web or not json_events):
        raise ValueError("Terminal event output requires a headless JSON task")
    if web_output is not None and not web:
        raise ValueError('Browser diagnostics require a web launch')
    if terminal_control is not None and (web or not json_events or output is None):
        raise ValueError('Terminal approval controls require an interactive headless JSON task')
    if permission_preset is not None and terminal_control is None:
        raise ValueError('A permission selection requires interactive terminal controls')
    if not web and (not isinstance(prompt, str) or not prompt.strip()):
        raise ValueError('A terminal task needs a prompt: qode chat "your task"')
    if prompt is not None and len(prompt) > 100000:
        raise ValueError("Prompt exceeds 100000 characters")
    if session_id is not None:
        validate_session_id(session_id)
    if workspace is not None:
        if web or not isinstance(workspace, str) or not Path(workspace).is_absolute() or not Path(workspace).is_dir():
            raise ValueError('Choose an existing absolute directory for a terminal workspace.')
    if not isinstance(port, int) or not 1 <= port <= 65535:
        raise ValueError("Port must be between 1 and 65535")
    executable, _ = executable_version(config.executable)
    runtime = patch_runtime(executable, apply=False)
    node = linux_node(config.model_service_node)
    if model_override is not None:
        validate_model_key(model_override)
        selected = replace(config, model=model_override)
        if hasattr(config, '_source_path'):
            object.__setattr__(selected, '_source_path', config._source_path)
        config = selected
    else:
        config = selected_config(config)
    state = prepare_state_directory(native_state_dir or config.state_dir)
    native_config = config
    if native_state_dir is not None:
        native_config = replace(config, state_dir=str(state))
        if hasattr(config, '_source_path'):
            object.__setattr__(native_config, '_source_path', config._source_path)
    home = state / "deepseek"
    home.mkdir(mode=0o700, exist_ok=True)
    # The web lease protects only the interface; CLI tasks never hold it.
    with browser_server_lease(config.state_dir) if web else nullcontext():
        fast_hint = None
        if fast_tutor_hint:
            from .tutor_fast_hint import FastTutorHint
            fast_hint = FastTutorHint(prompt, home)
        relay = ModelRelay(config, transform=fast_hint.admit) if fast_hint is not None else ModelRelay(config)
        try:
            with tempfile.TemporaryDirectory(prefix="launch-", dir=home) as temporary:
                patch = Path(temporary) / "qode.json"
                rows = launch_patch(native_config, relay.endpoint, web=web, catalog=relay.catalog, settings_path=settings_path,
                                    runtime_package=runtime / '@deepseek-ai/dsh/package.json', thread_settings=thread_settings,
                                    terminal_events=not web and json_events, turn_settings=turn_settings, session_id=session_id,
                                    **({'fast_hint': fast_hint} if fast_hint is not None else {}))
                if terminal_control is not None:
                    from .terminal_control import control_overlay
                    settings = {'initialPreset': permission_preset} if permission_preset is not None else {}
                    if session_id is not None:
                        if permission_preset is not None:
                            raise ValueError('Use /permissions to change a saved conversation\'s permissions')
                        settings['sessionId'] = session_id
                    rows.extend(control_overlay(**settings))
                atomic_write(patch, json.dumps(rows))
                env = runtime_environment(home, runtime, node, clock_context_model=relay.catalog.clock_context_model)
                preload = Path(__file__).resolve().parents[1] / "scripts/deepseek_runtime/network.mjs"
                args = [node, "--import", str(preload), str(Path(executable).resolve()), "--profile", "web" if web else "headless", "--patch", str(patch)]
                if web:
                    args += ["--host", "127.0.0.1", "--port", str(port)]
                    if no_open:
                        args.append("--no-open")
                    name = next(row['name'] for row in relay.catalog.entries if row['id'] == relay.catalog.selected)
                    print(terminal_text(f"DeepSeek Harness | {name} | http://127.0.0.1:{port}"), flush=True)
                    print("Select your workspace in DeepSeek. Its interface manages permissions and sessions.", flush=True)
                else:
                    if json_events:
                        args.append("--json")
                    if session_id:
                        args += ["--session-id", session_id]
                    args += ["--", prompt]
                options = {'output': output} if output is not None else {}
                if terminal_control is not None:
                    from .terminal_control import TerminalControl
                    options['control'] = TerminalControl(terminal_control)
                if web_output is not None:
                    options['output'] = web_output
                if workspace is not None:
                    options['workspace'] = workspace
                with relay.compaction.channel() as fd:
                    return run_child(args, env, compaction_fd=fd, **options)
        finally:
            relay.close()
