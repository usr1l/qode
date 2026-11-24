"""Human-readable native estimates, without claiming backend tokenizer accuracy."""


def format_context(value):
    if (not isinstance(value, dict) or value.get('schema') != 'qode.context'
            or type(value.get('version')) is not int or value['version'] != 1):
        raise ValueError('Unsupported native context snapshot')
    if value.get('measurement_basis') != 'native-estimate':
        raise ValueError('Unsupported context measurement basis')
    for key in ('total_tokens', 'surface_tokens', 'envelope_tokens', 'context_tokens',
                'effective_context_tokens', 'loaded_context_tokens', 'max_output_tokens',
                'trigger_tokens', 'headroom_tokens', 'retained_tokens', 'summary_max_tokens',
                'loaded_parallel_predictions'):
        number = value.get(key)
        if number is not None and (type(number) is not int or not 0 <= number <= 2**53 - 1):
            raise ValueError('Invalid native context counter')
    display = lambda key: 'unknown' if value.get(key) is None else f'{value[key]:,}'
    summary = ('automatic for the selected history' if value.get('summary_budget_mode') == 'available-context'
               else display('summary_max_tokens'))
    text = (f"Context estimate: {display('total_tokens')} / {display('effective_context_tokens')} tokens\n"
            f"Chat budget: {display('context_tokens')}; configured loaded context: {display('loaded_context_tokens')}\n"
            f"Configured prediction limit: {display('loaded_parallel_predictions')}; active and queued requests: unmeasured\n"
            'Full context per simultaneous chat is unverified.\n'
            f"Reserved output: {display('max_output_tokens')}; compaction trigger: {display('trigger_tokens')}\n"
            f"Headroom: {display('headroom_tokens')}; recent-history budget: {display('retained_tokens')}; "
            f"summary output maximum: {summary}\n"
            'Measurement: native estimate. Backend tokenizer and chat template remain unvalidated.')
    last = value.get('last_compaction')
    if isinstance(last, dict) and last.get('phase') in ('completed', 'failed', 'cancelled'):
        before, after = last.get('before_tokens'), last.get('after_tokens')
        if all(n is None or type(n) is int and 0 <= n <= 2**53 - 1 for n in (before, after)):
            text += f"\nLast compaction: {last['phase']}; {before} to {after} estimated tokens."
    return text
