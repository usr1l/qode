window.__ModuleLoader__.load({id: '@qode/model-settings', factory: require => {
  const React = require('react');
  const h = React.createElement;
  const models = globalThis.__QODE_MODEL_SETTINGS__?.models || [];
  const valueAt = (settings, path) => path.reduce((value, key) => value?.[key], settings);
  async function request(input) {
    const response = await fetch('/api/qode/model-settings', {
      method: 'POST', credentials: 'same-origin', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(input),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Unable to save model settings');
    return data;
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
        setMessage('Saved for this model. Reload the model to apply load settings, then restart this web interface to refresh its settings.');
      } catch (error) { setMessage(error.message); }
      finally { setBusy(false); }
    }
    const controlStyle = {font: 'inherit', color: 'inherit', background: 'transparent', border: '1px solid currentColor',
      borderRadius: '5px', padding: '6px 8px', maxWidth: '100%'};
    return h('section', {style: {padding: '20px', maxWidth: '720px'}},
      h('h2', null, 'Local model defaults'),
      h('p', null, 'Saved per model and shared by Qode terminal and web. Saving does not load a model or interrupt a request.'),
      h('label', {style: {display: 'grid', gap: '8px', margin: '20px 0'}}, 'Model',
        h('select', {value: key, disabled: busy, style: controlStyle, onChange: event => {
          if (!dirty || confirm('Discard unsaved model settings?')) setKey(event.target.value);
        }}, models.map(model => h('option', {key: model.key, value: model.key}, model.name)))),
      record && h('form', {onSubmit: save},
        h('p', null, record.configured ? 'Using a saved model profile.' : 'No saved profile. These are global defaults; their memory fit is unverified.'),
        h('div', {style: {display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(230px, 1fr))', gap: '16px'}},
          record.fields.map(field => {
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
              h('input', {type: 'number', value: value ?? '', required: field.path.length === 1, disabled: busy,
                min: field.min, max: field.max, step: field.type === 'int' ? 1 : 'any', placeholder: 'LM Studio default', style: controlStyle,
                onChange: event => edit(field, event.target.value === '' ? null : Number(event.target.value))}));
          })),
        h('p', null, 'Context is shared across slots when unified cache is enabled. GPU ratio 0.08 means 8% offload.'),
        h('button', {type: 'submit', disabled: busy || !dirty, style: controlStyle}, busy ? 'Saving…' : 'Save model defaults')),
      h('p', {role: 'status', 'aria-live': 'polite'}, message));
  }
  return {inject: ['slots'], apply(ctx) {
    ctx.slots.inject('settings.section', () => ctx.slots.register({
      name: 'settings.section', id: 'qode-model-defaults', order: 11, label: () => 'Local model defaults',
    }, ModelSettings));
  }};
}});
