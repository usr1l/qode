const passageChars = 640;

export function excerptAt(text, offset) {
  // Public offsets count UTF-16 units, but a returned passage always contains whole characters.
  const splitsCharacter = i => i > 0 && i < text.length && /[\uD800-\uDBFF]/.test(text[i - 1])
    && /[\uDC00-\uDFFF]/.test(text[i]);
  const start = splitsCharacter(offset) ? offset - 1 : offset;
  let end = Math.min(text.length, start + passageChars);
  if (splitsCharacter(end)) end--;
  return {start, text: text.slice(start, end)};
}

export function* passageWindows(text) {
  // Keep column headings and neighboring lines with a match near a window boundary.
  for (let offset = 0; offset < text.length; offset += passageChars - 160) {
    yield excerptAt(text, offset);
    if (offset + passageChars >= text.length) return;
  }
}
