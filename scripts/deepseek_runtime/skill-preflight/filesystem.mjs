// Offline discovery uses native services only, without agent or user-plugin mounts.
import {createRequire} from 'node:module';
import {readFile} from 'node:fs/promises';
import {pathToFileURL} from 'node:url';
import {listObservation} from './catalog.mjs';

export async function inspectFilesystem(runtimePackage, input) {
  const require = createRequire(runtimePackage);
  const metadata = JSON.parse(await readFile(runtimePackage, 'utf8'));
  if (metadata.name !== '@deepseek-ai/dsh' || metadata.version !== '0.2.1-rc.5')
    throw new Error('Skill inspection requires DeepSeek 0.2.1-rc.5.');
  const load = name => import(pathToFileURL(require.resolve(name)));
  const {Context} = await load('@deepseek-ai/cordis');
  const {SkillRegistry, isSkillName} = await load('@deepseek-ai/dsh-skill');
  const {FileSystemSkillProvider} = await load('@deepseek-ai/dsh-skill-filesystem');
  const action = input.action ?? 'check';
  if (!['check', 'list'].includes(action) || typeof input.cwd !== 'string'
      || action === 'check' && (!isSkillName(input.name) || input.name.length > 256))
    throw new Error('Choose a native skill name and workspace.');
  const warnings = [];
  const ctx = new Context();
  // The watcher-free provider borrows only fs lookup and logging. A local
  // logger keeps invalid-file warnings structured instead of mixing stdout.
  const providerContext = {get: ctx.get.bind(ctx),
    logger: {warn: value => { if (warnings.length < 20) warnings.push(String(value).slice(0, 1000)); }}};
  const fiber = ctx.plugin(SkillRegistry);
  let provider, unregister;
  try {
    await fiber.await();
    unregister = ctx.skills.registerProvider(control => {
      provider = new FileSystemSkillProvider(providerContext, control, {
        watch: false, dshHome: input.dshHome, agentsHome: input.agentsHome,
        customSkillDirs: input.customSkillDirs ?? [],
      });
      return provider;
    });
    const options = {cwd: input.cwd, signal: AbortSignal.timeout(10000)};
    const catalog = await ctx.skills.snapshot(options);
    if (action === 'list') return listObservation(catalog, {limit: input.limit, warnings});
    const definition = await ctx.skills.get(input.name, options);
    // Keep native identity, metadata and invocation policy, never instruction text.
    const selected = definition && Object.fromEntries(Object.entries(definition).filter(([key]) => key !== 'content'));
    return {name: input.name, definition: selected ?? null, complete: catalog.complete, warnings};
  } finally {
    unregister?.();
    await provider?.dispose();
    await fiber.dispose();
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try {
    const chunks = [];
    let size = 0;
    for await (const chunk of process.stdin) {
      size += chunk.length;
      if (size > 16384) throw new Error('Skill inspection request is too large.');
      chunks.push(chunk);
    }
    const result = await inspectFilesystem(process.argv[2], JSON.parse(Buffer.concat(chunks).toString('utf8')));
    const output = JSON.stringify(result);
    if (Buffer.byteLength(output) > 512 * 1024) throw new Error('Skill metadata exceeds the inspection limit.');
    process.stdout.write(output + '\n');
  } catch (error) {
    process.stderr.write(String(error?.message || error).slice(0, 1200) + '\n');
    process.exitCode = 1;
  }
}
