"""A width-aware, single-row status summary; exact diagnostics stay under F2."""
import time

from .terminal_ui import elapsed_text, fit_text, text_width


def reasoning_text(settings, model, overrides):
    """Show the effective choice and the known model default."""
    capabilities = (model or {}).get('reasoning') or {}
    labels = {option['value']: option['label'] for option in capabilities.get('options', [])}
    override = overrides.get('reasoning_effort')
    effort = override or settings.get('reasoning_effort', 'auto')
    if effort == 'auto':
        default = capabilities.get('default')
        if not default and not labels and not override:
            return ''
        value = 'Model default' + (f' ({labels.get(default, default.capitalize())})' if default else '')
    else:
        value = labels.get(effort) or f'{effort.capitalize()} unavailable'
        budget = settings.get('reasoning_budget_tokens')
        if effort in ('on', 'medium') and budget is not None:
            limit = overrides.get('max_output_tokens', settings.get('max_output_tokens'))
            if limit is not None and budget >= limit:
                value += ', cap exceeds available output'
            elif capabilities.get('budget') and effort in labels:
                value += f', {budget:,} token cap'
            elif not override:
                value += ', budget unavailable'
    return value + (' (override)' if override else '')


def worked_text(outcome, elapsed):
    label = {'completed': 'Worked for', 'interrupted': 'Interrupted after', 'failed': 'Failed after',
             'unverified': 'Completion unverified after', 'blocked': 'Blocked after',
             'limited': 'Output limit reached after', 'stopped': 'Stopped after'}[outcome]
    return label + ' ' + elapsed_text(elapsed)


def _fit(value, width):
    if text_width(value) <= width:
        return value
    return fit_text(value, max(0, width - 1)) + ('…' if width else '')


def status_fragments(state, width, *, elapsed=None, progress=None, session=None, details=False):
    width = max(1, width)
    state = state.replace('\n', ' ').replace('\r', ' ')
    duration = ' ' + elapsed_text(elapsed) if elapsed is not None else ''
    fields = []
    if progress:
        minimum_phase_width = 12
        if state == progress.get('label'):
            from .terminal_task_progress import progress_phase
            phase = progress_phase(progress)
            action = progress.get('action')
            if action and action != state:
                minimum_phase_width = text_width(phase) + text_width(' · ') + min(18, text_width(action))
                state = f'{phase} · {action}'
            elif phase != state:
                minimum_phase_width = text_width(phase)
                state = phase
        request_label = 'Requests' if width >= 80 else 'Req'
        fields = [f"Step {progress['step']}", f"{request_label} {progress['requests']}",
                  f"Tools {progress['tools_completed']}"]
        if progress['tools_failed']:
            fields.insert(0, f"Failed {progress['tools_failed']}")
        # Counters remain factual. Drop lower-priority fields if extreme counts
        # cannot fit; do not wrap status into the composer or obscure its phase.
        while fields and text_width(' | ' + ' | '.join(fields) + duration) > width - minimum_phase_width:
            fields.pop()
    elif elapsed is None and not details:
        fields = ['Session ' + session[-12:] if session else 'New conversation']
    tail = ' | ' + ' | '.join(fields) if fields else ''
    phase = _fit(state, max(1, width - text_width(duration + tail)))
    base = phase + duration + tail
    extra = ''
    if progress:
        age = max(0, int(time.time() - progress['last_activity_at'] / 1000))
        if age >= 3:
            extra = f' | Last activity {elapsed_text(age)} ago'
    if details and session:
        extra += ' | Session ' + session
    if text_width(base + extra) <= width:
        tail += extra
    return [('class:accent', phase + duration), ('class:subtle', tail)]
