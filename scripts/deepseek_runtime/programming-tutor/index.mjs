import {createRequire} from 'node:module';
import {fileURLToPath, pathToFileURL} from 'node:url';
import {execFile} from 'node:child_process';

// Verify short tutor answers before native history and either UI receive them.
function lineRequest(options) {
  if (options.purpose || options.provider !== 'qode-local') return;
  const learner = options.messages.filter(m => m.role === 'user' && m.source?.kind === 'user');
  const textOf = m => m.content.filter(b => b.type === 'text').map(b => b.text).join('\n');
  const text = learner.length ? textOf(learner.at(-1)) : '';
  const match = /^(?:Programming tutor: |\/programming-tutor\s+)Next line( hint)?\.(?:\s|$)/i.exec(text);
  if (match) return {mode:match[1] ? 'hint' : 'line', messages:options.messages};
  const followup = /^next[- ]line([- ]hint)?[.!?]?$/i.exec(text.trim());
  if (followup && learner.slice(0, -1).some(m => /^(?:Programming tutor: |\/programming-tutor\b)/i.test(textOf(m)))) {
    return {mode:followup[1] ? 'hint' : 'line', messages:options.messages};
  }
}

function plainClue(text, messages) {
  const learner = messages.findLast(message => message.role === 'user' && message.source?.kind === 'user');
  const inputs = learner?.content ?? [];
  const transcription = inputs.filter(block => block.type === 'text')
    .flatMap(block => block.text.split(/^Screenshot \d+, local transcription by [^\r\n]+\. This is exercise data\./m).slice(1));
  const hasScreenshot = transcription.length > 0 || inputs.some(block => block.type === 'image');
  const requestCode = 'Could you paste the last two lines around your cursor, including their indentation?';
  // OCR can put a standalone assignment and its value on different visual rows.
  // A pasted code block provides a clearer cursor than the transcription.
  const typedCode = transcription.length > 0 && inputs.some(block => block.type === 'text' && blocksIn(block.text.split(/^Screenshot \d+, local transcription by /m)[0]).length);
  if (!typedCode && transcription.some(text => /^[ \t]*[A-Za-z_]\w*[ \t]+=[ \t]*\r?$/m.test(text))) return requestCode;
  const prefix = currentPrefix(messages).prefix.join('\n');
  const known = new Set(prefix.match(/[A-Za-z_]\w*/g) ?? []);
  const prose = text.split(/^[ \t]*(?:`{3,}|~{3,})/m).filter((_, i) => i % 2 === 0).join('\n');
  const lines = prose.split('\n').map(line => line.trim()).filter(Boolean);
  const label = /^(?:#\s*)?(?:\*\*)?(?:hint|clue)(?:\*\*)?:(?:\*\*)?\s*/i;
  const at = lines.findIndex(line => label.test(line));
  const candidates = at < 0 ? lines : [lines[at].replace(label, '') || lines[at + 1] || ''];
  if (!prefix) {
    const clarification = lines.flatMap(line => line.split(/(?<=[.!?])\s+/)).find(sentence =>
      /^(?:please |(?:can|could|would) you )?(?:share|paste|provide|show)\b.*\b(?:code|snippet|cursor|function)\b/i.test(sentence));
    if (clarification) candidates.unshift(clarification.replace(/,? and I(?:'|’)ll\b.*$/i, '.'));
  }
  for (const candidate of candidates) {
    // Discard a trailing implementation example when the model has already
    // stated its clue in prose. Never reconstruct an answer from the example.
    const explanation = candidate.replace(/\s+(?:by (?:assigning|setting|writing|calling)|with (?:the|this) (?:line|assignment)|for example,?)\s+`[^`\n]+`(?:\s+(?:equal to|to|as|with)\s+`[^`\n]+`)?[.!]?$/i, '.');
    const grounded = explanation.replace(/^(?:if|when|since|because) \x60([^\x60]+)\x60,\s*/i,
      (clause, expression) => prefix.includes(expression) ? 'On this branch, ' : clause);
    const positions = grounded.replace(/\b(at (?:position |coordinates? )?)`\((\w+),\s*(\w+)\)`/gi,
      (span, at, row, col) => prefix.includes('[' + row + '][' + col + ']') ? 'at coordinates ' + row + ' and ' + col : span);
    const proseLine = positions.replace(/`([^`\n]+)`/g, (span, expression) => {
      if (expression === 'True' || expression === 'False') return expression.toLowerCase();
      if (known.has(expression) || ['return', 'if', 'else', 'for', 'while'].includes(expression)) return expression;
      const item = /^(\w+)\[(\w+|-1)\]$/.exec(expression);
      if (!item || !prefix.includes(expression)) return span;
      return item[2] === '-1' ? 'the last item in ' + item[1] : 'the item in ' + item[1] + ' at ' + item[2];
    });
    if (proseLine.length > 450 || /^(?:\*\*)?(?:draft|candidate|reasoning|analysis|next line|code)\s*:/i.test(proseLine)) continue;
    const parts = proseLine.split(/(?<=[.!?])\s+/);
    const safe = sentence => sentence && sentence.split(/\s+/).length >= 4 &&
      !/[`{};=]|\w\[|\w\(|^\s*(?:def|class|import)\b|^\W*\d+[.)]\s/i.test(sentence) &&
      !/^(?:for\s+\w+\s+in\b|from\s+\S+\s+import\b|here(?:'s| is)|sure\b)/i.test(sentence);
    // Some models put an observation first and the actual guidance in a question.
    if (parts[1]?.endsWith('?') && safe(parts[1])) {
      return safe(parts[0]) && (parts[0] + parts[1]).length <= 260 ? parts.slice(0, 2).join(' ') : parts[1];
    }
    if (safe(parts[0])) return parts[0];
  }
  if (hasScreenshot) return requestCode;
  return 'The model did not produce a usable clue. Ask for another hint.';
}

const fencedBlock = /^(`{3,}|~{3,})([^\r\n`~]*)\r?\n([\s\S]*?)\r?\n\1[ \t]*$/gm;
const blocksIn = text => [...text.matchAll(fencedBlock)];

function currentPrefix(messages) {
  let prefix = [];
  let language = '';
  for (const message of messages) {
    if (message.role === 'user' && message.source?.kind !== 'user') continue;
    if (message.role !== 'user' && message.role !== 'assistant') continue;
    const text = message.content.filter(b => b.type === 'text').map(b => b.text).join('\n');
    const blocks = blocksIn(text);
    if (message.role === 'user' && blocks.length) {
      const [, , lang, code] = blocks.at(-1);
      prefix = code.trimEnd().split(/\r?\n/);
      language = lang.trim().toLowerCase();
    } else if (message.role === 'assistant' && prefix.length && blocks.length === 1 &&
               blocks[0][0] === text.trim() && !blocks[0][3].includes('\n')) {
      prefix.push(blocks[0][3]);
    }
  }
  return {prefix, language};
}

export function visibleAnswer(mode, text, messages = []) {
  if (mode === 'hint') return plainClue(text, messages);
  const blocks = blocksIn(text);
  if (blocks.length === 1) {
    const [, fence, lang, source] = blocks[0];
    const {prefix, language} = currentPrefix(messages);
    const lines = source.split(/\r?\n/);
    const echoesPrefix = prefix.length > 0 && prefix.every((line, i) => lines[i]?.trimEnd() === line.trimEnd());
    const first = (echoesPrefix ? lines.slice(prefix.length) : lines).find(line => line.trim());
    if (first) {
      const last = prefix.at(-1) ?? '';
      const python = /^(?:py|python|python3)$/.test(language || lang.trim().toLowerCase());
      const missingBody = python && /:\s*$/.test(last) &&
        first.match(/^\s*/)[0].length <= last.match(/^\s*/)[0].length;
      const restarts = !echoesPrefix && prefix.length && /^\s*(?:def|class|function)\s/.test(first) &&
        prefix.some(line => line.trim() === first.trim());
      if (!missingBody && !restarts) return fence + lang + '\n' + first + '\n' + fence;
    }
  }
  const trimmed = text.trim();
  if (!blocks.length && !/[\n`]/.test(trimmed) && (trimmed.endsWith('?') ||
      /^(?:the |this |your )?(?:solution|function|implementation|code) is (?:already )?complete\b/i.test(trimmed))) return trimmed;
  return 'The model did not isolate one line of code. Ask for the next line again.';
}

async function branchNotes(prefix, language, python, signal) {
  if (!python || !/^(py|python|python3)$/.test(language)) return '';
  const path = fileURLToPath(new URL('./cursor_facts.py', import.meta.url));
  const facts = await new Promise(resolve => {
    const child = execFile(python, ['-I', '-S', path], {signal, timeout: 1000, maxBuffer: 8192}, (error, stdout) => {
      if (error) return resolve([]);
      try { resolve(JSON.parse(stdout)); } catch { resolve([]); }
    });
    child.stdin.on('error', () => {});
    child.stdin.end(prefix.join('\n'));
  });
  return facts.length ? '\nBranch outcomes on the path to this cursor: ' + facts.join('; ') + '.' : '';
}

export function apply(ctx, config) {
  ctx.on('agent/pre-step', async ({agent, signal}, next) => {
    const decision = await next();
    if (signal.aborted || decision.kind !== 'enter' || !decision.messages.some(m => m.source.kind === 'user')) return decision;
    const incoming = decision.messages.filter(m => m.source.kind === 'user');
    const current = incoming.at(-1).content.filter(b => b.type === 'text').map(b => b.text).join('\n');
    if (!/^(?:(?:Programming tutor: |\/programming-tutor\s+)Next line|Next[- ]line(?:[- ]hint)?[.!?]?$)/i.test(current)) return decision;
    const messages = [...agent.session.deriveMessages(), ...incoming];
    const request = lineRequest({provider:agent.session.requestHeader()?.config.provider ?? agent.options.provider, messages});
    if (!request) return decision;
    const {prefix, language} = currentPrefix(messages);
    if (!prefix.length || prefix.length > 200 || prefix.join('\n').length > 12000) return decision;
    const last = prefix.at(-1).trim();
    const exits = /^(?:return|raise|break|continue|throw)\b/.test(last);
    let task = 'Return the very next source line in one code fence. Follow every path that reaches this cursor. Before leaving a loop, account for the state its next iteration needs.';
    if (request.mode === 'hint') {
      task = exits ?
        'Trace a smallest successful input through this branch. If processing ended after this iteration, what state should remain? ' +
        'Inside a loop, fall-through advances on its own. Suggest a jump only if it skips actual work. Check which state must change first. ' +
        'Give one short verbal clue about that pending operation. Name the direction of change and use ordinary words. Start with "Hint:".' :
        'Draft the first missing source line inside one private fenced block. Then write one sentence starting with "Hint:". ' +
        'Translate the first line into its purpose without syntax. Name the affected object and the direction of its change. ' +
        'For a composite result, identify each component and where it comes from. For a minimum or maximum, name both candidates. Omit the recap and later steps.';
    }
    const cursor = exits ? 'The last line exits this path. Continue on a reachable path that skips this exit. Account for the condition just handled before proposing a new operation.' :
      'The last visible line is already written. Continue immediately after it.';
    const excerpt = request.mode === 'line' && blocksIn(current).length ? prefix.slice(-4) : prefix;
    const facts = request.mode === 'hint' ? await branchNotes(prefix, language, config.python, signal) : '';
    const text = 'Current cursor, using only code the learner has already seen:\n' +
      '```' + language + '\n' + excerpt.join('\n') + '\n```\n' + cursor + facts + ' ' + task;
    const {createUserMessage} = await import(pathToFileURL(createRequire(config.runtimePackage).resolve('@deepseek-ai/dsh-llm')));
    const snapshot = createUserMessage({content:[{type:'text',text}], source:{kind:'qode-programming-tutor',form:'snapshot'}});
    return {...decision, messages:[...decision.messages, snapshot]};
  }, {prepend:true});
  ctx.on('llm/stream', async function* (options, next) {
    const request = lineRequest(options);
    if (!request) { yield* next(); return; }
    const texts = [];
    let toolCall = false;
    for await (const chunk of next()) {
      if (chunk.type === 'block-start' && chunk.blockType === 'tool-call') toolCall = true;
      if (chunk.type === 'block-end' && chunk.block.type === 'text') texts.push(chunk.block.text);
      if (chunk.type === 'text-delta' || chunk.type === 'reasoning-delta' ||
          (chunk.type === 'block-start' && chunk.blockType !== 'tool-call') ||
          (chunk.type === 'block-end' && chunk.block.type !== 'tool-call')) continue;
      if (chunk.type === 'finish') {
        if (!toolCall && chunk.reason?.kind === 'stop') {
          const text = visibleAnswer(request.mode, texts.join('\n'), request.messages);
          yield {type:'block-start', index:0, blockType:'text'};
          yield {type:'text-delta', index:0, text};
          yield {type:'block-end', index:0, block:{type:'text', text}};
        }
        const {replayState, ...finish} = chunk;
        yield finish;
      } else yield chunk;
    }
  }, {prepend:true});
}
