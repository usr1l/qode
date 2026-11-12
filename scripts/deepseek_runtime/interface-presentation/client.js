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
  `;
  ctx.effect(() => { document.head.appendChild(style); return () => style.remove(); });
}})});
