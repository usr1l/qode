// Opt-in experiment. Project final OpenAI wire text for a verified template.
// This never changes requests, native history, or the installed model template.
export const QWEN_TEMPLATE_SHA256 = '7f0e529032c25183bcd66c7f238da2d377f43be754a94e2725a58c4e16d2ed67';
const wireFields = new Set(['model', 'messages', 'tools', 'max_tokens', 'temperature',
  'stream', 'stream_options', 'store', 'reasoning_effort']);
const messageFields = new Set(['role', 'content', 'reasoning_content', 'tool_calls', 'tool_call_id', 'name']);
const text = content => {
  if (content == null) return '';
  if (typeof content === 'string') return content;
  if (Array.isArray(content) && content.every(part => part && Object.keys(part).every(key => ['type', 'text'].includes(key))
      && part.type === 'text' && typeof part.text === 'string'))
    return content.map(part => part.text).join('');
  throw Error('Unsupported non-text content; visual token expansion is unverified.');
};

export function projectCapturedWire(wire, templateSha256) {
  if (templateSha256 !== QWEN_TEMPLATE_SHA256) throw Error('Unverified prompt template.');
  for (const key of Object.keys(wire)) if (!wireFields.has(key)) throw Error('Unverified wire field: ' + key);
  if (!wire || typeof wire !== 'object' || typeof wire.model !== 'string') throw Error('Invalid wire request.');
  if (!Array.isArray(wire.messages) || wire.messages.length > 8192) throw Error('Expected captured messages.');
  if (wire.reasoning_effort !== undefined && wire.reasoning_effort !== 'none')
    throw Error('Unverified explicit reasoning effort.');
  const names = new Map();
  const messages = wire.messages.map(message => {
    for (const key of Object.keys(message)) if (!messageFields.has(key)) throw Error('Unverified message field: ' + key);
    if (!message || typeof message !== 'object' || Array.isArray(message)) throw Error('Invalid message.');
    const role = message.role;
    if (!['system', 'user', 'assistant', 'tool'].includes(role)) throw Error('Unverified message role: ' + role);
    let value = text(message.content);
    if (Object.hasOwn(message, 'reasoning_content')) {
      if (role !== 'assistant' || typeof message.reasoning_content !== 'string') throw Error('Unsupported reasoning field.');
      // The actual template gives a separate reasoning field precedence over
      // content tags. SDK data has no such field, so tag collisions are unsafe.
      if (/<\/?think>/.test(message.reasoning_content) || /<\/?think>/.test(value))
        throw Error('Reasoning tag collision cannot be projected losslessly.');
      value = '<think>\n' + message.reasoning_content + '\n</think>\n\n' + value;
    }
    if (role === 'tool') {
      if (message.tool_calls) throw Error('Tool result cannot carry calls.');
      if (!names.has(message.tool_call_id) || message.name !== undefined && message.name !== names.get(message.tool_call_id))
        throw Error('Unmatched tool identity.');
      return {role, content: [{type: 'toolCallResult', content: value,
        toolCallId: message.tool_call_id, name: message.name ?? names.get(message.tool_call_id)}]};
    }
    const content = value ? [{type: 'text', text: value}] : [];
    for (const call of message.tool_calls ?? []) {
      if (role !== 'assistant' || call.type !== 'function' || typeof call.id !== 'string' || !call.id
          || names.has(call.id) || Object.keys(call).some(key => !['id', 'type', 'function'].includes(key))
          || typeof call.function?.name !== 'string' || Object.keys(call.function).some(key => !['name', 'arguments'].includes(key)))
        throw Error('Unverified tool call.');
      const argumentsValue = JSON.parse(call.function.arguments);
      if (!argumentsValue || typeof argumentsValue !== 'object' || Array.isArray(argumentsValue))
        throw Error('Tool arguments must be a JSON object.');
      names.set(call.id, call.function.name);
      content.push({type: 'toolCallRequest', toolCallRequest: {
        id: call.id, type: 'function', name: call.function.name, arguments: argumentsValue,
      }});
    }
    return {role, content};
  });
  const tools = wire.tools ?? [];
  if (!Array.isArray(tools)) throw Error('Expected captured tools.');
  for (const tool of tools) {
    if (tool.type !== 'function' || Object.keys(tool).some(key => !['type', 'function'].includes(key)))
      throw Error('Unverified tool definition.');
    if (Object.keys(tool.function).some(key => !['name', 'description', 'parameters'].includes(key)))
      throw Error('Unverified function definition field.');
  }
  return {history: {messages}, options: {toolDefinitions: structuredClone(tools)},
    closeThinking: wire.reasoning_effort === 'none'};
}

export function projectedGenerationSuffix(rendered, projection) {
  if (!projection.closeThinking) return rendered;
  const closed = '<think>\n\n</think>\n\n';
  if (rendered.endsWith(closed)) return rendered;
  const open = '<think>\n';
  if (!rendered.endsWith(open)) throw Error('Unexpected generation suffix for verified template.');
  return rendered.slice(0, -open.length) + closed;
}
