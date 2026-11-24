// DeepSeek owns registry selection, scope, invocation policy and tool dispatch.
import {spawn} from 'node:child_process';
import {listObservation} from './catalog.mjs';

export const inject = ['skills', 'tools'];
const validName = value => typeof value === 'string' && value.length <= 256 && /^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(value);
const validReport = value => value === undefined || typeof value === 'string' && value.length > 0
  && value.length <= 4096 && !/[\x00-\x1f\x7f-\x9f]/.test(value);

export function createBridge(config) {
  const children = new Set();
  let closed = false;
  const call = (input, signal) => {
    if (closed) throw new Error('Skill inspection is closed.');
    if (signal?.aborted) throw signal.reason;
    if (children.size >= 4) throw new Error('Skill inspection is busy. Try again shortly.');
    const body = JSON.stringify(input);
    if (Buffer.byteLength(body) > 524288) throw new Error('Skill metadata exceeds the inspection limit.');
    return new Promise((resolve, reject) => {
      const child = spawn(config.python, [config.helper], {stdio: ['pipe', 'pipe', 'pipe'],
        env: Object.fromEntries(['PATH', 'HOME', 'LANG'].filter(key => process.env[key] !== undefined)
          .map(key => [key, process.env[key]]))});
      children.add(child);
      const chunks = [];
      let size = 0, failed;
      const stop = () => {
        failed ??= new Error('Skill inspection interrupted. No skill script or model request was run.');
        child.kill('SIGTERM');
      };
      const timer = setTimeout(stop, 10000);
      signal?.addEventListener('abort', stop, {once: true});
      if (signal?.aborted) stop();
      child.stdout.on('data', chunk => {
        size += chunk.length;
        if (size > 524288) { failed = new Error('Skill inspection response is too large.'); stop(); }
        else chunks.push(chunk);
      });
      child.stderr.resume();
      child.stdin.on('error', () => {});
      child.on('error', error => { failed = error; });
      child.on('close', code => {
        clearTimeout(timer); signal?.removeEventListener('abort', stop); children.delete(child);
        if (failed) return reject(failed);
        try {
          const result = JSON.parse(Buffer.concat(chunks).toString('utf8'));
          if (result.error) throw new Error(result.error);
          if (code !== 0 || !result.result) throw new Error('Skill inspection helper failed.');
          resolve(result.result);
        } catch (error) { reject(error); }
      });
      child.stdin.end(body);
    });
  };
  return {call, async close() {
    closed = true;
    await Promise.all([...children].map(child => new Promise(resolve => {
      child.once('close', resolve); child.kill('SIGTERM');
    })));
  }};
}

export function apply(ctx, config) {
  const bridge = createBridge(config);
  const optionsFor = (agent, signal) => {
    if (!agent) throw new Error('Choose an open native conversation to inspect its skill scope.');
    if (agent.session.header.origin === 'subagent' || agent.session.header.parentSession !== undefined)
      throw new Error('Inspect skills on an ordinary native conversation.');
    signal?.throwIfAborted();
    return {cwd: agent.session.header.cwd, scope: agent, signal};
  };
  const list = async ({agent, signal, limit} = {}) => {
    const bounded = signal ? AbortSignal.any([signal, AbortSignal.timeout(10000)]) : AbortSignal.timeout(10000);
    const catalog = await ctx.skills.snapshot(optionsFor(agent, bounded));
    bounded.throwIfAborted();
    return bridge.call({action: 'list', ...listObservation(catalog, {limit})}, bounded);
  };
  const check = async (name, {agent, signal, reportPath, identity} = {}) => {
    if (!validName(name)) throw new Error('Choose a native kebab-case skill name.');
    if (!validReport(reportPath)) throw new Error('Choose a bounded evaluator report path.');
    const options = optionsFor(agent, signal);
    const catalog = await ctx.skills.snapshot(options);
    const definition = await ctx.skills.get(name, options);
    signal?.throwIfAborted();
    const toolRegistry = agent.ctx?.tools ?? ctx.tools;
    const registered = toolRegistry.schemas(agent).map(tool => tool.name);
    const header = agent.session.requestHeader();
    const admitted = header?.tools?.map(tool => tool.name);
    // The actual last request is authoritative for observed admission. It does
    // not prove a future catalog or a permission grant. No loader is invoked.
    const tools = {registered, admitted: admitted ?? null,
      basis: admitted?.includes('run_code') ? 'native-ptc-transport' : 'last-admitted-native-request'};
    const selectedReport = reportPath ?? config.reportPath;
    return bridge.call({name, definition: definition && Object.fromEntries(
      Object.entries(definition).filter(([key]) => key !== 'content')),
      complete: catalog.complete, tools, ...(identity === undefined ? {} : {identity}),
      ...selectedReport !== undefined ? {report_path: selectedReport} : {},
    }, signal);
  };
  ctx.provide('qodeSkillPreflight', {check, list});
  ctx.on('dispose', () => bridge.close());
}
