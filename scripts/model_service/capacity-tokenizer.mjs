// Read-only tokenizer/template inspection of an already loaded local instance.
// No model(), load(), prediction, mutation, plugin or user script entry point.
import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {createRequire} from 'node:module';
import {dirname, join} from 'node:path';

const [packagePath, address] = process.argv.slice(2);
const require = createRequire(packagePath);
const sdkPath = require.resolve('@lmstudio/sdk');
if (JSON.parse(fs.readFileSync(join(dirname(dirname(sdkPath)), 'package.json'), 'utf8')).version !== '2.0.0')
  throw Error('Capacity tokenizer requires the reviewed SDK 2.0.0');
const raw = fs.readFileSync(0, 'utf8');
if (Buffer.byteLength(raw) > 8 * 1024 * 1024) throw Error('Capacity tokenizer input exceeds its bound');
const input = JSON.parse(raw), endpoint = new URL(address);
if (!['http:', 'https:'].includes(endpoint.protocol) || endpoint.pathname.replace(/\/$/, '') !== '/v1'
    || endpoint.username || endpoint.password) throw Error('Expected a fixed local /v1 endpoint');
endpoint.protocol = endpoint.protocol === 'https:' ? 'wss:' : 'ws:';
endpoint.pathname = '/';
const {LMStudioClient} = require('@lmstudio/sdk');
const logger = {debug() {}, info() {}, warn() {}, error() {}};
const client = new LMStudioClient({baseUrl: endpoint.toString().replace(/\/$/, ''), logger});
try {
  const loaded = await client.llm.listLoaded();
  const rows = await Promise.all(loaded.map(async model => ({model, info: await model.getModelInfo()})));
  const row = rows.find(row => row.info.identifier === input.model_instance_id
    && row.info.instanceReference === input.instance_reference && row.info.deviceIdentifier === null);
  if (!row || rows.filter(row => row.info.deviceIdentifier === null).length !== 1)
    throw Error('The expected sole local loaded instance is unavailable');
  const text = await row.model.applyPromptTemplate(input.messages);
  const tokens = await row.model.countTokens(text);
  const after = await row.model.getModelInfo();
  if (after.identifier !== row.info.identifier || after.instanceReference !== row.info.instanceReference)
    throw Error('The loaded instance changed during token inspection');
  if (!Number.isSafeInteger(tokens) || tokens < 1) throw Error('Invalid tokenizer count');
  process.stdout.write(JSON.stringify({tokens, basis: 'sdk-template-tokenizer',
    model_instance_id: after.identifier, instance_reference: after.instanceReference,
    rendered_prompt_sha256: createHash('sha256').update(text).digest('hex'),
    validated_for_prediction: false}) + '\n');
} finally { await client[Symbol.asyncDispose](); }
