import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';
import {spillCases} from './spill_cases.mjs';
export const inject = ['tools'];
export async function apply(ctx) {
  const require = createRequire(process.env.QODE_DSH_PACKAGE);
  const {defineTool} = await import(pathToFileURL(require.resolve('@deepseek-ai/dsh-tools')));
  const report = spillCases().find(item => item.id === 'combined').text;
  ctx.tools.register(defineTool({name: 'fixture_report', description: 'Return the complete synthetic diagnostic report.',
    parameters: {}, execute: async () => report,
    output: {schema: {type: 'string'},
      render: (_args, value) => [{type: 'text', text: value}]}}));
}
