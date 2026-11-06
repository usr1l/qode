"""Copy the pinned adapter for opt-in experiments; never patch installed files."""
import json
from pathlib import Path
from local_harness.deepseek_runtime import runtime_root
from local_harness.executables import DEEPSEEK_VERSION


def copy_payload_adapter(executable, destination):
    root = runtime_root(executable)
    source = root / '@deepseek-ai/dsh-llm-pi-ai'
    if json.loads((source / 'package.json').read_text())['version'] != DEEPSEEK_VERSION:
        raise ValueError('Unverified adapter version')
    text = (source / 'lib/index.js').read_text()
    replacements = [
        ('function apply(ctx, config) {', 'function apply(ctx, config) {\n\tctx.provide("qodePayloadAdmission", {version: 1});'),
        ('\t\tresolveAttachments: () => ctx.get("attachments"),',
         '\t\tonPayload: async (options, payload) => {\n'
         '\t\t\tconst denied = await ctx.get("qodeThreadSettings")?.admitPayload?.(options, payload);\n'
         '\t\t\tif (denied) throw new LlmError(denied.message, denied.code);\n'
         '\t\t},\n\t\tresolveAttachments: () => ctx.get("attachments"),'),
        ('\t\t\t\tconst iterator = toStreamChunks(snapshot.models.streamSimple(model, context, {',
         '\t\t\t\tlet payloadError;\n\t\t\t\tconst iterator = toStreamChunks(snapshot.models.streamSimple(model, context, {'),
        ('\t\t\t\t\theaders: requestHeaders(profile.headers)',
         '\t\t\t\t\theaders: requestHeaders(profile.headers),\n'
         '\t\t\t\t\tonPayload: async payload => {\n'
         '\t\t\t\t\t\ttry { await this.config.onPayload?.(options, payload); }\n'
         '\t\t\t\t\t\tcatch (error) { payloadError = error; throw error; }\n'
         '\t\t\t\t\t}'),
        ('\t\t\t\t\t\tconst result = await watchdog.next(iterator);',
         '\t\t\t\t\t\tlet result;\n'
         '\t\t\t\t\t\ttry { result = await watchdog.next(iterator); }\n'
         '\t\t\t\t\t\tcatch (error) { throw payloadError ?? error; }\n'
         '\t\t\t\t\t\tif (payloadError) throw payloadError;'),
    ]
    for before, after in replacements:
        if text.count(before) != 1:
            raise ValueError('Unverified adapter payload boundary')
        text = text.replace(before, after)
    destination = Path(destination)
    destination.mkdir(mode=0o700, parents=True, exist_ok=False)
    (destination / 'package.json').write_text('{"type":"module"}')
    (destination / 'node_modules').symlink_to(root, target_is_directory=True)
    (destination / 'index.mjs').write_text(text)
    copied = destination / 'index.mjs'
    loader = destination / 'payload-loader.mjs'
    loader.write_text("import {registerHooks} from 'node:module';\nimport {fileURLToPath} from 'node:url';\n"
        + 'const source = ' + json.dumps(str(source / 'lib/index.js')) + ';\n'
        + 'const copied = ' + json.dumps(copied.as_uri()) + ';\n'
        + 'registerHooks({resolve(specifier, context, next) {\n'
        + '  const resolved = next(specifier, context);\n'
        + '  return resolved.url.startsWith("file:") && fileURLToPath(resolved.url) === source ? {...resolved, url: copied} : resolved;\n'
        + '}});\n')
    return str(loader)
