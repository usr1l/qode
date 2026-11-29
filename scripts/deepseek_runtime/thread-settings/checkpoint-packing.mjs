// The budget applies to the entire stored frame, including caller-owned framing.
// Price each proposed change in that frame. Never shorten a verified quotation.
const sentences = new Intl.Segmenter('en', {granularity:'sentence'});

export const recordKey = (id, quote) => JSON.stringify([id, quote]);

function correctionGroups(records, selectedKeys) {
  const byKey = new Map(records.map(row => [recordKey(row.id, row.quote), row]));
  const neighbours = new Map(records.map(row => [row, []]));
  for (const row of records) {
    const previous = row.replaces && byKey.get(recordKey(row.replaces, row.previousQuote));
    if (previous) {
      neighbours.get(row).push(previous);
      neighbours.get(previous).push(row);
    }
  }
  const seen = new Set();
  function collect(row) {
    const group = [], pending = [row];
    while (pending.length) {
      const item = pending.pop();
      if (!item || seen.has(item)) continue;
      seen.add(item);
      group.push(item);
      for (const neighbour of neighbours.get(item)) pending.push(neighbour);
    }
    return group;
  }
  const selected = [...selectedKeys].map(key => collect(byKey.get(key))).filter(group => group.length);
  const inherited = records.toReversed().map(collect).filter(group => group.length);
  return {selected, inherited};
}

export function packCheckpoint({text, hint, preferredHint, recent, records, spare = [], selectedKeys, renderRecords}, options) {
  const boundaryLines = recent ? recent.text.split('\n') : [];
  const boundaryHeading = boundaryLines.shift();
  const narrative = (value, lookup) => ({type:'text', text:[value, lookup].filter(Boolean).join('\n')});
  const positions = new Map([...records, ...spare].map(row => [row, Number(row.id.slice(4))]));
  function render(value, lookup, reasons, rows) {
    // The recovery writer has already included the archive path and lookup hint.
    // This block must survive even when every optional quotation is omitted.
    const blocks = [options.archiveBlock ?? narrative(value, lookup)];
    if (reasons.length) blocks.push({type:'text', text:[boundaryHeading, ...reasons].join('\n')});
    if (rows.length) blocks.push(renderRecords(rows === records ? records :
      rows.toSorted((a,b) => positions.get(a) - positions.get(b))));
    return blocks;
  }

  let full = render(text, hint, boundaryLines, records);
  const {priceFrame, maxFrameTokens, onPacking} = options;
  if (priceFrame === undefined && maxFrameTokens === undefined) return full;
  if (typeof priceFrame !== 'function' || !Number.isSafeInteger(maxFrameTokens))
    throw new Error('Checkpoint packing requires complete frame pricing and an integer budget.');
  let before = priceFrame(full);
  const report = (after, count, reasons, shortened) => onPacking?.({tokensBefore:before, tokensAfter:after,
    recordsBefore:records.length, recordsAfter:count, boundariesBefore:boundaryLines.length,
    boundariesAfter:reasons, narrativeShortened:shortened});
  if (before <= maxFrameTokens) {
    // Additional originals are expendable. Never displace a selected quotation,
    // a decision, a correction chain or the narrative to retain them.
    let admitted = records;
    for (const row of spare) {
      const next = [...admitted, row].sort((a,b) => Number(a.id.slice(4)) - Number(b.id.slice(4)));
      const blocks = render(text, hint, boundaryLines, next);
      const cost = priceFrame(blocks);
      if (cost <= maxFrameTokens) {
        admitted = next;
        full = blocks;
        before = cost;
      }
    }
    // Use remaining space for follow-up guidance only after original evidence.
    if (preferredHint && !options.archiveBlock) {
      const guided = render(text, preferredHint, boundaryLines, admitted);
      const cost = priceFrame(guided);
      if (cost <= maxFrameTokens) {
        full = guided;
        before = cost;
      }
    }
    report(before, records.length, boundaryLines.length, false);
    return full;
  }

  const groups = correctionGroups(records, selectedKeys);
  let value = text, lookup = hint, reasons = [], rows = [];
  const fits = (v=value, why=reasons, entries=rows) => priceFrame(render(v, lookup, why, entries)) <= maxFrameTokens;
  // Preserve one lookup route even in a very small frame. No verified claims are
  // implied by an abbreviated hint or an omitted source.
  if (!fits('')) lookup = 'Read earlier originals with checkpoint_read.';
  if (!fits('')) {
    report(null, 0, 0, Boolean(text));
    throw Object.assign(new Error('No room for checkpoint framing and source lookup.'), {code:'EMPTY_RESPONSE'});
  }

  const units = [...sentences.segment(text)].map(part => part.index + part.segment.length);
  function longestPrefix(why, entries) {
    if (fits(text, why, entries)) return text;
    // If the first statement fits, keep whole statements up to the budget. Leave
    // an overlong single statement in the originals rather than clipping a qualifier.
    let low = 0, high = units.length;
    while (low < high) {
      const mid = Math.ceil((low + high) / 2);
      if (fits(text.slice(0, units[mid - 1]).trimEnd(), why, entries)) low = mid;
      else high = mid - 1;
    }
    return low ? text.slice(0, units[low - 1]).trimEnd() : '';
  }

  // Reserve room for the goal, top-ranked new selection and latest reason when
  // they fit together. An oversized correction group is skipped as a whole.
  const lead = text.slice(0, units[0]).trimEnd();
  const top = groups.selected.find(group => fits(lead, [], group)) ?? [];
  const latest = boundaryLines.slice(0, 1);
  if (latest.length && fits(lead, latest, top)) reasons = latest;
  value = longestPrefix(reasons, top);
  for (const group of groups.selected) if (fits(value, reasons, [...rows, ...group])) rows.push(...group);
  for (const reason of boundaryLines.slice(reasons.length)) if (fits(value, [...reasons, reason])) reasons.push(reason);
  for (const group of groups.inherited) if (fits(value, reasons, [...rows, ...group])) rows.push(...group);
  const packed = render(value, lookup, reasons, rows);
  report(priceFrame(packed), rows.length, reasons.length, value !== text);
  return packed;
}
