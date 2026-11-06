// Offline native estimates. Input: {runtimePackage, cases}; no server or user state.
import fs from 'node:fs';
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';

export async function estimateCases(runtimePackage, cases) {
  const require = createRequire(runtimePackage);
  const {TokenMeter} = await import(pathToFileURL(require.resolve('@deepseek-ai/dsh-token-meter')));
  return cases.map(item => {
    const messages = item.messages.map(message => ({role: message.role,
      content: typeof message.content === 'string' ? [{type: 'text', text: message.content}] : message.content}));
    const tools = item.tools.map(tool => ({name: tool.function.name, description: tool.function.description,
      parameters: tool.function.parameters}));
    // Use the native envelope estimator without constructing or saving history.
    const meter = Object.create(TokenMeter.prototype);
    meter.states = new WeakMap();
    meter.ctx = {get() { return undefined; }};
    const header = {config: {provider: 'calibration', model: 'synthetic'}, tools};
    const session = {seq: 1, eventAt() { return {type: 'request/header', seq: 0, data: {header}}; }};
    const tools_tokens = meter.measure(session).totalTokens;
    const messages_tokens = messages.reduce((sum, message) => sum + meter.estimateMessage(message), 0);
    return {id: item.id, category: item.category, native_estimated_tokens: messages_tokens + tools_tokens,
      native_messages_tokens: messages_tokens, native_tools_tokens: tools_tokens,
      sample_utf16_units: item.text?.length ?? null,
      sample_utf8_bytes: item.text === undefined ? null : Buffer.byteLength(item.text),
      estimate_basis: 'native initial heuristic; no provider usage anchor or visual-token pricing'};
  });
}

if (import.meta.url === pathToFileURL(process.argv[1]).href) {
  const input = JSON.parse(fs.readFileSync(0, 'utf8'));
  if (!Array.isArray(input.cases) || input.cases.length > 64) throw new Error('Supply at most 64 bounded cases.');
  process.stdout.write(JSON.stringify(await estimateCases(input.runtimePackage, input.cases)) + '\n');
}
