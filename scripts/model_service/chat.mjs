// Built-in chat uses an already-loaded instance. This worker never loads a model.
import {Chat, LMStudioClient} from '@lmstudio/sdk';
import readline from 'node:readline';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const MAX_REQUEST_BYTES = 64 * 1024 * 1024;
const MAX_TEXT = 2 * 1024 * 1024;
const failure = error => String(error?.message || error).slice(0, 1200);

export function validateRequest(request) {
  if (!request || request.action !== 'chat' || typeof request.model !== 'string' || !request.model
      || request.model.length > 256 || /[\x00\r\n]/.test(request.model)) throw Error('Invalid chat model identifier');
  const endpoint = new URL(request.endpoint);
  if (!['http:', 'https:'].includes(endpoint.protocol) || endpoint.pathname.replace(/\/$/, '') !== '/v1'
      || endpoint.username || endpoint.password || endpoint.search || endpoint.hash) throw Error('Expected a configured /v1 endpoint');
  if (!Number.isInteger(request.max_output_tokens) || request.max_output_tokens < 1
      || !Number.isInteger(request.context_tokens) || request.context_tokens <= request.max_output_tokens
      || !Number.isFinite(request.temperature) || request.temperature < 0 || request.temperature > 2) throw Error('Invalid generation settings');
  if (!Array.isArray(request.messages) || request.messages.length > 10000 || !request.messages.length) throw Error('Invalid conversation history');
  let textSize = 0;
  for (const message of request.messages) {
    if (!message || !['user', 'assistant', 'system'].includes(message.role)
        || typeof message.content !== 'string' || !Array.isArray(message.images || [])) throw Error('Invalid chat message');
    textSize += message.content.length;
    if ((message.images || []).length > 4) throw Error('At most four images may accompany one message');
    for (const image of message.images || []) {
      if (!image || typeof image.name !== 'string' || typeof image.base64 !== 'string'
          || image.base64.length > 14 * 1024 * 1024 || !/^[A-Za-z0-9+/]*={0,2}$/.test(image.base64)) throw Error('Invalid supplied image');
    }
  }
  if (textSize > MAX_TEXT) throw Error('Conversation exceeds the built-in chat input limit; start a new chat');
  endpoint.protocol = endpoint.protocol === 'https:' ? 'wss:' : 'ws:';
  endpoint.pathname = '/';
  return endpoint.toString().replace(/\/$/, '');
}

