window.__ModuleLoader__.load({id: '@qode/task-progress', factory: require => {
  const React = require('react'), h = React.createElement;
  const token = value => value === null || value === undefined ? 'unknown' : value.toLocaleString();
  const seconds = value => (value / 1000).toFixed(3) + 's';
  function Diagnostics({sessionId}) {
    const [open, setOpen] = React.useState(false);
    const [snapshot, setSnapshot] = React.useState(null);
    const [error, setError] = React.useState('');
    React.useEffect(() => {
      setSnapshot(null); setError('');
      if (!open || !sessionId) return;
      const controller = new AbortController(); let timer;
      async function update() {
        try {
          const response = await fetch('/api/qode/diagnostics?session_id=' + encodeURIComponent(sessionId), {
            credentials: 'same-origin', signal: AbortSignal.any([controller.signal, AbortSignal.timeout(3000)])});
          const value = await response.json();
          if (!response.ok) throw new Error(value.error || 'Diagnostics unavailable');
          if (value.schema !== 'qode.diagnostics' || value.version !== 1) throw new Error('Unsupported diagnostics snapshot');
          if (!controller.signal.aborted) { setSnapshot(value); setError(''); }
        } catch (failure) { if (!controller.signal.aborted) setError(failure.message); }
        finally { if (!controller.signal.aborted) timer = setTimeout(update, 1000); }
      }
      void update();
      return () => { controller.abort(); clearTimeout(timer); };
    }, [open, sessionId]);
    const exportSnapshot = () => {
      const url = URL.createObjectURL(new Blob([JSON.stringify(snapshot, null, 2) + '\n'], {type: 'application/json'}));
      const link = document.createElement('a'); link.href = url; link.download = 'qode-diagnostics-v1.json';
      link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
    };
    return h('details', {className: 'qode-performance-details', open,
      onToggle: event => setOpen(event.currentTarget.open), style: {fontSize: '12px', lineHeight: '1.6',
        color: 'var(--dsw-alias-label-secondary)', padding: '4px 14px', overflowWrap: 'anywhere'}},
      h('summary', {style: {cursor: 'pointer'}}, 'Performance details'),
      error ? h('p', {role: 'status'}, error) : !snapshot ? h('p', null, 'Collecting diagnostics') : h(React.Fragment, null,
        h('p', null, 'Duration ' + seconds(snapshot.duration_ms) + '; model requests ' + snapshot.model_requests
          + '; first visible output ' + (snapshot.first_visible_output_ms === null ? 'unavailable' : seconds(snapshot.first_visible_output_ms))),
        h('p', null, 'Reported tokens: input ' + token(snapshot.tokens.input_tokens) + ', output ' + token(snapshot.tokens.output_tokens)
          + ', cache read ' + token(snapshot.tokens.cached_input_tokens) + ', cache write ' + token(snapshot.tokens.cache_write_tokens)
          + ', reasoning ' + token(snapshot.tokens.reasoning_tokens) + ' (' + snapshot.tokens.reported_requests + '/'
          + snapshot.model_requests + ' requests reported)'),
        h('p', null, 'Tools ' + snapshot.tools.completed + ' completed, ' + snapshot.tools.failed + ' failed, '
          + snapshot.tools.active + ' active; approvals ' + snapshot.approvals.count + '; compactions ' + snapshot.compaction.count
          + ', failures ' + snapshot.compaction.failures),
        h('p', null, 'Busy time: model ' + seconds(snapshot.model_busy_ms) + ', tools ' + seconds(snapshot.tools.busy_ms)
          + ', approvals ' + seconds(snapshot.approvals.busy_ms) + ', compaction ' + seconds(snapshot.compaction.busy_ms)),
        snapshot.compaction.count ? h('p', null, 'Context ' + token(snapshot.compaction.before_tokens) + ' to '
          + token(snapshot.compaction.after_tokens) + ' tokens (' + snapshot.compaction.measurement_basis + ')') : null,
        h('p', null, 'Times overlap. Model intervals can include server waiting and processing; their separate times are unavailable. '
          + 'Backend prefill, decode and screen painting are not measured. Relay coverage: ' + snapshot.coverage.relay + '.'),
        h('button', {type: 'button', onClick: exportSnapshot}, 'Export numerical snapshot')));
  }
  return {inject: ['slots'], apply(ctx) {
    ctx.slots.inject('conversation.input.dock', () => ctx.slots.register({name: 'conversation.input.dock',
      id: 'qode-performance-details', order: 20, inject: sessionId => ({sessionId})}, Diagnostics));
  }};
}});
