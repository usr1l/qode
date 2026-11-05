// Use bounded connection establishment without a response-body/prefill deadline.
import { createRequire } from 'node:module';
const require = createRequire(process.env.QODE_DSH_PACKAGE);
const { Agent, setGlobalDispatcher } = require('undici');
setGlobalDispatcher(new Agent({ connect: { timeout: 10000 }, headersTimeout: 0, bodyTimeout: 0 }));