export async function runPrediction(request, emit, {clientFactory = options => new LMStudioClient(options), signal} = {}) {
  let client, prediction, result, submitted = false, settled = false, cancelPromise;
  let content = '', reasoning = '', transportError = false;
  const checkCancel = () => { if (signal?.aborted) throw Error('Cancelled before model submission'); };
  const cancel = () => { if (prediction && !cancelPromise) cancelPromise = prediction.cancel().catch(() => { transportError = true; }); };
  try {
    const baseUrl = validateRequest(request);
    checkCancel();
    const log = (...args) => {
      if (/disconnect|connection|socket|transport|closed unexpectedly/i.test(args.join(' '))) transportError = true;
    };
    client = clientFactory({baseUrl, logger: {debug() {}, info() {}, warn: log, error: log}});
    const loaded = await client.llm.listLoaded();
    checkCancel();
    let model, info;
    for (const candidate of loaded) {
      const candidateInfo = await candidate.getModelInfo();
      if (candidateInfo.identifier === request.model && candidateInfo.deviceIdentifier == null) {
        model = candidate;
        info = candidateInfo;
        break;
      }
    }
    if (!model) throw Error('The selected model is not loaded. Run qode load first.');
    const loadConfig = await model.getLoadConfig();
    if (loadConfig.contextLength < request.context_tokens) throw Error('Loaded context is smaller than the configured context. Reload with the selected settings.');
    const hasImages = request.messages.some(message => message.images?.length);
    if (hasImages && !info.vision) throw Error('The selected model does not support images.');
    const history = Chat.empty();
    for (const message of request.messages) {
      checkCancel();
      const images = [];
      for (const image of message.images || []) {
        images.push(await client.files.prepareImageBase64(image.name, image.base64));
        checkCancel();
      }
      history.append(message.role, message.content, {images});
    }
    // Image embeddings add model-specific tokens. The SDK's stopAtLimit policy
    // remains authoritative; never silently trim saved history to make it fit.
    if (!hasImages) {
      const tokens = await model.countTokens(await model.applyPromptTemplate(history));
      emit({event: 'budget', prompt_tokens: tokens});
      if (tokens + request.max_output_tokens > Math.min(loadConfig.contextLength, request.context_tokens)) {
        throw Error('Conversation plus the output allowance exceeds the context window. Start a new chat or explicitly increase context.');
      }
    }
    checkCancel();
    emit({event: 'submitted'});
    submitted = true;
    prediction = model.respond(history, {
      maxTokens: request.max_output_tokens,
      temperature: request.temperature,
      contextOverflowPolicy: 'stopAtLimit',
      onPromptProcessingProgress: (progress, details) => emit({event: 'progress', progress,
        processed_tokens: details?.processedPromptTokenCount, prompt_tokens: details?.totalPromptTokenCount}),
    });
    signal?.addEventListener('abort', cancel, {once: true});
    if (signal?.aborted) cancel();
    for await (const fragment of prediction) {
      const type = fragment.reasoningType === 'reasoning' ? 'reasoning' : fragment.reasoningType === 'none' || !fragment.reasoningType ? 'text' : 'structure';
      if (type === 'text') content += fragment.content;
      else if (type === 'reasoning') reasoning += fragment.content;
      if (content.length + reasoning.length > 8 * 1024 * 1024) {
        await prediction.cancel();
        throw Error('Model output exceeded the built-in chat limit');
      }
      if (type !== 'structure') emit({event: 'delta', kind: type, text: fragment.content, tokens: fragment.tokensCount});
    }
    const final = await prediction;
    await cancelPromise;
    settled = true;
    content = final.nonReasoningContent ?? content;
    reasoning = final.reasoningContent ?? reasoning;
    const stop = final.stats?.stopReason;
    result = {outcome: stop === 'userStopped' ? 'interrupted' : ['failed', 'modelUnloaded'].includes(stop) ? 'failed' : 'succeeded',
      content, reasoning, stats: final.stats || {}, submitted, settled};
  } catch (error) {
    result = {outcome: submitted && !settled ? 'unknown' : signal?.aborted ? 'interrupted' : 'failed',
      error: failure(error), content, reasoning, submitted, settled};
  } finally {
    signal?.removeEventListener('abort', cancel);
    if (client) {
      try { await client[Symbol.asyncDispose](); }
      catch { if (submitted && !settled) transportError = true; }
    }
  }
  if (transportError && submitted && !settled) result.outcome = 'unknown';
  return result;
}

if (process.argv[1] && fileURLToPath(import.meta.url) === path.resolve(process.argv[1])) {
  const controller = new AbortController();
  const input = readline.createInterface({input: process.stdin, crlfDelay: Infinity});
  const emit = value => process.stdout.write(JSON.stringify(value) + '\n');
  let started = false;
  process.stdout.on('error', () => controller.abort());
  process.on('SIGINT', () => controller.abort());
  process.on('SIGTERM', () => controller.abort());
  input.on('close', () => controller.abort());
  input.on('line', line => {
    try {
      if (Buffer.byteLength(line) > MAX_REQUEST_BYTES) throw Error('Chat request is too large');
      const request = JSON.parse(line);
      if (request.action === 'cancel') { controller.abort(); return; }
      if (started) throw Error('This worker accepts one chat turn');
      started = true;
      runPrediction(request, emit, {signal: controller.signal}).then(result => {
        emit({event: 'result', ...result});
        input.close();
        process.stdin.destroy();
      }, error => { emit({event: 'result', outcome: 'unknown', submitted: true, settled: false, error: failure(error)}); input.close(); process.stdin.destroy(); });
    } catch (error) {
      emit({event: 'result', outcome: 'failed', submitted: false, settled: false, error: failure(error)});
      controller.abort();
      input.close();
      process.stdin.destroy();
    }
  });
  emit({event: 'ready'});
}
