window.__ModuleLoader__.load({id: '@qode/task-progress', factory: require => {
  const React = require('react'), h = React.createElement;
  const token = value => value === null || value === undefined ? 'unknown' : value.toLocaleString();
  const settled = new Set(['completed', 'failed', 'interrupted', 'blocked', 'limited', 'stopped']);
  const checkpointKinds = new Set(['approach', 'evidence', 'repeated', 'compaction', 'rationale']);
  const textLine = value => typeof value === 'string' ? value.trim().replace(/\s+/g, ' ') : '';
  function activity(progress) {
    const phase = textLine(progress.label) || 'Task activity';
    if (settled.has(progress.phase)) return phase;
    const action = textLine(progress.action);
    const percent = progress.prefill_percent;
    const prefill = (progress.phase === 'waiting' || progress.phase === 'prefill')
      && Number.isFinite(percent) && percent >= 0 && percent <= 100 ? 'Prefill ' + Math.round(percent) + '%' : '';
    return [action !== phase ? action : '', phase, prefill].filter(Boolean).join(' · ');
  }
  function Checkpoints({entries}) {
    if (!Array.isArray(entries)) return null;
    const ids = new Set(), texts = new Set(), items = [];
    for (const entry of entries) {
      const text = textLine(entry?.text);
      if (!text || !checkpointKinds.has(entry?.kind) || !Number.isSafeInteger(entry?.id)
          || ids.has(entry.id) || texts.has(text)) continue;
      ids.add(entry.id); texts.add(text);
      items.push(h('li', {key: entry.id, 'data-qode-checkpoint-kind': entry.kind}, text));
    }
    return items.length ? h('ul', {'aria-label': 'Research checkpoints', 'data-qode-checkpoints': '',
      style: {flex: '1 0 100%', minWidth: 0, maxHeight: 'min(8rem, 24dvh)', overflowY: 'auto', overflowWrap: 'anywhere',
        listStyle: 'none', margin: '0 0 2px', padding: 0, display: 'grid', gap: '2px',
        color: 'var(--dsw-alias-label-secondary)'}}, items) : null;
  }
  function duration(ms, precise = true) {
    const total = Math.max(0, Math.trunc(ms));
    const seconds = Math.floor(total / 1000);
    if (precise && total > 0 && total < 1000) return total + 'ms';
    const parts = [];
    if (seconds >= 86400) parts.push(Math.floor(seconds / 86400) + 'd');
    if (seconds >= 3600) parts.push(Math.floor(seconds / 3600) % 24 + 'h');
    if (seconds >= 60) parts.push(Math.floor(seconds / 60) % 60 + 'm');
    parts.push((precise ? (total % 60000) / 1000 : seconds % 60) + 's');
    return parts.join(' ');
  }
  function metric(label, ...values) {
    return h(React.Fragment, null, h('dt', null, label),
      h('dd', null, values.map((value, index) => h('span', {key: index}, value))));
  }
  function readings(snapshot, progress, now) {
    const {tokens, tools, approvals, compaction, model_requests: requests} = snapshot;
    const reported = 'Usage reported for ' + tokens.reported_requests + ' of ' + requests
      + (requests === 1 ? ' request' : ' requests');
    const age = now - progress.last_activity_at;
    const timing = settled.has(progress.phase) ? 'Duration ' + duration(progress.last_activity_at - progress.started_at, false)
      : age < 3000 ? 'Activity just now' : 'Last activity ' + duration(age, false) + ' ago';
    return h('dl', null,
      metric('Activity', 'Step ' + progress.step, timing),
      metric('Turn', duration(snapshot.duration_ms) + ' elapsed', requests + (requests === 1 ? ' model request' : ' model requests'),
        'First output ' + (snapshot.first_visible_output_ms === null ? 'unavailable' : duration(snapshot.first_visible_output_ms))),
      tokens.reported_requests === 0 ? metric('Tokens', reported) : metric('Tokens',
        'Input ' + token(tokens.input_tokens), 'Output ' + token(tokens.output_tokens),
        'Cache read ' + token(tokens.cached_input_tokens), 'Cache write ' + token(tokens.cache_write_tokens),
        'Reasoning ' + token(tokens.reasoning_tokens), reported),
      metric('Tools', tools.completed + ' completed', tools.failed + ' failed', tools.active + ' active'),
      metric('Approvals', token(approvals.count)),
      metric('Compactions', token(compaction.count), compaction.failures + ' failed'),
      compaction.count ? metric('Context', token(compaction.before_tokens) + ' to ' + token(compaction.after_tokens)
        + ' tokens (' + compaction.measurement_basis + ')') : null,
      metric('Busy time', 'Model ' + duration(snapshot.model_busy_ms), 'Tools ' + duration(tools.busy_ms),
        'Approvals ' + duration(approvals.busy_ms), 'Compaction ' + duration(compaction.busy_ms)));
  }
  function Diagnostics({sessionId, progress, now}) {
    const [snapshot, setSnapshot] = React.useState(null);
    const [error, setError] = React.useState('');
    React.useEffect(() => {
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
    }, [sessionId]);
    const exportSnapshot = () => {
      const url = URL.createObjectURL(new Blob([JSON.stringify(snapshot, null, 2) + '\n'], {type: 'application/json'}));
      const link = document.createElement('a'); link.href = url; link.download = 'qode-diagnostics-v1.json';
      link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
    };
    if (error || !snapshot) return h('p', {role: 'status'}, error || 'Collecting diagnostics');
    return h(React.Fragment, null, readings(snapshot, progress, now),
      h('footer', null,
        h('p', null, 'Relay coverage is ' + snapshot.coverage.relay
          + '. Busy times can overlap. Model time can include server wait and processing. Prefill, decode and screen paint times are unavailable.'),
        h('button', {className: 'qode-composer-control', type: 'button', onClick: exportSnapshot}, 'Export numerical snapshot')));
  }
  function PerformanceDetails({sessionId, progress, now}) {
    const dialog = React.useRef(null);
    const titleId = React.useId();
    const [open, setOpen] = React.useState(false);
    const show = () => { dialog.current.showModal(); setOpen(true); };
    return h(React.Fragment, null,
      h('button', {type: 'button', className: 'qode-composer-control qode-performance-trigger',
        'aria-haspopup': 'dialog', onClick: show}, 'Performance details'),
      h('dialog', {ref: dialog, className: 'qode-performance-details', 'aria-labelledby': titleId,
        closedby: 'any', onClose: () => setOpen(false)},
        h('header', null, h('h2', {id: titleId}, 'Performance details'),
          h('button', {className: 'qode-composer-control', type: 'button', onClick: () => dialog.current.close()}, 'Close')),
        open && h(Diagnostics, {sessionId, progress, now})));
  }
  function TaskProgress({sessionId}) {
    const [progress, setProgress] = React.useState(null);
    const [now, setNow] = React.useState(Date.now());
    React.useEffect(() => {
      const controller = new AbortController(); let timer;
      setProgress(null);
      if (!sessionId) return () => controller.abort();
      async function poll() {
        try {
          const response = await fetch('/api/qode/task-progress?session_id=' + encodeURIComponent(sessionId),
            {signal: AbortSignal.any([controller.signal, AbortSignal.timeout(5000)])});
          if (!response.ok) throw new Error('Task updates unavailable');
          const value = await response.json();
          if (!controller.signal.aborted) { setProgress(value.phase === 'idle' ? null : value); setNow(Date.now()); }
        } catch (error) {
          if (!controller.signal.aborted) setProgress(previous => previous && {...previous,
            label: 'Task updates unavailable', action: null, prefill_percent: null});
        } finally { if (!controller.signal.aborted) timer = setTimeout(poll, 500); }
      }
      void poll();
      return () => { controller.abort(); clearTimeout(timer); };
    }, [sessionId]);
    if (!progress) return null;
    return h('div', {'data-qode-task-progress': progress.phase, className: 'qode-task-progress'},
      h('span', {className: 'qode-task-label', role: 'status', 'aria-live': 'polite', style: {minWidth: 0}},
        activity(progress)),
      h(PerformanceDetails, {sessionId, progress, now}),
      h(Checkpoints, {key: progress.turn_id ?? progress.started_at, entries: progress.checkpoints}));
  }
  return {inject: ['slots'], apply(ctx) {
    ctx.slots.inject('conversation.input.dock', () => ctx.slots.register({
      name: 'conversation.input.dock', id: 'qode-task-progress', order: 20, inject: sessionId => ({sessionId}),
    }, ({sessionId}) => h(TaskProgress, {key: sessionId, sessionId})));
  }};
}});
