// Change only the model-facing projection after native spill retention.
// The canonical HTML and any full spilled result keep their original bytes.
// Do not consume unescaped nested brackets as image-alt text. This also
// avoids repeatedly rescanning open brackets in malformed source text.
const DATA_IMAGE = /(?<!\\)!\[((?:\\.|[^\[\]\\\r\n])*)\]\([ \t]*(<)?data:image\/[a-z0-9.+-]+(?:;[a-z0-9.+_-]+=[a-z0-9.+_:%-]+)*;base64,([a-z0-9+/]*={0,2})(>)?(?:[ \t]+("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'))?[ \t]*\)/gi;

function imageText(text) {
  // Source headers and link destinations may themselves contain image-like
  // query strings. Never rewrite any part of those URLs.
  return text.split(/((?:https?|ftp):\/\/[^\s<>]+)/i).map((part, index) => {
    if (index % 2) return part;
    return part.replace(DATA_IMAGE, (original, alt, opening, payload, closing, title) => {
      // Short/malformed destinations do not justify changing their display.
      if (payload.length < 64 || payload.length % 4 !== 0 || !!opening !== !!closing) return original;
      return `[Image${alt ? ': ' + alt : ''}${title ? '; title ' + title : ''}; inline data omitted]`;
    });
  }).join('');
}

function outsideInlineCode(line) {
  let result = '', offset = 0;
  for (;;) {
    const opening = /`+/.exec(line.slice(offset));
    if (!opening) return result + imageText(line.slice(offset));
    const start = offset + opening.index, marker = opening[0];
    result += imageText(line.slice(offset, start));
    let end = start + marker.length, closing;
    while ((closing = /`+/.exec(line.slice(end)))) {
      const position = end + closing.index;
      end = position + closing[0].length;
      if (closing[0] === marker) break;
    }
    // Preserve unmatched backticks and their remainder conservatively.
    if (!closing) return result + line.slice(start);
    result += line.slice(start, end);
    offset = end;
  }
}

export function omitInlineImageData(text) {
  if (typeof text !== 'string' || !/data:image\//i.test(text)) return text;
  let fence;
  return text.split(/(?<=\n)/).map(line => {
    // Quoted blocks can contain nested code fences. Keep them unchanged.
    if (/^ {0,3}>/.test(line)) return line;
    const marker = /^ {0,3}(`{3,}|~{3,})/.exec(line);
    if (fence) {
      if (marker && marker[1][0] === fence[0] && marker[1].length >= fence.length
          && /^[ \t\r\n]*$/.test(line.slice(marker[0].length))) fence = undefined;
      return line;
    }
    if (marker) { fence = marker[1]; return line; }
    if (/^(?: {4}|\t)/.test(line)) return line;
    return outsideInlineCode(line);
  }).join('');
}

export function applyWebImageProjection(ctx, local) {
  // Registered after spill.apply and prepended so next() first preserves the
  // complete formatted source, then returns its bounded model-facing content.
  ctx.on('tools/post-execute', async (exec, result, next) => {
    const decision = await next();
    if (decision.kind !== 'accept' || Object.hasOwn(decision, 'value')
        || result.isError || exec.name !== 'web_fetch' || exec.parent !== undefined
        || !local(exec.agent) || result.value?.body?.kind !== 'html'
        || !(result.value.statusCode >= 200 && result.value.statusCode < 300)) return decision;
    // A spill tail can omit an opening code fence. Exclude code-bearing HTML
    // before looking at the retained preview rather than guessing its scope.
    if (/<(?:pre|code)\b/i.test(result.value.body.content)
        || result.content.some(block => block.type === 'text' && /`|~~~/.test(block.text))) return decision;
    const content = decision.content ?? result.content;
    let changed = false;
    const projected = content.map(block => {
      if (block.type !== 'text') return block;
      const text = omitInlineImageData(block.text);
      if (text === block.text) return block;
      changed = true;
      return {...block, text};
    });
    return changed ? {...decision, content: projected} : decision;
  }, {prepend: true});
}
