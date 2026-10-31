// Exercise the pinned SDK-facing adapter with a controlled model implementation.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const {pathToFileURL} = require('node:url');

async function main() {
  const service = path.resolve(__dirname, '../scripts/model_service');
  const {runPrediction} = await import(pathToFileURL(path.join(service, 'chat.mjs')));
  const {FileHandle} = await import(pathToFileURL(path.join(service, 'node_modules/@lmstudio/sdk/dist/index.mjs')));
  const request = {action: 'chat', model: 'instance', endpoint: 'http://127.0.0.1:1234/v1',
    context_tokens: 32768, max_output_tokens: 4096, temperature: .1,
    messages: [{role: 'user', content: 'hi', images: []}]};
  let disposed = false, called = false, cancel = false, vision = false, tokens = 10, suppliedImages = [];
  let optionsSeen, historySeen;
  const model = {
    getModelInfo: async () => ({identifier: 'instance', deviceIdentifier: null, vision}),
    getLoadConfig: async () => ({contextLength: 32768}),
    applyPromptTemplate: async chat => { historySeen = chat; return 'prompt'; },
    countTokens: async () => tokens,
    respond: (history, options) => {
      called = true; optionsSeen = options; historySeen = history;
      return {
        async *[Symbol.asyncIterator]() {
          yield {content: 'thinking', reasoningType: 'reasoning'};
          yield {content: 'answer', reasoningType: 'none'};
        },
        cancel: async () => { cancel = true; },
        then: resolve => resolve({nonReasoningContent: 'answer', reasoningContent: 'thinking',
          stats: {stopReason: cancel ? 'userStopped' : 'eosFound'}}),
      };
    },
  };
  const clientFactory = () => ({
    llm: {listLoaded: async () => [model]},
    files: {prepareImageBase64: async (name, base64) => {
      suppliedImages.push([name, base64]);
      return new FileHandle({}, 'local:test.png', 'image', 3, name);
    }},
    async [Symbol.asyncDispose]() { disposed = true; },
  });
  const events = [];
  let result = await runPrediction(request, e => events.push(e), {clientFactory});
  assert.equal(result.outcome, 'succeeded');
  assert.equal(result.content, 'answer');
  assert.ok(disposed && called);
  assert.equal(optionsSeen.contextOverflowPolicy, 'stopAtLimit');
  assert.equal(optionsSeen.maxTokens, 4096);
  assert.ok(events.some(e => e.kind === 'text'));
  called = false; tokens = 31000;
  result = await runPrediction(request, () => {}, {clientFactory});
  assert.equal(result.outcome, 'failed');
  assert.equal(result.submitted, false);
  assert.equal(called, false);
  tokens = 10;
  const controller = new AbortController();
  result = await runPrediction(request, e => { if (e.event === 'delta') controller.abort(); },
    {clientFactory, signal: controller.signal});
  assert.equal(result.outcome, 'interrupted');
  assert.ok(result.settled && cancel);
  const imageRequest = {...request, messages: [{role: 'user', content: 'image', images: [{name: 'red.png', base64: 'YWJj'}]}]};
  result = await runPrediction(imageRequest, () => {}, {clientFactory});
  assert.equal(result.outcome, 'failed');
  assert.match(result.error, /does not support images/);
  vision = true; cancel = false;
  result = await runPrediction(imageRequest, () => {}, {clientFactory});
  assert.equal(result.outcome, 'succeeded', result.error);
  assert.deepEqual(suppliedImages, [['red.png', 'YWJj']]);
  console.log('Built-in SDK checks passed: streaming, images, context exhaustion, cancellation, and disposal');
}
main().catch(error => { console.error(error); process.exitCode = 1; });
