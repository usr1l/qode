import assert from 'node:assert/strict';
import {ptcAdmission, ptcCatalog} from '../scripts/deepseek_runtime/tool-discovery/ptc.mjs';
const snapshot = {mode: 'ptc', admitted: new Set(['read', 'search_tools', 'load_tools'])};
assert.equal(ptcAdmission(snapshot, {name: 'run_code'}), undefined);
assert.equal(ptcAdmission(snapshot, {name: 'read', parent: {}}), undefined);
assert.match(ptcAdmission(snapshot, {name: 'write', parent: {}}), /TOOL_NOT_LOADED/);
assert.match(ptcAdmission(snapshot, {name: 'run_code', parent: {}}), /TOOL_NOT_LOADED/);
// A different agent without this catalog keeps its native composition/permissions.
assert.equal(ptcAdmission(undefined, {name: 'write', parent: {}}), undefined);
const inherited = [{name: 'read', output: {type: 'string'}}, {name: 'write', output: {type: 'string'}}];
const native = {sdkSchemas: () => inherited,
  sdkSection() { return {text: () => JSON.stringify(this.sdkSchemas())}; }};
const projected = ptcCatalog({tools: native}).select({sections: [{name: 'tools:sdk', text: 'original'}]},
  {agent: {}}, [{name: 'read'}]);
assert.deepEqual(JSON.parse(projected.sections[0].text), [inherited[0]]);
assert.equal(native.sdkSchemas(), inherited);
console.log('PTC selection leaves native registries and other agents unchanged.');
