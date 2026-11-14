window.__ModuleLoader__.load({id: '@qode/skill-preflight', factory: require => {
  const React = require('react');
  const h = React.createElement;
  function SkillCheck({sessionId}) {
    const [name, setName] = React.useState('');
    const [reportPath, setReportPath] = React.useState('');
    const [result, setResult] = React.useState(null);
    const [catalog, setCatalog] = React.useState(null);
    const [message, setMessage] = React.useState('');
    const [busy, setBusy] = React.useState(false);
    const abort = React.useRef();
    React.useEffect(() => {
      setResult(null); setCatalog(null); setMessage(''); setBusy(false);
      return () => abort.current?.abort();
    }, [sessionId]);
    async function discover(event) {
      event.preventDefault(); event.stopPropagation(); abort.current?.abort();
      setBusy(true); setMessage(''); setResult(null);
      const controller = new AbortController(); abort.current = controller;
      try {
        const response = await fetch('/api/qode/skills/list', {method: 'POST', credentials: 'same-origin',
          headers: {'Content-Type': 'application/json'}, signal: controller.signal,
          body: JSON.stringify({session_id: sessionId})});
        const data = await response.json();
        if (!response.ok || data.error) throw new Error(data.error || 'Skill discovery unavailable.');
        if (!controller.signal.aborted) setCatalog(data);
      } catch (error) { if (!controller.signal.aborted) setMessage(error.message); }
      finally { if (!controller.signal.aborted) setBusy(false); }
    }
    async function check(event) {
      event.preventDefault(); event.stopPropagation(); abort.current?.abort();
      setBusy(true); setMessage(''); setResult(null);
      const controller = new AbortController(); abort.current = controller;
      try {
        const response = await fetch('/api/qode/skills/check', {method: 'POST', credentials: 'same-origin',
          headers: {'Content-Type': 'application/json'}, signal: controller.signal,
          body: JSON.stringify({session_id: sessionId, name: name.trim(),
            ...(reportPath.trim() ? {report_path: reportPath.trim()} : {})})});
        const data = await response.json();
        if (!response.ok || data.error) throw new Error(data.error || 'Skill inspection unavailable.');
        if (!controller.signal.aborted) setResult(data);
      } catch (error) { if (!controller.signal.aborted) setMessage(error.message); }
      finally { if (!controller.signal.aborted) setBusy(false); }
    }
    return h('details', {'data-qode-skill-preflight': true, style: {fontSize: '12px', margin: '4px auto', maxWidth: '720px', width: '100%',
      color: 'var(--dsw-alias-label-secondary)'}},
      h('summary', null, 'Advanced skill prerequisites'),
      h('form', {onSubmit: check, style: {padding: '12px', display: 'grid', gap: '8px'}},
        h('p', {style: {margin: 0}}, 'Inspect declared prerequisites without running skill scripts or sending model requests.'),
        h('button', {type: 'button', onClick: discover, disabled: busy || !sessionId}, 'List native skills'),
        catalog && h('div', null,
          h('p', null, catalog.returned_count + ' of ' + catalog.discovered_count + ' native winning skills. '
            + (catalog.truncated ? 'List truncated. ' : '')
            + (catalog.coverage.discovery_complete ? '' : 'Native discovery is incomplete. ')
            + 'Prerequisites stay unchecked until you select a skill and request a check.'),
          h('label', null, 'Discovered skill ', h('select', {'aria-label': 'Discovered skill',
            value: catalog.skills.some(skill => skill.name === name) ? name : '',
            onChange: event => {setName(event.target.value); setResult(null);}},
            h('option', {value: ''}, 'Select a skill'),
            catalog.skills.map(skill => h('option', {key: skill.name, value: skill.name}, skill.name + '; '
              + (result?.name === skill.name ? 'prerequisites ' + (result.declarations ?? 'unchecked') + '; ' + result.status : 'prerequisites unchecked'))))),
          catalog.skills.find(skill => skill.name === name) && h('p', null,
            catalog.skills.find(skill => skill.name === name).description),
          h('p', null, 'Listing preserves native source precedence and invocation controls. Presence does not establish capability.')),
        h('label', null, 'Skill name ', h('input', {'aria-label': 'Skill name', value: name, maxLength: 256, required: true,
          pattern: '[a-z0-9]+(-[a-z0-9]+)*', onChange: event => {setName(event.target.value); setResult(null);}})),
        h('label', null, 'Evaluator report (optional local path) ', h('input', {'aria-label': 'Evaluator report path', value: reportPath, maxLength: 4096,
          onChange: event => setReportPath(event.target.value)})),
        h('button', {type: 'submit', disabled: busy || !sessionId}, busy ? 'Checking...' : 'Check prerequisites'),
        h('p', {role: 'status', 'aria-live': 'polite'}, message || (result ? result.name + ': ' + result.status : '')),
        result && h('div', null,
          result.error && h('p', null, result.error),
          result.skill && h('p', null, 'Provider: ' + result.skill.provider + '; source: ' + result.skill.source),
          h('ul', null, result.checks.map((row, index) => h('li', {key: index}, row.kind +
            (row.name ? ': ' + row.name : '') + ': ' + row.status + (row.reason ? '. ' + row.reason : '')))),
          result.coverage.limitations.map((line, index) => h('p', {key: index}, line)))));
  }
  return {inject: ['slots'], apply(ctx) {
    ctx.slots.inject('conversation.input.dock', () => ctx.slots.register({
      name: 'conversation.input.dock', id: 'qode-skill-preflight',
      inject: sessionId => ({sessionId}),
    }, SkillCheck));
  }};
}});
