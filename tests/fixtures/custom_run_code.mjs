// A custom composition can supply wire tools without the native tool registry.
export const inject = ['systemPrompt'];
export function apply(ctx) {
  ctx.on('system-prompt/assemble', async (_assembly, _context, next) => {
    const assembly = await next();
    return {...assembly,
      tools: [...assembly.tools, {name: 'run_code', description: 'Custom transport fixture',
        parameters: {type: 'object', properties: {custom: {type: 'string'}}}}],
      sections: [...assembly.sections, {name: 'tools:sdk', text: 'CUSTOM_SDK_UNCHANGED'}]};
  });
}
