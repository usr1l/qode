// Reuse native SDK rendering. Execution remains behind the native tool guard.
export function ptcAdmission(catalog, exec) {
  if (catalog?.mode !== 'ptc') return undefined;
  if (exec.name === 'run_code' && exec.parent === undefined || catalog.admitted.has(exec.name)) return undefined;
  return 'TOOL_NOT_LOADED: use tools.search_tools or tools.load_tools inside run_code, then wait for the next request.';
}

export function ptcCatalog(ctx) {
  const render = (assembly, context, schemas) => {
    const tools = Object.create(ctx.tools);
    if (schemas) Object.defineProperty(tools, 'sdkSchemas', {value: () => schemas});
    return {...assembly, sections: assembly.sections.map(section => section.name === 'tools:sdk'
      ? {...section, text: tools.sdkSection().text({...context, scope: context.agent})} : section)};
  };
  return {
    collect(agent) { return ctx.tools.sdkSchemas(agent); },
    render,
    select(assembly, context, tools) {
      const allowed = new Set(tools.map(tool => tool.name));
      return render(assembly, context, ctx.tools.sdkSchemas(context.agent).filter(tool => allowed.has(tool.name)));
    },
  };
}
