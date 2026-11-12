// Installed-runtime test only: invoke the native idle-session human command.
export const inject = ['qodeThreadSettings', 'agents', 'agentDefaultModel', 'commands', 'sessions'];

export function apply(ctx, config) {
  const exit = ctx.get('appExit');
  const signal = new AbortController().signal;
  (async () => {
    const selection = ctx.agentDefaultModel.currentSelection();
    const {agent} = await ctx.agents.resume({resumeSessionId: config.sessionId,
      agentOptions: {provider: selection.provider, model: selection.model}, signal});
    await agent.whenIdle();
    const execution = await ctx.commands.execute(agent, '/compact', [], signal);
    if (execution.result.kind !== 'success') throw new Error(execution.result.text);
    if (!await ctx.sessions.flush(agent.session)) throw new Error('Native compact command was not saved.');
    exit(0);
  })().catch(error => { process.stderr.write(String(error.stack || error)); exit(1); });
}
