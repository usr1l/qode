window.__ModuleLoader__.load({id: '@qode/model-settings', factory: require => {
  const React = require('react');
  const {createPortal} = require('react-dom');
  const h = React.createElement;
  const models = globalThis.__QODE_MODEL_SETTINGS__?.models || [];
  const composerCss = `
    .qode-model-controls { display: flex; align-items: center; gap: 4px; min-width: 0; font-size: 13px; }
    .qode-composer-control { display: flex; align-items: center; justify-content: center; gap: 6px;
      box-sizing: border-box; min-height: 32px; padding: 4px 8px; border: 0; border-radius: 8px;
      background: transparent; color: var(--dsw-alias-label-secondary); font: inherit;
      line-height: 20px; cursor: pointer; white-space: nowrap; }
    .qode-composer-control:hover:not(:disabled), .qode-composer-control[aria-expanded="true"],
    details[open] > .qode-composer-control { background: var(--dsw-alias-interactive-bg-hover); }
    .qode-composer-control:focus-visible { outline: 2px solid var(--dsw-alias-state-business-primary); outline-offset: 2px; }
    .qode-composer-control:disabled { opacity: .5; cursor: default; }
    .qode-composer-control svg { width: 16px; height: 16px; flex: none; }
    .qode-control-text { display: var(--dsh-composer-model-text-display, block); }
    .qode-model-menu { position: relative; min-width: 0; }
    .qode-model-menu > summary { list-style: none; }
    .qode-model-menu > summary::-webkit-details-marker { display: none; }
    .qode-model-name { max-width: min(24cqw, 280px); overflow: hidden; text-overflow: ellipsis; }
    .qode-model-compact { display: var(--dsh-composer-model-icon-display, none); }
    .qode-model-menu .qode-model-chevron { width: 12px; height: 12px; }
    .qode-model-popover { position: absolute; right: 0; bottom: calc(100% + 10px); z-index: 30;
      width: 300px; max-width: calc(100vw - 40px); max-height: 50vh; overflow: auto;
      box-sizing: border-box; padding: 14px 16px; border-radius: 12px;
      background: var(--dsw-alias-bg-base);
      border: 1px solid var(--dsw-alias-border-l2); box-shadow: var(--dsw-elevation-panel);
      color: var(--dsw-alias-label-primary); font-size: 13px; line-height: 1.5; white-space: normal; }
    .qode-model-popover p { margin: 0 0 10px; }
    .qode-model-popover p:last-child { margin: 0; color: var(--dsw-alias-label-secondary); }
    .qode-settings-dialog { position: fixed; z-index: 1000; box-sizing: border-box; overflow: auto;
      padding: 16px; border-radius: 12px; outline: none;
      background: var(--dsw-alias-bg-base);
      border: 1px solid var(--dsw-alias-border-l2); box-shadow: var(--dsw-elevation-panel);
      color: var(--dsw-alias-label-primary); font-size: 13px; line-height: 20px; }
    .qode-settings-dialog h3 { margin: 0; font-size: 15px; line-height: 22px; }
    .qode-settings-dialog p { margin: 12px 0; }
    .qode-settings-dialog small { color: var(--dsw-alias-label-secondary); line-height: 18px; }
    .qode-settings-dialog button { cursor: pointer; }
    .qode-settings-dialog button:disabled { opacity: .45; cursor: default; }
    .qode-settings-dialog button[type="submit"] {
      background: var(--dsw-alias-button-info-fill) !important; color: white !important; border-color: transparent !important; }
    .qode-settings-dialog :is(input, select, button):focus-visible {
      outline: 2px solid var(--dsw-alias-state-business-primary); outline-offset: 2px; }
    .qode-task-progress { display: flex; align-items: baseline; flex-wrap: wrap; gap: 4px 16px;
      width: calc(100% - var(--dsh-composer-side-clearance) * 2);
      max-width: var(--dsh-composer-card-max-width); margin: 0 auto;
      box-sizing: border-box; min-width: 0; padding: 8px 14px;
      border: 1px solid var(--dsw-alias-border-l2); border-radius: 10px;
      background: var(--dsw-alias-bg-base); color: var(--dsw-alias-label-primary);
      font-size: 12px; line-height: 18px; overflow-wrap: anywhere; }
    .qode-task-label { font-weight: 500; }
    .qode-task-details { display: flex; flex-wrap: wrap; gap: 2px 12px;
      color: var(--dsw-alias-label-secondary); font-variant-numeric: tabular-nums; }
    .qode-task-details > span { white-space: nowrap; }
  `;
  function icon(kind, className) {
    const paths = {settings: 'M3 4h10M3 8h10M3 12h10M6 2v4M10 6v4M6 10v4',
      model: 'M3 4c0-3 10-3 10 0v8c0 3-10 3-10 0V4Zm0 0c0 3 10 3 10 0M3 8c0 3 10 3 10 0',
      chevron: 'm4 6 4 4 4-4'};
    return h('svg', {viewBox: '0 0 16 16', fill: 'none', stroke: 'currentColor', strokeWidth: 1.4,
      strokeLinecap: 'round', strokeLinejoin: 'round', 'aria-hidden': true, className}, h('path', {d: paths[kind]}));
  }
  const controlStyle = {font: 'inherit', color: 'inherit', background: 'transparent', border: '1px solid var(--dsw-alias-border-l2)',
    borderRadius: '5px', padding: '6px 8px', maxWidth: '100%'};
  const valueAt = (settings, path) => path.reduce((value, key) => value?.[key], settings);
  const budgetEfforts = ['on', 'medium'];
  function fieldsForDraft(record, draft) {
    return record.fields.filter(field => field.path[0] !== 'reasoning_budget_tokens'
      || budgetEfforts.includes(draft.reasoning_effort) && (!field.unavailable || draft.reasoning_budget_tokens !== undefined))
      .map(field => {
        if (field.path[0] !== 'reasoning_budget_tokens') return field;
        const output = draft.max_output_tokens, budget = draft.reasoning_budget_tokens;
        const max = Math.min(field.max, output - 1);
        let description = field.description;
        if (!field.unavailable) {
          description += ' Total output limit: ' + output.toLocaleString() + ' tokens.';
          if (max < field.min) description += ' Increase maximum output before adding a thinking cap.';
          else if (budget !== undefined) description += budget < output
            ? ' Budget left after the full thinking cap: ' + (output - budget).toLocaleString() + ' tokens for the answer and tool calls.'
            : ' Lower the thinking cap or increase maximum output before saving.';
        }
        return {...field, max, description, unavailable: field.unavailable || max < field.min,
          presets: (field.presets || []).filter(item => item.value <= max)};
      });
  }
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
    const label = state.model ? state.model.name : state.status === 'checking' ? 'Checking model…' :
      state.status === 'unavailable' ? 'Model unavailable' : 'No model loaded';
    const description = state.model ? state.model.name + ' (loaded)' : state.message;
    return h('div', {className: 'qode-model-controls'},
      h(ChatSettings, {key: sessionId, sessionId, model: state.model}),
      h('details', {className: 'qode-model-menu', onKeyDown: event => {
        if (event.key === 'Escape') { event.preventDefault(); event.stopPropagation();
          event.currentTarget.open = false; event.currentTarget.querySelector('summary').focus(); }
      }},
      h('summary', {className: 'qode-composer-control', tabIndex: 0,
        'aria-label': description, title: description + '. One model shared by all conversations.'},
        icon('model', 'qode-model-compact'), h('span', {className: 'qode-control-text qode-model-name'}, label),
        icon('chevron', 'qode-model-chevron')),
      h('div', {className: 'qode-model-popover'},
        h('p', {role: 'status'}, state.model ? 'This model serves every terminal and browser chat.' : state.message),
        state.models.map(model => h('p', {key: model.key}, model.name + (model.loaded ? ' (loaded)' : ' (not loaded)'))),
        h('p', null, 'To switch the shared model, use /models in the Qode terminal.'))));
  }
  function ToolPolicy({sessionId}) {
    const [snapshot, setSnapshot] = React.useState(null);
    const [message, setMessage] = React.useState('');
    const [busy, setBusy] = React.useState(false);
    const lifetime = React.useRef(0), abort = React.useRef();
    React.useEffect(() => {
      lifetime.current++; setSnapshot(null); setMessage(''); setBusy(false);
      return () => { lifetime.current++; abort.current?.abort(); };
    }, [sessionId]);
    async function inspect(action) {
      const generation = ++lifetime.current;
      abort.current?.abort(); const controller = new AbortController(); abort.current = controller;
      setBusy(true); setMessage('');
      try {
        const response = await fetch('/api/qode/tools', {method: 'POST', credentials: 'same-origin',
          headers: {'Content-Type': 'application/json'}, signal: controller.signal,
          body: JSON.stringify({action, session_id: sessionId})});
        const value = await response.json();
        if (!response.ok || value.error) throw new Error(value.error || 'Tool inspection unavailable.');
        if (value.schema !== 'qode.tool-policy' || value.version !== 1) throw new Error('Unsupported tool snapshot.');
        if (generation === lifetime.current) {
          setSnapshot(value);
          if (action === 'reset') setMessage('Discovered groups reset. Saved overrides still apply.');
        }
      } catch (error) { if (generation === lifetime.current && !controller.signal.aborted) setMessage(error.message); }
      finally { if (generation === lifetime.current) setBusy(false); }
    }
    return h('div', {className: 'qode-tool-inspection'},
      h('p', null, 'Tool visibility and native execution permissions are separate. Inspect saved policy without running a model.'),
      h('button', {type: 'button', disabled: busy || !sessionId, onClick: () => void inspect('read')},
        busy ? 'Inspecting...' : 'Inspect tool access'),
      snapshot && h(React.Fragment, null,
        h('p', null, 'Saved tool policy: ' + snapshot.configured_label + '. Discovered groups: '
          + (snapshot.discovered_groups.join(', ') || 'none') + '.'),
        h('p', null, snapshot.admitted_basis === 'no-request-yet' ? 'No model request has admitted tools yet.'
          : 'Last model request admitted ' + snapshot.last_admitted_tools.length + ' tools. This does not approve execution.'),
        h('button', {type: 'button', disabled: busy || !snapshot.reset_allowed,
          onClick: () => void inspect('reset')}, 'Reset discovered tools'),
        !snapshot.reset_allowed && h('p', null, snapshot.reset_reason)),
      h('p', {role: 'status'}, message));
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
    const finished = ['completed', 'failed', 'interrupted', 'blocked', 'limited', 'stopped'].includes(progress.phase);
    const timing = finished ? `Duration ${Math.max(0, Math.floor((progress.last_activity_at - progress.started_at) / 1000))}s` :
      age < 3 ? 'Activity just now' : `Last activity ${age}s ago`;
    return h('div', {'data-qode-task-progress': progress.phase, className: 'qode-task-progress'},
      h('span', {className: 'qode-task-label', role: 'status', 'aria-live': 'polite'}, progress.label),
      h('div', {className: 'qode-task-details'},
        [`Step ${progress.step}`, `Model requests ${progress.requests}`, `Tools completed ${progress.tools_completed}`,
          ...(progress.tools_failed ? [`Failed ${progress.tools_failed}`] : []),
          timing].map((text, index) => h('span', {key: index}, text))));
  }
  function NumberField({field, value, busy, style, edit}) {
    const presets = field.presets || [];
    const scale = field.display_scale || 1;
    const displayed = value === undefined || value === null ? '' : scale === 1 ? value : Number((value * scale).toPrecision(12));
    const [custom, setCustom] = React.useState(!presets.some(item => item.value === value));
    const showCustom = custom || !presets.some(item => item.value === value);
    if (field.unavailable) return h(React.Fragment, null,
      value !== undefined && value !== null && h('span', null, value.toLocaleString() + ' tokens saved'),
      value !== undefined && value !== null && h('button', {type: 'button', disabled: busy, style,
        onClick: () => edit(field, null)}, 'Clear thinking budget'));
    return h(React.Fragment, null,
      h('select', {value: showCustom ? 'custom' : String(value), disabled: busy, style,
        'aria-label': field.label + ' preset', onChange: event => {
          const isCustom = event.target.value === 'custom'; setCustom(isCustom);
          if (!isCustom) edit(field, Number(event.target.value));
        }}, presets.map(item => h('option', {key: item.value, value: String(item.value)}, item.label)),
        h('option', {value: 'custom'}, 'Custom value...')),
      showCustom && h('input', {type: 'number', value: displayed, required: !field.optional && field.path.length === 1,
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
    const lifetime = React.useRef(0), button = React.useRef(null), dialog = React.useRef(null);
    React.useEffect(() => {
      if (open && placement) dialog.current?.focus({preventScroll: true});
    }, [open, Boolean(placement)]);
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
      setDraft(previous => {
        const key = field.path[0], next = {...previous};
        if (field.optional && value === null) delete next[key];
        else next[key] = value;
        if (key === 'reasoning_effort' && !budgetEfforts.includes(value)) delete next.reasoning_budget_tokens;
        return next;
      });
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
          'Saved for this chat. Temporary launch overrides still apply.' : 'Saved for this chat. Applies to its next turn.');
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
      ['temperature', 'temperature', ''], ['reasoning_effort', 'thinking', ''],
    ].filter(([key]) => overrides[key] !== undefined)
      .map(([key, label, unit]) => label + ' ' + overrides[key].toLocaleString() + unit);
    const reasoning = model?.reasoning;
    const effort = overrides.reasoning_effort ?? record?.settings.reasoning_effort ?? 'auto';
    const effectiveEffort = effort === 'auto' ? reasoning?.default : effort;
    const option = reasoning?.options?.find(item => item.value === effectiveEffort);
    const budget = budgetEfforts.includes(effort) ? record?.settings.reasoning_budget_tokens : undefined;
    const output = overrides.max_output_tokens ?? record?.settings.max_output_tokens;
    const thinking = effort === 'auto' ? 'Model default' + (option ? ' (' + option.label + ')' : '')
      : option?.label ?? 'Saved choice unavailable on the loaded model';
    const modelChanged = record && record.loaded_model_id !== (model?.id ?? null);
    const fields = record ? fieldsForDraft(record, draft) : [];
    const renderField = field => h('label', {key: field.path[0], style: {display: 'grid', gap: '6px'}}, field.label,
      field.type === 'enum' ? h('select', {'aria-label': field.label,
        value: valueAt(draft, field.path) ?? field.default, disabled: busy, style: controlStyle,
        onChange: event => edit(field, event.target.value)},
        field.choices.map(value => h('option', {key: value, value, disabled: field.disabled_choices?.includes(value)},
          field.choice_labels?.[value] ?? value))) :
        h(NumberField, {key: sessionId + ':' + record.revision + ':' + field.path[0], field,
          value: valueAt(draft, field.path), busy, style: controlStyle, edit}),
      field.description && h('small', null, field.description));
    return h('div', {style: {position: 'relative'}},
      h('button', {ref: button, type: 'button', className: 'qode-composer-control', disabled: !sessionId,
        'aria-expanded': open, 'aria-haspopup': 'dialog', 'data-session-id': sessionId,
        'aria-label': 'Chat settings', title: 'Chat settings',
        onClick: () => {
          if (!open) { setRecord(null); setMessage(''); setDirty(false); setBusy(true); }
          setOpen(value => !value);
        }}, icon('settings'), h('span', {className: 'qode-control-text'}, 'Chat settings')),
      open && placement && createPortal(h('form', {ref: dialog, tabIndex: -1, onSubmit: save, role: 'dialog', 'aria-label': 'Chat settings',
        onKeyDown: event => { if (event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); close(); } },
        className: 'qode-settings-dialog', style: placement},
        h('h3', {style: {marginTop: 0}}, 'Chat settings'),
        h('p', null, 'These values stay with this chat when the shared model changes.'),
        record && h('p', null, 'Saved tool policy: ' + ({auto: 'Auto', general: 'General (legacy)',
          coding: 'Coding (legacy)'}[record.settings.tool_catalog ?? 'general'])
          + '. Advanced tools contains explicit overrides.'),
        record && h('div', {style: {display: 'grid', gap: '14px'}}, fields.filter(field => !field.advanced).map(renderField)),
        record && h('details', {className: 'qode-settings-advanced'},
          h('summary', null, 'Advanced tools'),
          h('div', {style: {display: 'grid', gap: '14px', marginTop: '10px'}},
            fields.filter(field => field.advanced).map(renderField), h(ToolPolicy, {sessionId}))),
        record && h('p', null, effective === null ? 'Load a model to see this chat’s effective context limit.' :
          'Configured loaded context: ' + capacity.toLocaleString() + ' tokens. Effective chat budget: ' + effective.toLocaleString() + ' tokens.'),
        record && model && h('p', null, 'Configured prediction limit: '
          + (model.capacity?.configured_parallel_predictions?.toLocaleString() ?? 'unknown')
          + '. Active and queued requests are not measured here. Full context per simultaneous chat is unverified.'),
        record && model && h('p', null, 'Thinking on the next turn: ' + thinking +
          (budget === undefined ? '.' : !reasoning?.budget
            ? '. Clear the saved budget to use this model.'
            : budget >= output ? '. Lower the reasoning budget or increase the maximum output.'
              : ' with a ' + budget.toLocaleString() + '-token budget.')),
        modelChanged && h('p', null, 'The loaded model changed. Reload saved values to refresh the available thinking controls.'),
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
        if (value === null && (field.optional || field.path.length > 1)) delete target[field.path.at(-1)];
        else target[field.path.at(-1)] = value;
        if (field.path[0] === 'reasoning_effort' && !budgetEfforts.includes(value)) delete next.reasoning_budget_tokens;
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
      h('p', null, 'Saved per model and shared by Qode terminal and web. Context, output, temperature and thinking seed new chats.'),
      h('p', null, 'Loading and hardware settings apply to the model shared by every chat. Saving does not load a model or interrupt a request.'),
      h('label', {style: {display: 'grid', gap: '8px', margin: '20px 0'}}, 'Model',
        h('select', {value: key, disabled: busy, style: controlStyle, onChange: event => {
          if (!dirty || confirm('Discard unsaved model settings?')) setKey(event.target.value);
        }}, models.map(model => h('option', {key: model.key, value: model.key}, model.name)))),
      record && h('form', {onSubmit: save},
        h('p', null, record.configured ? 'Using a saved model profile.' : 'No saved profile. These are global defaults; their memory fit is unverified.'),
        h('div', {style: {display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(230px, 1fr))', alignItems: 'start', gap: '16px'}},
          fieldsForDraft(record, draft).map(original => {
            const field = original.path.length === 1 ? {...original, label: {
              context_tokens: 'Loaded context tokens / new-chat default',
              max_output_tokens: 'New-chat maximum output tokens', temperature: 'New-chat temperature',
            }[original.path[0]] || original.label} : original;
            const value = valueAt(draft, field.path);
            return h('label', {key: field.path.join('.'), style: {display: 'grid', gap: '6px'}}, field.label,
              field.type === 'enum' ? h('select', {value: value ?? field.default ?? '', disabled: busy, style: controlStyle,
                onChange: event => edit(field, event.target.value)},
                value === undefined && field.default === undefined && h('option', {value: '', disabled: true}, 'LM Studio default'),
                field.choices.map(choice => h('option', {key: choice, value: choice,
                  disabled: field.disabled_choices?.includes(choice)}, field.choice_labels?.[choice] ?? choice))) :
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
    ctx.effect(() => {
      const style = document.createElement('style');
      style.dataset.pluginCss = '@qode/model-settings'; style.textContent = composerCss;
      document.head.appendChild(style); return () => style.remove();
    });
    ctx.slots.inject('conversation.input.dock', () => ctx.slots.register({
      name: 'conversation.input.dock', id: 'qode-task-progress', inject: sessionId => ({sessionId}),
    }, TaskProgress));
    ctx.slots.inject('conversation.input.model', () => ctx.slots.register({
      name: 'conversation.input.model', id: 'qode-shared-model',
      inject: sessionId => ({sessionId, select: model => ctx.remote.session.selectModel({sessionId, provider: 'qode-local', model})}),
    }, SharedModel));
    ctx.slots.inject('settings.section', () => ctx.slots.register({
      name: 'settings.section', id: 'qode-model-defaults', order: 11, label: () => 'Local model defaults',
    }, ModelSettings));
  }};
}});
