window.__ModuleLoader__.load({id: '@qode/interface-presentation', factory: () => ({apply(ctx) {
  const style = document.createElement('style');
  style.dataset.pluginCss = '@qode/interface-presentation';
  style.textContent = `
    [data-chat-flow-kind="user"], [data-chat-flow-kind="assistant-step"] {
      --dsh-content-font-size: 15px; font-size: 15px; line-height: 1.65;
    }
    [data-chat-flow-kind="user"]::before,
    [data-chat-flow-kind="assistant-step"]:not([data-turn-process-member])::before,
    [data-chat-flow-kind="turn-process"] button[data-turn-process]::before,
    [data-chat-flow-kind="turn-error"]::before {
      display: block; font-size: 11px; font-weight: 650; letter-spacing: .06em;
      line-height: 1.5; margin-bottom: 8px; color: var(--dsw-alias-label-secondary);
    }
    [data-chat-flow-kind="user"]::before { content: "You"; text-align: right; }
    [data-chat-flow-kind="assistant-step"]:not([data-turn-process-member])::before { content: "Assistant"; }
    [data-chat-flow-kind="turn-process"] {
      --dsh-content-font-size: 13px; font-size: 13px; line-height: 1.5;
    }
    [data-chat-flow-kind="turn-process"] button[data-turn-process] {
      height: auto; min-height: 36px; gap: 10px;
      border: 1px solid color-mix(in srgb, currentColor 16%, transparent);
      border-radius: 10px; padding: 8px 12px;
      background: color-mix(in srgb, currentColor 3%, transparent);
    }
    [data-chat-flow-kind="turn-process"] button[data-turn-process]::before {
      content: "Activity"; margin: 0; flex: none;
    }
    [data-chat-flow-kind="context"], [data-chat-flow-kind="compaction"],
    [data-chat-flow-kind="manual-compaction"], [data-chat-flow-kind="model-retry"],
    [data-chat-flow-kind="turn-error"], [data-chat-flow-kind="turn-max-tokens"] {
      --dsh-content-font-size: 13px; font-size: 13px; line-height: 1.5;
      padding: 10px 14px; border-inline-start: 3px solid #b88930;
      background: color-mix(in srgb, currentColor 3%, transparent); border-radius: 4px;
    }
    [data-chat-flow-kind="turn-error"]::before { content: "Error"; }

    .qode-composer-control { display: flex; align-items: center; justify-content: center; gap: 6px;
      box-sizing: border-box; min-height: 32px; padding: 4px 8px; border: 0; border-radius: 8px;
      background: transparent; color: var(--dsw-alias-label-secondary); font: inherit;
      line-height: 20px; cursor: pointer; white-space: nowrap; }
    .qode-composer-control:hover:not(:disabled), .qode-composer-control[aria-expanded="true"],
    details[open] > .qode-composer-control { background: var(--dsw-alias-interactive-bg-hover); }
    .qode-composer-control:focus-visible { outline: 2px solid var(--dsw-alias-state-business-primary); outline-offset: 2px; }
    .qode-composer-control:disabled { opacity: .5; cursor: default; }

    .qode-task-progress, .qode-performance-details {
      box-sizing: border-box; border: 1px solid var(--dsw-alias-border-l2);
      background: var(--dsw-alias-bg-base); color: var(--dsw-alias-label-primary); overflow-wrap: anywhere;
    }
    .qode-task-progress { display: flex; align-items: center; flex-wrap: wrap; gap: 2px 12px;
      width: calc(100% - var(--dsh-composer-side-clearance) * 2); max-width: var(--dsh-composer-card-max-width);
      min-width: 0; margin: 0 auto; padding: 4px 6px 4px 14px; border-radius: 10px; font-size: 12px; line-height: 18px; }
    .qode-task-label { font-weight: 500; }
    .qode-research-progress { flex-basis: 100%; padding: 2px 0 4px;
      border-bottom: 1px solid var(--dsw-alias-border-l2); overflow-wrap: anywhere; }
    .qode-research-progress > details { color: var(--dsw-alias-label-secondary); }
    .qode-research-progress summary { width: fit-content; cursor: pointer; }
    .qode-research-progress ol { margin: 2px 0; padding-inline-start: 22px; }
    .qode-research-plan { flex-basis: 100%; min-width: 0; }
    .qode-research-plan summary { width: fit-content; cursor: pointer; }
    .qode-research-plan ul { margin: 4px 0; padding-inline-start: 22px; max-height: min(28dvh, 250px);
      overflow: auto; overscroll-behavior: contain; }
    .qode-research-plan li strong { color: var(--dsw-alias-label-secondary); font-weight: 600; }
    .qode-task-details { display: flex; flex-wrap: wrap; gap: 2px 12px;
      color: var(--dsw-alias-label-secondary); font-variant-numeric: tabular-nums; }
    .qode-task-details > span { white-space: nowrap; }
    .qode-performance-trigger { margin-inline-start: auto; min-height: 28px; }

    .qode-performance-details { position: fixed; inset: 0; width: min(580px, calc(100% - 32px));
      max-height: calc(100dvh - 32px); margin: auto; padding: 16px 20px; overflow: auto;
      overscroll-behavior: contain; border-radius: 14px; box-shadow: var(--dsw-elevation-panel);
      font-size: 13px; line-height: 1.5; }
    .qode-performance-details::backdrop { background: rgb(0 0 0 / 38%); }
    .qode-performance-details header { display: flex; align-items: center; justify-content: space-between;
      gap: 12px; padding-bottom: 10px; border-bottom: 1px solid var(--dsw-alias-border-l2); }
    .qode-performance-details h2 { margin: 0; font-size: 16px; font-weight: 600; }
    .qode-performance-details dl { display: grid; grid-template-columns: fit-content(30%) minmax(0, 1fr);
      gap: 8px 18px; margin: 16px 0; }
    .qode-performance-details dt, .qode-performance-details footer p { color: var(--dsw-alias-label-secondary); }
    .qode-performance-details dd { display: flex; flex-wrap: wrap; gap: 0 12px; margin: 0;
      font-variant-numeric: tabular-nums; }
    .qode-performance-details footer { display: grid; gap: 12px; padding-top: 12px;
      border-top: 1px solid var(--dsw-alias-border-l2); }
    .qode-performance-details footer p { margin: 0; font-size: 12px; }
    .qode-performance-details footer button { justify-self: end; border: 1px solid var(--dsw-alias-border-l2); }
  `;
  ctx.effect(() => { document.head.appendChild(style); return () => style.remove(); });
}})});
