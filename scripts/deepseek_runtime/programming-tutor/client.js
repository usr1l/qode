window.__ModuleLoader__.load({id: '@qode/programming-tutor', factory: () => ({
  inject: ['inputTriggers', 'sessions', 'remote', 'remote.skills'],
  apply(ctx) {
    const choices = [
      ['Full explanation', 'Teach the solution line by line.', 'Give me a full worked explanation.'],
      ['One hint', 'Give one clue about the approach.', 'Give me one hint.'],
      ['Next line hint', 'Describe what the next line needs to do.', 'Next line hint.'],
      ['Next line', 'Reveal one line at the cursor.', 'Next line.'],
      ['Just the answer', 'Give only the requested result.', 'Give me just the answer.'],
    ];
    const source = {
      trigger: '/', name: 'programming-tutor-actions', order: 3,
      async candidates({sessionId}, {query, signal}) {
        const search = query.toLowerCase().replaceAll('-', ' ').trim();
        const rows = choices.filter(([name]) => name.toLowerCase().includes(search) || 'programming tutor'.includes(search));
        if (!rows.length || ctx.sessions.subagentAddress(sessionId) !== undefined || !ctx.sessions.binding(sessionId)) return [];
        const result = await ctx.sessions.using(sessionId, {source:'tutorActions', signal},
          () => ctx.remote.skills.list({sessionId}, signal));
        if (signal.aborted || !result.ok || !result.value.skills.some(s => s.name === 'programming-tutor' && s.userInvocable !== false)) return [];
        return rows.map(([name, description, value]) => ({name, description, value, section:'Programming Tutor'}));
      },
      onPick({candidate}) { return {text:'/programming-tutor ' + candidate.value + '\n'}; },
    };
    ctx.effect(() => ctx.get('inputTriggers').registerSource(source));
  },
})});
