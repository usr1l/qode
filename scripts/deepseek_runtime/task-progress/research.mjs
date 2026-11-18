// Summarize native actions and result metadata. Page text and model reasoning
// are deliberately absent from progress snapshots.
const MAX_CHECKPOINTS = 6;

function hostname(value) {
  if (typeof value !== 'string' || value.length > 4096) return '';
  try {
    const url = new URL(value);
    return ['https:', 'http:'].includes(url.protocol) ? url.hostname.slice(0, 80) : '';
  } catch {
    return '';
  }
}

function requestedHost(argumentsJson) {
  if (typeof argumentsJson !== 'string' || argumentsJson.length > 8192) return '';
  try { return hostname(JSON.parse(argumentsJson)?.url); }
  catch { return ''; }
}

export class ResearchProgress {
  checkpoints = [];
  #serial = 0;
  #source = '';
  #started = false;
  #receivedResult = false;
  #writing = false;

  #record(text) {
    if (this.checkpoints.at(-1)?.text === text) return;
    this.checkpoints.push({id: ++this.#serial, text});
    if (this.checkpoints.length > MAX_CHECKPOINTS) this.checkpoints.shift();
  }

  call({name, arguments: args}) {
    let source = '';
    if (name === 'web_search') {
      if (!this.#started) this.#record('Searching for sources');
      else if (this.#source || this.#writing) this.#record('Returning to search for another source');
    } else if (name === 'web_fetch') {
      source = requestedHost(args);
      if (source !== this.#source || !this.#started) {
        this.#record(source ? `Checking ${source}` : 'Checking a source');
      }
    } else if (name === 'recall_research_evidence') {
      this.#record('Looking for evidence from earlier in this chat');
    } else return;
    this.#source = source;
    this.#started = true;
    this.#writing = false;
    return source;
  }

  result(call, {meta, message}) {
    if (call?.source === undefined) return;
    const {name, source: requested} = call;
    this.#receivedResult = true;
    if (name === 'web_search') {
      if (message.isError) this.#record('Search failed');
      else if (Array.isArray(meta?.sources)) {
        const count = meta.sources.length;
        this.#record(count ? `Search returned ${count} source ${count === 1 ? 'link' : 'links'}` : 'Search returned no source links');
      }
    } else if (name === 'web_fetch') {
      const source = hostname(meta?.url) || requested;
      const code = Number.isInteger(meta?.statusCode) && meta.statusCode >= 100 && meta.statusCode <= 599
        ? meta.statusCode : null;
      if (code >= 400) this.#record(`${source || 'Source'} returned HTTP ${code}`);
      else if (message.isError) this.#record(source ? `Could not fetch ${source}` : 'Could not fetch a source');
      else if (code >= 200 && code < 300) {
        this.#record(meta.truncated ? `Fetched part of ${source || 'a source'}` : `Fetched ${source || 'a source'}`);
      }
    } else if (name === 'recall_research_evidence') {
      if (message.isError) this.#record('Earlier evidence lookup failed');
      else if (typeof meta?.matched === 'boolean') {
        this.#record(meta.matched ? 'Recovered earlier source evidence' : 'No earlier evidence matched');
      }
    }
  }

  context(phase) {
    if (!this.#started) return;
    if (phase === 'started') this.#record('Compacting earlier context');
    else if (phase === 'completed') this.#record('Context compaction complete');
    else if (phase === 'failed') this.#record('Context compaction failed');
    else if (phase === 'cancelled') this.#record('Context compaction interrupted');
  }

  writing() {
    if (!this.#receivedResult || this.#writing) return;
    this.#record('Writing an update after checking sources');
    this.#writing = true;
  }
}
