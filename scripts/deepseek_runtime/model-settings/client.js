window.__ModuleLoader__.load({id: '@qode/model-settings', factory: require => {
  const React = require('react');
  const {createPortal} = require('react-dom');
  const h = React.createElement;
  const models = globalThis.__QODE_MODEL_SETTINGS__?.models || [];
  const controlStyle = {font: 'inherit', color: 'inherit', background: 'transparent', border: '1px solid currentColor',
    borderRadius: '5px', padding: '6px 8px', maxWidth: '100%'};
  const valueAt = (settings, path) => path.reduce((value, key) => value?.[key], settings);
  function useSharedModel() {
    const [state, setState] = React.useState({status: 'checking', model: null, models: [], message: 'Checking loaded model'});
    React.useEffect(() => {
      const controller = new AbortController();
      let timer;
      async function update() {
        try {
          const response = await fetch('/api/qode/model-state', {credentials: 'same-origin',
            signal: AbortSignal.any([controller.signal, AbortSignal.timeout(6000)])});
          if (!response.ok) throw new Error('Loaded model status unavailable');
          const next = await response.json();
          if (!controller.signal.aborted) setState(next);
        } catch (error) {
          if (!controller.signal.aborted) setState({status: 'unavailable', model: null, models: [], message: error.message});
        } finally { if (!controller.signal.aborted) timer = setTimeout(update, 2000); }
      }
      void update();
      return () => { controller.abort(); clearTimeout(timer); };
    }, []);
    return state;
  }
  function SharedModel({sessionId, select}) {
    const state = useSharedModel();
    const selector = React.useRef(select);
    selector.current = select;
    React.useEffect(() => {
      if (state.model && sessionId) void selector.current(state.model.id).catch(() => {});
    }, [sessionId, state.model?.id]);
    return h('div', {style: {display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: '12px', fontSize: '14px'}},
      h(TaskProgress, {sessionId}),
      h(ChatSettings, {key: sessionId, sessionId, model: state.model}),
      h('details', {style: {position: 'relative'}},
      h('summary', {style: {cursor: 'pointer'}, title: 'One model shared by all conversations'},
        state.model ? state.model.name + ' (loaded)' : state.message),
      h('div', {style: {position: 'absolute', right: 0, bottom: '30px', zIndex: 30, width: '300px',
        maxWidth: '80vw', padding: '16px', borderRadius: '12px', background: 'var(--dsw-alias-bg-base, #252525)',
        border: '1px solid #777', boxShadow: '0 8px 24px #0004'}},
        h('p', {role: 'status'}, state.model ? 'This model serves every terminal and browser chat.' : state.message),
        state.models.map(model => h('p', {key: model.key}, model.name + (model.loaded ? ' (loaded)' : ' (not loaded)'))),
        h('p', null, 'To switch the shared model, use /models in the Qode terminal.'))));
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
          if (!controller.signal.aborted) setProgress(previous => previous && {...previous, label: 'Task updates unavailable'});
        } finally { if (!controller.signal.aborted) timer = setTimeout(poll, 500); }
      }
      void poll();
      return () => { controller.abort(); clearTimeout(timer); };
    }, [sessionId]);
    if (!progress) return null;
    const age = Math.max(0, Math.floor((now - progress.last_activity_at) / 1000));
    return h('div', {'data-qode-task-progress': progress.phase, style: {width: '100%', fontSize: '12px', lineHeight: 1.5}},
      h('div', {'aria-live': 'polite'}, progress.label),
      h('div', {style: {color: 'var(--dsw-alias-label-secondary)'}},
        `Step ${progress.step} · Model requests ${progress.requests} · Tools completed ${progress.tools_completed}`
        + (progress.tools_failed ? ` · Failed ${progress.tools_failed}` : '')
        + (age < 3 ? ' · Activity just now' : ` · Last activity ${age}s ago`)));
  }
  function NumberField({field, value, busy, style, edit}) {
    const presets = field.presets || [];
    const scale = field.display_scale || 1;
    const displayed = value === undefined || value === null ? '' : scale === 1 ? value : Number((value * scale).toPrecision(12));
    const [custom, setCustom] = React.useState(!presets.some(item => item.value === value));
    return h(React.Fragment, null,
      h('select', {value: custom ? 'custom' : String(value), disabled: busy, style,
        'aria-label': field.label + ' preset', onChange: event => {
          const isCustom = event.target.value === 'custom'; setCustom(isCustom);
          if (!isCustom) edit(field, Number(event.target.value));
        }}, presets.map(item => h('option', {key: item.value, value: String(item.value)}, item.label)),
        h('option', {value: 'custom'}, 'Custom value...')),
      custom && h('input', {type: 'number', value: displayed, required: field.path.length === 1,
        disabled: busy, min: field.min * scale, max: field.max * scale, step: field.type === 'int' ? 1 : 'any',
        'aria-label': 'Custom ' + field.label, placeholder: field.placeholder || 'LM Studio default', style,
        onChange: event => edit(field, event.target.value === '' ? null : Number(event.target.value) / scale)}));
  }
  async function request(input, path = '/api/qode/model-settings') {
    const response = await fetch(path, {
      method: 'POST', credentials: 'same-origin', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(input),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Unable to update settings');
    return data;
  }
  function ChatSettings({sessionId, model}) {
    const [open, setOpen] = React.useState(false), [record, setRecord] = React.useState(null);
    const [draft, setDraft] = React.useState({}), [message, setMessage] = React.useState('');
    const [busy, setBusy] = React.useState(false), [dirty, setDirty] = React.useState(false);
    const [reload, setReload] = React.useState(0);
    const [placement, setPlacement] = React.useState(null);
    const lifetime = React.useRef(0), button = React.useRef(null);
    React.useLayoutEffect(() => {
      if (!open) return;
      const composer = button.current?.closest('[data-composer-card]');
      function position() {
        const anchor = button.current.getBoundingClientRect(), area = composer?.getBoundingClientRect();
        const width = Math.min(372, window.innerWidth - 32, area ? area.width - 16 : Infinity);
        const left = Math.max(16, area ? area.left + 8 : 16, Math.min(anchor.right - width, window.innerWidth - width - 16));
        setPlacement({left, width, bottom: Math.max(16, window.innerHeight - anchor.top + 8),
          maxHeight: Math.max(120, Math.min(window.innerHeight * .65, anchor.top - 24))});
      }
      position();
      const observer = new ResizeObserver(position);
      observer.observe(composer || button.current);
      window.addEventListener('resize', position);
      window.addEventListener('scroll', position, true);
      return () => { observer.disconnect(); window.removeEventListener('resize', position);
        window.removeEventListener('scroll', position, true); };
    }, [open]);
    React.useEffect(() => {
      const generation = ++lifetime.current;
      if (!open || !sessionId) return;
      setRecord(null); setMessage(''); setDirty(false); setBusy(true);
      request({action: 'read', session_id: sessionId}, '/api/qode/thread-settings').then(data => {
        if (generation === lifetime.current) { setRecord(data); setDraft(data.settings); }
      }).catch(error => { if (generation === lifetime.current) setMessage(error.message); })
        .finally(() => { if (generation === lifetime.current) setBusy(false); });
      return () => { lifetime.current++; };
    }, [open, sessionId, reload]);
    function edit(field, value) {
      setDraft(previous => ({...previous, [field.path[0]]: value}));
      setDirty(true); setMessage('');
    }
    function close() { setOpen(false); button.current?.focus(); }
    async function save(event) {
      event.preventDefault();
      const generation = lifetime.current;
      setBusy(true); setMessage('');
      try {
        const data = await request({action: 'save', session_id: sessionId, settings: draft,
          revision: record.revision}, '/api/qode/thread-settings');
        if (generation !== lifetime.current) return;
        setRecord(data); setDraft(data.settings); setDirty(false);
        setMessage(Object.keys(data.execution_overrides || {}).length ?
          'Saved for this chat. Temporary launch overrides still apply.' : 'Saved for this chat. Applies to its next request.');
      } catch (error) { if (generation === lifetime.current) setMessage(error.message); }
      finally { if (generation === lifetime.current) setBusy(false); }
    }
    const capacity = model?.loadedContextTokens ?? model?.contextWindow;
    const overrides = record?.execution_overrides || {};
    const executionContext = overrides.context_tokens ?? draft.context_tokens;
    const effective = Number.isFinite(capacity) && Number.isFinite(executionContext)
      ? Math.min(capacity, executionContext) : null;
    const overrideLabels = [
      ['context_tokens', 'context', ' tokens'], ['max_output_tokens', 'maximum output', ' tokens'],
      ['temperature', 'temperature', ''],
    ].filter(([key]) => overrides[key] !== undefined)
      .map(([key, label, unit]) => label + ' ' + overrides[key].toLocaleString() + unit);
    return h('div', {style: {position: 'relative'}},
      h('button', {ref: button, type: 'button', style: controlStyle, disabled: !sessionId,
        'aria-expanded': open, 'aria-haspopup': 'dialog', 'data-session-id': sessionId,
        onClick: () => setOpen(value => !value)}, 'Chat settings'),
      open && placement && createPortal(h('form', {onSubmit: save, role: 'dialog', 'aria-label': 'Chat settings',
        onKeyDown: event => { if (event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); close(); } },
        style: {position: 'fixed', zIndex: 1000, boxSizing: 'border-box', ...placement,
          overflow: 'auto', padding: '16px', borderRadius: '12px',
          background: 'var(--dsw-alias-bg-base, #252525)', border: '1px solid #777', boxShadow: '0 8px 24px #0004'}},
        h('h3', {style: {marginTop: 0}}, 'Chat settings'),
        h('p', null, 'These values stay with this chat when the shared model changes.'),
        record && h('div', {style: {display: 'grid', gap: '14px'}}, record.fields.map(field =>
          h('label', {key: field.path[0], style: {display: 'grid', gap: '6px'}}, field.label,
            field.type === 'enum' ? h('select', {'aria-label': field.label,
              value: valueAt(draft, field.path) ?? field.default, disabled: busy, style: controlStyle,
              onChange: event => edit(field, event.target.value)},
              field.choices.map(value => h('option', {key: value, value}, field.choice_labels?.[value] ?? value))) :
            h(NumberField, {key: sessionId + ':' + record.revision + ':' + field.path[0], field,
              value: valueAt(draft, field.path), busy, style: controlStyle, edit}),
            field.description && h('small', null, field.description)))),
        record && h('p', null, effective === null ? 'Load a model to see this chat’s effective context limit.' :
          'Loaded context limit: ' + capacity.toLocaleString() + ' tokens. Effective chat limit: ' + effective.toLocaleString() + ' tokens.'),
        overrideLabels.length > 0 && h('p', null, 'Temporary launch overrides: ' + overrideLabels.join('; ') +
          '. Saved chat values stay unchanged.'),
        h('p', null, 'Model loading, GPU settings and prediction slots are shared across chats. A larger chat limit requires enough loaded context.'),
        h('p', {role: 'status', 'aria-live': 'polite'}, message || (busy && !record ? 'Loading chat settings…' : '')),
        h('div', {style: {display: 'flex', flexWrap: 'wrap', gap: '8px'}},
          h('button', {type: 'submit', disabled: busy || !dirty || !record, style: controlStyle}, busy && record ? 'Saving…' : 'Save chat settings'),
          h('button', {type: 'button', disabled: busy, style: controlStyle, onClick: () => setReload(value => value + 1)}, 'Reload saved values'),
          h('button', {type: 'button', style: controlStyle, onClick: close}, 'Close'))), document.body));
  }
  function ModelSettings() {
    const [key, setKey] = React.useState(models[0]?.key || '');
    const [record, setRecord] = React.useState(null);
    const [draft, setDraft] = React.useState({});
    const [message, setMessage] = React.useState('');
    const [busy, setBusy] = React.useState(false);
    const [dirty, setDirty] = React.useState(false);
    React.useEffect(() => {
      let current = true;
      setRecord(null); setMessage(''); setDirty(false);
      if (key) request({action: 'read', key}).then(data => {
        if (current) { setRecord(data); setDraft(data.settings); }
      }).catch(error => { if (current) setMessage(error.message); });
      return () => { current = false; };
    }, [key]);
    function edit(field, value) {
      setDraft(previous => {
        const next = structuredClone(previous);
        let target = next;
        for (const part of field.path.slice(0, -1)) target = target[part] ||= {};
        if (value === null && field.path.length > 1) delete target[field.path.at(-1)];
        else target[field.path.at(-1)] = value;
        return next;
      });
      setDirty(true); setMessage('');
    }
    async function save(event) {
      event.preventDefault(); setBusy(true); setMessage('');
      try {
        const data = await request({action: 'save', key, settings: draft, revision: record.revision});
        setRecord(data); setDraft(data.settings); setDirty(false);
        setMessage('Saved for this model. Reload the model to apply changed load settings. All chats share the loaded model.');
      } catch (error) { setMessage(error.message); }
      finally { setBusy(false); }
    }
    return h('section', {style: {padding: '20px', maxWidth: '720px'}},
      h('h2', null, 'Local model defaults'),
      h('p', null, 'Saved per model and shared by Qode terminal and web. Context, output and temperature seed new chats; existing chats keep their own settings.'),
      h('p', null, 'Loading and hardware settings apply to the model shared by every chat. Saving does not load a model or interrupt a request.'),
      h('label', {style: {display: 'grid', gap: '8px', margin: '20px 0'}}, 'Model',
        h('select', {value: key, disabled: busy, style: controlStyle, onChange: event => {
          if (!dirty || confirm('Discard unsaved model settings?')) setKey(event.target.value);
        }}, models.map(model => h('option', {key: model.key, value: model.key}, model.name)))),
      record && h('form', {onSubmit: save},
        h('p', null, record.configured ? 'Using a saved model profile.' : 'No saved profile. These are global defaults; their memory fit is unverified.'),
        h('div', {style: {display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(230px, 1fr))', alignItems: 'start', gap: '16px'}},
          record.fields.map(original => {
            const field = original.path.length === 1 ? {...original, label: {
              context_tokens: 'Loaded context tokens / new-chat default',
              max_output_tokens: 'New-chat maximum output tokens', temperature: 'New-chat temperature',
            }[original.path[0]] || original.label} : original;
            const value = valueAt(draft, field.path);
            return h('label', {key: field.path.join('.'), style: {display: 'grid', gap: '6px'}}, field.label,
              field.type === 'enum' ? h('select', {value: value || '', disabled: busy, style: controlStyle,
                onChange: event => edit(field, event.target.value)},
                !value && h('option', {value: '', disabled: true}, 'LM Studio default'),
                field.choices.map(choice => h('option', {key: choice, value: choice}, choice))) :
              field.type === 'bool' ? h('select', {value: value === undefined ? '' : String(value), disabled: busy, style: controlStyle,
                onChange: event => edit(field, event.target.value === 'true')},
                value === undefined && h('option', {value: '', disabled: true}, 'LM Studio default'),
                h('option', {value: 'true'}, 'On'), h('option', {value: 'false'}, 'Off')) :
              h(NumberField, {key: key + field.path.join('.'), field, value, busy, style: controlStyle, edit}),
              field.description && h('small', null, field.description));
          })),
        h('p', null, 'Presets are common values, not memory-fit guarantees. Context is shared across slots when unified cache is enabled.'),
        h('button', {type: 'submit', disabled: busy || !dirty, style: controlStyle}, busy ? 'Saving…' : 'Save model defaults')),
      h('p', {role: 'status', 'aria-live': 'polite'}, message));
  }
  return {inject: ['slots', 'remote', 'remote.session'], apply(ctx) {
    ctx.slots.inject('conversation.input.model', () => ctx.slots.register({
      name: 'conversation.input.model', id: 'qode-shared-model',
      inject: sessionId => ({sessionId, select: model => ctx.remote.session.selectModel({sessionId, provider: 'qode-local', model})}),
    }, SharedModel));
    ctx.slots.inject('settings.section', () => ctx.slots.register({
      name: 'settings.section', id: 'qode-model-defaults', order: 11, label: () => 'Local model defaults',
    }, ModelSettings));
  }};
}});
