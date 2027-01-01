"""Explicit client selection through the shared inventory and model lifecycle."""

from dataclasses import replace

from .coordination import model_access
from .inference_state import reconcile_idle_inference
from .model_catalog import HarnessModelCatalog
from .model_display import profile_summary
from .model_commands import operation_updates
from .model_operations import ModelOperations
from .model_selection import ModelSelection
from .model_transport import AdapterError
from .models import SWITCH_CHANGED, ModelError, ModelManager
from .state import prepare_state_directory
from .shared_model import shared_model_state


def choose_model(config, current, view):
    view.status('Finding models')
    prepare_state_directory(config.state_dir)
    manager = ModelManager(config)
    operations = None

    def selected(identifier, binding):
        reconcile_idle_inference(config, manager)
        with model_access(config.state_dir):
            current = shared_model_state(config, manager.inventory(identifier))
        if not current['model'] or current['model']['id'] != identifier:
            raise ModelError('The shared model changed. Open /models to refresh.')
        view.shared_model(current)
        return identifier, binding['name'], binding['settings']

    try:
        reconcile_idle_inference(config, manager)
        with model_access(config.state_dir, for_switch=True):
            inventory = manager.inventory(current)
            loaded = [instance for row in inventory['models'] for instance in row['instances']]
            if len(loaded) > 1:
                raise ModelError('Qode shares one model across all chats. Unload extra instances in LM Studio first.')
            if loaded:
                current = loaded[0]['identifier']
                inventory = manager.inventory(current)
            catalog = HarnessModelCatalog(replace(config, model=current), inventory)
        choices = []
        for entry in catalog.entries:
            binding = catalog.bindings[entry['id']]
            if binding['key'] is None:
                continue
            label = binding['name']
            if not binding['loaded']:
                label += '  (not loaded)'
            if entry['id'] == catalog.selected:
                label += '  ✓'
            choices.append((entry['id'], label))
        if not choices:
            view.say('No installed models. Download a model in LM Studio first.')
            return None
        identifier = view.choose('Model', choices, catalog.selected)
        if identifier is None:
            return None
        if identifier not in dict(choices):
            raise ValueError('Choose a displayed model.')
        binding = catalog.bindings[identifier]
        reload_needed = False
        if binding['loaded']:
            reconcile_idle_inference(config, manager)
            with model_access(config.state_dir, for_switch=True):
                state = manager.state(identifier, refresh=True)
                if not state.get('verified') or state.get('identifier') != identifier or state.get('key') != binding['key']:
                    raise ModelError('Model is no longer ready. ' + state.get('message', 'Open /models to refresh.'))
            if state.get('ready'):
                return selected(identifier, binding)
            reload_needed = True
        # Bind the confirmation to the displayed inventory without holding a lease during user input.
        reconcile_idle_inference(config, manager)
        with model_access(config.state_dir, for_switch=True):
            resolved = manager.resolve(binding['key'])
            reviewed = manager.switch_instance(resolved['models'])
            target = resolved['target']['key']
        displayed = [(item['model_key'], item['identifier']) for item in loaded]
        if displayed != ([(reviewed['modelKey'], reviewed['identifier'])] if reviewed else []):
            raise ModelError(SWITCH_CHANGED)
        canonical = config.model_aliases.get(binding['key'], binding['key'])
        label = 'Model profile' if canonical in config.model_profiles else 'Global defaults (no model profile)'
        title = ('Reload ' if reload_needed else 'Load ') + binding['name'] + '?\n' + label + ': ' + profile_summary(binding['settings'])
        if not view.choose(title, [
                (False, 'Cancel'), (True, 'Switch model for all terminal and browser chats')], False):
            return None
        selection = ModelSelection(config)
        selection.set_model(current)
        operations = ModelOperations(manager, selection, owner='terminal')
        view.status('Checking model availability')
        assessment = operations.preflight(binding['key'])
        if assessment['loaded_instance'] != reviewed or assessment['target'] != target:
            raise ModelError(SWITCH_CHANGED)
        if assessment['warnings']:
            getattr(view, 'warning', view.say)('\n'.join(assessment['warnings']))
            if not view.choose('Review model loading warnings', [(False, 'Cancel'), (True, 'Load despite these warnings')], False):
                return None
        operations.start(binding['key'], assessment_id=assessment['id'],
                         accept_warnings=bool(assessment['warnings']))
        for job in operation_updates(operations):
            view.model_operation(job, binding['name'])
        if job['phase'] != 'succeeded':
            if job['phase'] == 'needs_confirmation':
                operations.cancel(job['id'])
                raise ModelError('Memory conditions changed. Open /models to review the load again.')
            raise ModelError(job.get('message', 'Model change did not complete.'))
        return selected(selection.status()['model'], binding)
    except AdapterError as exc:
        raise ModelError(f'Cannot verify the loaded model inventory. {exc}') from exc
    except KeyboardInterrupt:
        if operations is not None:
            job = operations.snapshot()
            if job is not None:
                operations.cancel(job['id'])
                view.model_operation(operations.snapshot(), binding['name'])
        raise
    finally:
        if operations is not None:
            try:
                operations.close()
            finally:
                view.model_operation(None)
        else:
            manager.adapter.close()
