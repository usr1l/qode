import assert from 'node:assert/strict';
import {apply} from '../scripts/deepseek_runtime/research-plan/index.mjs';

const quote = 'The witness record established the date as September 14, 1998.';
const item = {id: 'date', question: 'What date does the record establish?', status: 'supported',
  evidence: {kind: 'web', eventSeq: 2, url: 'https://example.test/archive', quote}};
const journal = [
  {type: 'turn/start', data: {turn: 1}},
  {type: 'user/message', surfaceOp: 'append', data: {source: {kind: 'user'},
    content: [{type: 'text', text: 'Research and verify each date against its source.'}]}},
  {type: 'tool/result', data: {message: {isError: false}}},
  {type: 'tool/call', data: {name: 'update_research_plan', callId: 'plan-1', turn: 1, step: 2}},
  {type: 'tool/result', sourceEventSeqs: [3], data: {turn: 1, step: 2, message: {toolCallId: 'plan-1', isError: false},
    meta: {qodeResearchPlan: {version: 1, scope: 1, items: [item]}}}},
].map((event, seq) => ({...event, seq}));

let service;
await apply({tools: {register() {}}, on() {}, provide: (_name, value) => { service = value; }},
  {runtimePackage: process.argv[2]});
const session = {header: {}, requestHeader: () => ({config: {provider: 'qode-local'}}),
  surface: {nodes: []}, get seq() { return journal.length; }, eventAt: seq => journal[seq],
  append(type, data, intent) {
    const event = {type, data, ...intent, seq: journal.length};
    journal.push(event);
    this.surface.nodes.push(event.seq);
    return event;
  }};
const meter = {measure: () => ({totalTokens: 1000}), estimateMessage: message =>
  message.content[0].text.includes(quote) ? 400 : 100};
const retain = threshold => service.retain({agent: {session}, turn: 1, tokenMeter: meter, threshold});

retain(1300);
assert.equal(journal.length, 6);
assert.equal(journal.at(-1).data.source.summary, 'Restored research plan');
assert.deepEqual(journal.at(-1).sourceEventSeqs, [4]);

retain(1700);
assert.equal(journal.length, 7);
assert.equal(journal.at(-1).data.source.summary, 'Restored plan evidence');
assert.match(journal.at(-1).data.content[0].text, /September 14, 1998/);
assert.deepEqual(journal.at(-1).sourceEventSeqs, [2, 4]);

retain(1700);
assert.equal(journal.length, 7);
session.surface.nodes = [4];
retain(1700);
assert.equal(journal.length, 8);
assert.equal(journal.at(-1).data.source.summary, 'Restored plan evidence');

// A native journal from a previous version can have scoped its next revision to
// the explicit synthesis message. An unrelated event cannot claim that scope.
session.append('turn/start', {turn: 2}, {});
const priorMessage = session.append('user/message', {source: {kind: 'user'},
  content: [{type: 'text', text: 'Compare the earlier sources from this chat.'}]}, {surfaceOp: 'append'});
const call = session.append('tool/call', {name: 'update_research_plan', callId: 'older-scope', turn: 2, step: 2}, {});
const secondItem = {id: 'comparison', question: 'What changed across reports?', status: 'pending'};
const saved = {version: 1, scope: priorMessage.seq, items: [secondItem]};
const data = {turn: 2, step: 2, message: {toolCallId: 'older-scope', isError: false}, meta: {qodeResearchPlan: saved}};
session.append('tool/result', data, {sourceEventSeqs: [priorMessage.seq]});
assert.equal(service.snapshot({session}).items[0].id, item.id);
session.append('tool/result', data, {sourceEventSeqs: [call.seq]});
assert.deepEqual(service.snapshot({session}).items, [secondItem]);
session.append('turn/start', {turn: 3}, {});
session.append('user/message', {source: {kind: 'user'}, content: [{type: 'text', text: 'Continue.'}]}, {surfaceOp: 'append'});
assert.deepEqual(service.snapshot({session}).items, [secondItem]);
