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
