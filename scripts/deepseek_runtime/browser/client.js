window.__ModuleLoader__.load({id: '@qode/browser', factory: require => {
  const React = require('react'), h = React.createElement;
  async function request(input, signal) {
    const response = await fetch('/api/qode/browser', {method: 'POST', credentials: 'same-origin',
      headers: {'Content-Type': 'application/json'}, body: JSON.stringify(input), signal});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Browser request failed');
    return data;
  }
  function BrowserPanel() {
    const [frame, setFrame] = React.useState(null), [pageId, setPageId] = React.useState('');
    const [url, setUrl] = React.useState(''), [text, setText] = React.useState('');
    const [error, setError] = React.useState(''), [busy, setBusy] = React.useState(false);
    React.useEffect(() => {
      const controller = new AbortController(); let timer;
      async function refresh() {
        try {
          const next = await request({action: 'frame', ...(pageId ? {pageId} : {})}, controller.signal);
          setFrame(next);
          if (pageId && next.pageId && pageId !== next.pageId) setPageId(next.pageId);
        } catch (e) { if (!controller.signal.aborted) setError(e.message); }
        if (!controller.signal.aborted) timer = setTimeout(refresh, 1000);
      }
      refresh();
      return () => { controller.abort(); clearTimeout(timer); };
    }, [pageId]);
    async function act(action, fields = {}) {
      if (busy) return;
      setBusy(true); setError('');
      try {
        const result = await request({action, ...(pageId || frame?.pageId ? {pageId: pageId || frame.pageId} : {}), ...fields});
        if (result.pageId) setPageId(result.pageId);
        if (action === 'stop' || action === 'close') { setPageId(''); setFrame(null); }
        else setFrame(await request({action: 'frame', pageId: result.pageId || pageId || frame?.pageId}));
      } catch (e) { setError(e.message); }
      finally { setBusy(false); }
    }
    const style = {font: 'inherit', color: 'inherit', background: 'transparent', border: '1px solid #666', borderRadius: 5, padding: '5px 8px'};
    const button = (label, action) => h('button', {type: 'button', disabled: busy, style, onClick: action}, label);
    return h('section', {style: {height: '100%', display: 'flex', flexDirection: 'column', gap: 8, padding: 10, overflow: 'auto'}},
      h('form', {style: {display: 'flex', gap: 6}, onSubmit: e => { e.preventDefault(); act('open', {url}); }},
        h('input', {value: url, placeholder: 'Enter a web address', 'aria-label': 'Browser address',
          style: {...style, flex: 1, minWidth: 80}, onChange: e => setUrl(e.target.value)}),
        h('button', {style, disabled: busy}, 'Go'), button('New tab', () => act('open', {pageId: undefined, url: 'about:blank'}))),
      h('div', {style: {display: 'flex', flexWrap: 'wrap', gap: 6}},
        button('Back', () => act('back')), button('Forward', () => act('forward')), button('Reload', () => act('reload')),
        button('Close tab', () => act('close')), button('Stop browser', () => act('stop'))),
      frame?.tabs?.length > 0 && h('select', {value: pageId || frame.pageId || '', style,
        'aria-label': 'Browser tabs', onChange: e => { setPageId(e.target.value); setError(''); }},
        frame.tabs.map(tab => h('option', {key: tab.id, value: tab.id}, tab.title || tab.url))),
      h('div', {style: {fontSize: 12, overflowWrap: 'anywhere'}}, frame?.url || 'Dedicated Qode browser. Sign-ins stay in this profile.'),
      error && h('p', {role: 'alert'}, error),
      !frame?.image && h('p', null, 'Enter an address and select Go to start browsing.'),
      frame?.image && h('img', {src: 'data:image/jpeg;base64,' + frame.image, alt: 'Live browser page; click to interact',
        draggable: false, tabIndex: 0, style: {width: '100%', height: 'auto', outline: '1px solid #666', cursor: 'pointer'},
        onClick: e => { const r = e.currentTarget.getBoundingClientRect(); act('pointer', {x: (e.clientX-r.left)*frame.width/r.width, y: (e.clientY-r.top)*frame.height/r.height}); },
        onKeyDown: e => { if (['Enter','Tab','Backspace','Escape','ArrowUp','ArrowDown','ArrowLeft','ArrowRight'].includes(e.key)) {
          e.preventDefault(); act('key', {key: e.key}); } },
      }),
      h('form', {style: {display: 'flex', gap: 6}, onSubmit: e => { e.preventDefault(); act('text', {text}); setText(''); }},
        h('input', {value: text, 'aria-label': 'Text for focused browser field', placeholder: 'Text for the focused page field',
          style: {...style, flex: 1, minWidth: 80}, onChange: e => setText(e.target.value)}),
        h('button', {style, disabled: busy}, 'Type'), button('Enter', () => act('key', {key: 'Enter'}))),
      h('div', {style: {display: 'flex', gap: 6}}, button('Scroll up', () => act('scroll', {delta: -600})),
        button('Scroll down', () => act('scroll', {delta: 600}))),
      h('small', null, busy ? 'Working…' : 'Browser tabs and sign-ins are shared with Qode terminal browsing.'));
  }
  return {inject: ['slots', 'sidebarRightTabs'], apply(ctx) {
    ctx.effect(() => ctx.sidebarRightTabs.register({id: '@qode/browser', kind: 'qode-browser',
      title: () => 'Browser', guide: [{id: 'open', order: 25, title: () => 'Browser', description: () => 'Browse with Qode’s dedicated browser'}]}));
    ctx.effect(() => ctx.slots.inject('sidebar.right.pane.tab', () => ctx.slots.register({
      name: 'sidebar.right.pane.tab', key: '@qode/browser',
    }, BrowserPanel)));
  }};
}});
