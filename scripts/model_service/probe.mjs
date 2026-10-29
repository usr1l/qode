// Also executed as fixed source by Windows Node. No shell or model-supplied code.
import os from 'node:os';
import {execFileSync} from 'node:child_process';
const result = {platform: process.platform, hostname: os.hostname(), available_ram: os.freemem(), total_ram: os.totalmem(), gpus: [], timestamp: Date.now() / 1000};
const executable = process.argv[1];
if (executable) {
  try {
    const output = execFileSync(executable, ['--query-gpu=uuid,memory.free,memory.total', '--format=csv,noheader,nounits'],
      {encoding: 'utf8', timeout: 3000, maxBuffer: 65536, windowsHide: true});
    result.gpus = output.trim().split(/\r?\n/).filter(Boolean).map(line => {
      const [id, free, total] = line.split(',').map(part => part.trim());
      return {id, available: Number(free) * 1048576, total: Number(total) * 1048576};
    });
  } catch { result.gpu_error = 'GPU memory telemetry unavailable'; }
}
console.log(JSON.stringify(result));
