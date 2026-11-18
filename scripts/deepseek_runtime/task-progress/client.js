window.__ModuleLoader__.load({id: '@qode/task-progress', factory: require => {
  const React = require('react'), h = React.createElement;
  const token = value => value === null || value === undefined ? 'unknown' : value.toLocaleString();
  const seconds = value => (value / 1000).toFixed(3) + 's';
  function metric(label, ...values) {
    return h(React.Fragment, null, h('dt', null, label),
      h('dd', null, values.map((value, index) => h('span', {key: index}, value))));
  }
  function readings(snapshot) {
    const {tokens, tools, approvals, compaction, model_requests: requests} = snapshot;
    const reported = 'Usage reported for ' + tokens.reported_requests + ' of ' + requests
      + (requests === 1 ? ' request' : ' requests');
    return h('dl', null,
      metric('Turn', seconds(snapshot.duration_ms) + ' elapsed', requests + (requests === 1 ? ' model request' : ' model requests'),
        'First output ' + (snapshot.first_visible_output_ms === null ? 'unavailable' : seconds(snapshot.first_visible_output_ms))),
      tokens.reported_requests === 0 ? metric('Tokens', reported) : metric('Tokens',
        'Input ' + token(tokens.input_tokens), 'Output ' + token(tokens.output_tokens),
        'Cache read ' + token(tokens.cached_input_tokens), 'Cache write ' + token(tokens.cache_write_tokens),
        'Reasoning ' + token(tokens.reasoning_tokens), reported),
      metric('Tools', tools.completed + ' completed', tools.failed + ' failed', tools.active + ' active'),
      metric('Approvals', token(approvals.count)),
      metric('Compactions', token(compaction.count), compaction.failures + ' failed'),
      compaction.count ? metric('Context', token(compaction.before_tokens) + ' to ' + token(compaction.after_tokens)
        + ' tokens (' + compaction.measurement_basis + ')') : null,
      metric('Busy time', 'Model ' + seconds(snapshot.model_busy_ms), 'Tools ' + seconds(tools.busy_ms),
        'Approvals ' + seconds(approvals.busy_ms), 'Compaction ' + seconds(compaction.busy_ms)));
  }
  function Diagnostics({sessionId}) {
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
    return h(React.Fragment, null, readings(snapshot),
      h('footer', null,
        h('p', null, 'Relay coverage is ' + snapshot.coverage.relay
          + '. Busy times can overlap. Model time can include server wait and processing. Prefill, decode and screen paint times are unavailable.'),
        h('button', {className: 'qode-composer-control', type: 'button', onClick: exportSnapshot}, 'Export numerical snapshot')));
  }
  function PerformanceDetails({sessionId}) {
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
        open && h(Diagnostics, {sessionId})));
  }
  function ResearchCheckpoints({checkpoints}) {
    if (!checkpoints?.length) return null;
    const latest = h('span', {role: 'status', 'aria-live': 'polite'}, 'Research: ' + checkpoints.at(-1).text);
    return h('div', {className: 'qode-research-progress', 'data-qode-research-progress': true},
      latest,
      checkpoints.length > 1 && h('details', null, h('summary', null, 'Recent checkpoints'),
        h('ol', null, checkpoints.slice(0, -1).map(checkpoint => h('li', {key: checkpoint.id}, checkpoint.text)))));
  }
  const planStatuses = {pending: 'Pending', in_progress: 'In progress', supported: 'Supported', unresolved: 'Unresolved'};
  function ResearchPlan({plan}) {
    if (!plan?.items.length) return null;
    const supported = plan.items.filter(item => item.status === 'supported').length;
    const unresolved = plan.items.filter(item => item.status === 'unresolved').length;
    return h('details', {className: 'qode-research-plan', 'data-qode-research-plan': true},
      h('summary', null, h('span', {'aria-live': 'polite'},
        `Research plan · ${supported}/${plan.items.length} supported` + (unresolved ? `, ${unresolved} unresolved` : ''))),
      h('ul', null, plan.items.map(item => h('li', {key: item.id},
        h('strong', null, planStatuses[item.status]), ' ', item.question))));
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
          if (!controller.signal.aborted) {
            setProgress(value.phase === 'idle' && !value.research_plan?.items.length ? null : value);
            setNow(Date.now());
          }
        } catch (error) {
          if (!controller.signal.aborted) setProgress(previous => previous && {...previous, label: 'Task updates unavailable'});
        } finally { if (!controller.signal.aborted) timer = setTimeout(poll, 500); }
      }
      void poll();
      return () => { controller.abort(); clearTimeout(timer); };
    }, [sessionId]);
    if (!progress) return null;
    if (progress.phase === 'idle') return h('div', {className: 'qode-task-progress'},
      h(ResearchPlan, {plan: progress.research_plan}));
    const age = Math.max(0, Math.floor((now - progress.last_activity_at) / 1000));
    const finished = ['completed', 'failed', 'interrupted', 'blocked', 'limited', 'stopped'].includes(progress.phase);
    const timing = finished ? `Duration ${Math.max(0, Math.floor((progress.last_activity_at - progress.started_at) / 1000))}s` :
      age < 3 ? 'Activity just now' : `Last activity ${age}s ago`;
    return h('div', {'data-qode-task-progress': progress.phase, className: 'qode-task-progress'},
      h(ResearchCheckpoints, {key: progress.started_at, checkpoints: progress.research_checkpoints}),
      h(ResearchPlan, {plan: progress.research_plan}),
      h('span', {className: 'qode-task-label', role: 'status', 'aria-live': 'polite'}, progress.label),
      h('div', {className: 'qode-task-details'},
        [`Step ${progress.step}`, `Model requests ${progress.requests}`, `Tools completed ${progress.tools_completed}`,
          ...(progress.tools_failed ? [`Failed ${progress.tools_failed}`] : []),
          timing].map((text, index) => h('span', {key: index}, text))),
      h(PerformanceDetails, {sessionId}));
  }
  return {inject: ['slots'], apply(ctx) {
    ctx.slots.inject('conversation.input.dock', () => ctx.slots.register({
      name: 'conversation.input.dock', id: 'qode-task-progress', order: 20, inject: sessionId => ({sessionId}),
    }, ({sessionId}) => h(TaskProgress, {key: sessionId, sessionId})));
  }};
}});
