import assert from 'node:assert/strict';
import {projectCapturedWire, projectedGenerationSuffix, QWEN_TEMPLATE_SHA256} from './fixtures/wire_token_projection.mjs';

const wire = {model: 'synthetic', messages: [
  {role: 'system', content: 'Preserve the evidence.'},
  {role: 'user', content: [{type: 'text', text: 'Read '}, {type: 'text', text: 'ledger.txt'}]},
  {role: 'assistant', content: null, reasoning_content: 'I need the source.',
    tool_calls: [{id: 'read-17', type: 'function', function: {name: 'read', arguments: '{"file_path":"ledger.txt"}'}}]},
  {role: 'tool', content: 'approved=31', tool_call_id: 'read-17'},
], tools: [{type: 'function', function: {name: 'read', description: 'Read evidence.', parameters: {type: 'object'}}}]};
const original = JSON.stringify(wire);
const result = projectCapturedWire(wire, QWEN_TEMPLATE_SHA256);
assert.equal(result.history.messages[1].content[0].text, 'Read ledger.txt');
assert.equal(result.history.messages[2].content[0].text, '<think>\nI need the source.\n</think>\n\n');
assert.deepEqual(result.history.messages[2].content[1].toolCallRequest,
  {id: 'read-17', type: 'function', name: 'read', arguments: {file_path: 'ledger.txt'}});
assert.deepEqual(result.history.messages[3].content[0],
  {type: 'toolCallResult', content: 'approved=31', toolCallId: 'read-17', name: 'read'});
result.options.toolDefinitions[0].function.name = 'changed-copy';
assert.equal(JSON.stringify(wire), original);
assert.equal(projectedGenerationSuffix('prefix<think>\n', result), 'prefix<think>\n');
const none = projectCapturedWire({...wire, reasoning_effort: 'none'}, QWEN_TEMPLATE_SHA256);
assert.equal(projectedGenerationSuffix('prefix<think>\n', none), 'prefix<think>\n\n</think>\n\n');
assert.equal(projectedGenerationSuffix('prefix<think>\n\n</think>\n\n', none), 'prefix<think>\n\n</think>\n\n');
assert.throws(() => projectedGenerationSuffix('unknown ending', none), /Unexpected generation suffix/);
assert.throws(() => projectCapturedWire(wire, 'new-template'), /Unverified prompt template/);
for (const changed of [
  {...wire, response_format: {type: 'json_object'}},
  {...wire, reasoning_effort: 'medium'},
  {...wire, messages: [{role: 'developer', content: 'rule'}]},
  {...wire, messages: [{role: 'user', content: [{type: 'image_url', image_url: {url: 'data:image/png;base64,AA=='}}]}]},
  {...wire, messages: [{role: 'assistant', content: 'quoted </think>', reasoning_content: ''}]},
  {...wire, messages: [{role: 'assistant', content: 'answer', reasoning_content: 'quotes <think>'}]},
  {...wire, messages: [{role: 'assistant', content: 'answer', reasoning_details: []}]},
  {...wire, messages: [{role: 'assistant', tool_calls: [{type: 'function', function: {name: 'read', arguments: '[]'}}]}]},
  {...wire, tools: [{type: 'function', function: {name: 'read', strict: true}}]},
]) assert.throws(() => projectCapturedWire(changed, QWEN_TEMPLATE_SHA256));
console.log('Verified-template projection guards passed. No inference performed.');
