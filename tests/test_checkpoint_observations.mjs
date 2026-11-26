import assert from 'node:assert/strict';
import {compactRepeatedObservations} from '../scripts/deepseek_runtime/thread-settings/checkpoint-observations.mjs';
import {directChat} from '../scripts/deepseek_runtime/thread-settings/lifecycle.mjs';
import {effectiveSettings} from '../scripts/deepseek_runtime/thread-settings/context.mjs';
import {researchFeedback} from '../scripts/deepseek_runtime/retrieval-policy/policy.mjs';

const observation = {type: 'text', text: 'row 1: checksum agreed.\n'.repeat(100)};
const repeated = {type: 'text', text: researchFeedback('This local retrieval returned the same evidence as before.')};
function pair(id, {name = 'read', path = 'record.txt', content = [observation], isError = false} = {}) {
  return [{role: 'assistant', content: [{type: 'tool-call', id, name, arguments: JSON.stringify({file_path: path})}]},
    {role: 'tool', toolCallId: id, isError, content}];
}
const first = pair('first');
const last = pair('last', {content: [observation, repeated]});
const messages = [...first, ...last];
const projected = compactRepeatedObservations(messages);
assert.match(projected[1].content[0].text, /later tool result "last"/);
assert.equal(projected[3], last[1]);
assert.equal(messages[1].content[0], observation);
assert.equal(projected[0], first[0]);

for (const options of [{path: 'different.txt'}, {content: [{type: 'text', text: observation.text + ' changed'}]},
    {isError: true}, {name: 'write'}, {name: 'bash'}, {content: [observation, {type: 'image'}]}]) {
  const different = [...first, ...pair('later', options)];
  assert.equal(compactRepeatedObservations(different), different);
}
const repeatedFailures = [...pair('1', {isError: true}), ...pair('2', {isError: true})];
assert.equal(compactRepeatedObservations(repeatedFailures), repeatedFailures);
const settings = {context_tokens: 8192, max_output_tokens: 512, temperature: .1};
const selected = model => effectiveSettings(settings, {}, {contextWindow: 8192, ...model}).distill_checkpoints;
assert.equal(selected({key: 'qwen3.8-9b-distill', id: 'runtime-123'}), true);
assert.equal(selected({key: 'other', id: 'qwen3.8-9b-distill'}), false);

const supported = (header, preset, tools = []) => directChat(
  {get: () => ({composedPreset: () => preset})}, {session: {header}}, tools);
assert.equal(supported({}, undefined), true);
assert.equal(supported({}, 'standard'), true);
assert.equal(supported({parentSession: 'parent'}, 'standard'), false);
assert.equal(supported({origin: 'subagent'}, undefined), false);
assert.equal(supported({}, 'custom'), false);
assert.equal(supported({}, undefined, [{name: 'run_code'}]), false);
