#!/usr/bin/env node
// Headless page capture and scripted checks with no install: the Edge or Chrome
// already on the machine, driven over the DevTools protocol from Node 22+.
//
//   node scripts/web_capture.mjs <url-or-file> --out shot.png
//   node scripts/web_capture.mjs index.html --eval "game.tick(600); game.score" --out end.png --json
//   node scripts/web_capture.mjs --selftest
//
// Safe by construction, because a wrong attach drives someone else's window:
// - the browser is started here with --remote-debugging-port=0 and a fresh
//   profile folder, so it never shares a port with an app that already
//   listens on one (Electron apps often do);
// - the port is read from that profile's DevToolsActivePort file, and the
//   endpoint must report the same browser id before anything is attached;
// - only a tab this run created is touched, and it is never brought to front.
//
// Every protocol call has its own timeout, so a page that stops answering
// ends the run with a message instead of hanging it.

import { spawn, spawnSync } from 'node:child_process';
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const USAGE = `usage: web_capture.mjs <url-or-file> [options]
  --out <file.png>      save a screenshot
  --width <px>          viewport width (default 1920)
  --height <px>         viewport height (default 1080)
  --scale <n>           device scale factor (default 1)
  --full-page           capture the whole document, not only the viewport
  --eval <js>           evaluate in the page after load (repeatable, in order)
  --eval-file <file>    the same, from a file (repeatable)
  --wait-ms <n>         settle time after load and after the evals (default 300)
  --timeout <s>         limit for each step (default 30)
  --browser <path>      browser executable (default: installed Edge or Chrome)
  --fail-on-error       exit 2 when the page logged an error or threw
  --json                print one JSON object instead of text
  --selftest            capture a generated page and check the result`;

function fail(message, code = 1) {
  const error = new Error(message);
  error.exitCode = code;
  throw error;
}

function parseArgs(argv) {
  const opts = { width: 1920, height: 1080, scale: 1, waitMs: 300, timeout: 30, evals: [] };
  const value = (i, name) => (i < argv.length ? argv[i] : fail(`${name} needs a value\n${USAGE}`));
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--out') opts.out = value(++i, a);
    else if (a === '--width') opts.width = Number(value(++i, a));
    else if (a === '--height') opts.height = Number(value(++i, a));
    else if (a === '--scale') opts.scale = Number(value(++i, a));
    else if (a === '--full-page') opts.fullPage = true;
    else if (a === '--eval') opts.evals.push(value(++i, a));
    else if (a === '--eval-file') opts.evals.push(readFileSync(value(++i, a), 'utf8'));
    else if (a === '--wait-ms') opts.waitMs = Number(value(++i, a));
    else if (a === '--timeout') opts.timeout = Number(value(++i, a));
    else if (a === '--browser') opts.browser = value(++i, a);
    else if (a === '--fail-on-error') opts.failOnError = true;
    else if (a === '--json') opts.json = true;
    else if (a === '--selftest') opts.selftest = true;
    else if (a === '--help' || a === '-h') opts.help = true;
    else if (a.startsWith('--')) fail(`unknown option ${a}\n${USAGE}`);
    else if (!opts.target) opts.target = a;
    else fail(`unexpected argument ${a}\n${USAGE}`);
  }
  for (const key of ['width', 'height', 'scale', 'waitMs', 'timeout']) {
    if (!Number.isFinite(opts[key]) || opts[key] < 0) fail(`--${key} must be a number`);
  }
  return opts;
}

export function findBrowser(explicit) {
  const env = process.env;
  const candidates = [explicit, env.UABS_BROWSER];
  if (process.platform === 'win32') {
    for (const root of [env['ProgramFiles(x86)'], env.ProgramFiles, env.LOCALAPPDATA]) {
      if (!root) continue;
      candidates.push(join(root, 'Microsoft', 'Edge', 'Application', 'msedge.exe'));
      candidates.push(join(root, 'Google', 'Chrome', 'Application', 'chrome.exe'));
    }
  } else if (process.platform === 'darwin') {
    candidates.push('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
      '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
      '/Applications/Chromium.app/Contents/MacOS/Chromium');
  } else {
    for (const name of ['google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser', 'microsoft-edge']) {
      const found = spawnSync('which', [name], { encoding: 'utf8' });
      if (found.status === 0 && found.stdout.trim()) candidates.push(found.stdout.trim());
    }
  }
  return candidates.find((p) => p && existsSync(p)) || null;
}

const sleep = (ms) => new Promise((done) => setTimeout(done, ms));

function limit(promise, seconds, what) {
  let timer;
  const expired = new Promise((_, reject) => {
    timer = setTimeout(() => reject(new Error(`${what} did not answer within ${seconds} s`)), seconds * 1000);
  });
  return Promise.race([promise, expired]).finally(() => clearTimeout(timer));
}

function removeFolder(folder) {
  for (let attempt = 0; attempt < 10; attempt++) {
    try { rmSync(folder, { recursive: true, force: true }); } catch { /* still locked by the closing browser */ }
    if (!existsSync(folder)) return true;
    spawnSync(process.execPath, ['-e', 'setTimeout(() => {}, 300)']);
  }
  return false;
}

function browserProcess(child, profile, graceSeconds = 5) {
  let processError;
  child.on('error', (error) => { processError = error; });
  // The child emits close after an exit or spawn error. Register before any
  // asynchronous startup work so the browser can also exit during setup.
  const closed = new Promise((done) => {
    child.once('close', (code, signal) => done({ code, signal }));
  });
  const wait = (seconds) => limit(closed, seconds, 'browser process exit').catch(() => null);

  return {
    error: () => processError,
    async stop(requestClose, closeSocket) {
      requestClose();
      let exit = await wait(graceSeconds);
      let forced = false;
      closeSocket();
      if (!exit && child.pid !== undefined && child.exitCode === null && child.signalCode === null) {
        // Target only the ChildProcess we started. Sending a kill signal is
        // not evidence the process has stopped.
        try { forced = child.kill('SIGKILL'); } catch (error) { processError = error; }
      }
      exit ??= await wait(5);
      if (!exit) child.unref();
      const exited = exit !== null && child.pid !== undefined;
      const profileRemoved = exit !== null && removeFolder(profile);
      const error = processError?.message ?? (!exit ? 'timed out waiting for browser process exit'
        : !profileRemoved ? 'could not remove the private browser profile' : null);
      return { exited, profileRemoved, forced, code: exit?.code ?? null, signal: exit?.signal ?? null, error };
    },
  };
}

/** Start a private headless browser and return a session bound to one new tab. */
export async function openPage(opts) {
  if (typeof WebSocket !== 'function') fail('this tool needs Node 22 or newer (global WebSocket)');
  const browserPath = findBrowser(opts.browser);
  if (!browserPath) fail('no Edge or Chrome found; pass --browser <path> or set UABS_BROWSER');
  const profile = mkdtempSync(join(tmpdir(), 'uabs-web-capture-'));
  const child = spawn(browserPath, [
    '--headless=new', '--remote-debugging-port=0', `--user-data-dir=${profile}`,
    '--no-first-run', '--no-default-browser-check', '--disable-extensions', '--hide-scrollbars',
    '--mute-audio', `--window-size=${opts.width},${opts.height}`, 'about:blank',
  ], { stdio: 'ignore', windowsHide: true });
  const browser = browserProcess(child, profile);
  let ws = null;
  let closing;
  const close = () => closing ??= browser.stop(
    () => {
      // Browser.close is a browser-level command. The socket can disappear
      // before a reply, so use the process exit as the shutdown receipt.
      if (ws?.readyState === WebSocket.OPEN) send('Browser.close', {}, null).catch(() => {});
    },
    () => { try { ws?.close(); } catch { /* already closed */ } },
  );

  let nextId = 0;
  let sessionId;
  const pending = new Map();
  const listeners = new Set();
  function send(method, params = {}, session = sessionId) {
    const id = ++nextId;
    const message = { id, method, params };
    if (session) message.sessionId = session;
    return new Promise((resolveCall, rejectCall) => {
      pending.set(id, { resolveCall, rejectCall, method });
      ws.send(JSON.stringify(message));
    });
  }
  const call = (method, params, seconds = opts.timeout) => limit(send(method, params), seconds, method);

  try {
    // The profile is new, so this file can only describe the browser started above.
    const portFile = join(profile, 'DevToolsActivePort');
    let port = 0;
    let browserId = '';
    for (let i = 0; i < 150 && !port; i++) {
      if (browser.error()) throw browser.error();
      if (child.exitCode !== null || child.signalCode !== null) {
        fail(`the browser exited at start (${child.signalCode || `code ${child.exitCode}`})`);
      }
      if (existsSync(portFile)) {
        const lines = readFileSync(portFile, 'utf8').split(/\r?\n/);
        if (lines.length >= 2 && Number(lines[0]) > 0 && lines[1].trim()) {
          port = Number(lines[0]);
          browserId = lines[1].trim();
        }
      }
      if (!port) await sleep(100);
    }
    if (!port) fail('the browser did not publish a DevTools port within 15 s');
    const version = await limit(fetch(`http://127.0.0.1:${port}/json/version`).then((r) => r.json()), 10, 'DevTools endpoint');
    const endpoint = String(version.webSocketDebuggerUrl || '');
    if (!endpoint.endsWith(browserId)) {
      fail(`port ${port} answers for another browser (${endpoint}); refusing to attach`);
    }

    ws = new WebSocket(endpoint);
    await limit(new Promise((opened, refused) => {
      ws.addEventListener('open', opened, { once: true });
      ws.addEventListener('error', () => refused(new Error('DevTools socket refused the connection')), { once: true });
    }), 10, 'DevTools socket');
    ws.addEventListener('message', (event) => {
      const message = JSON.parse(typeof event.data === 'string' ? event.data : Buffer.from(event.data).toString('utf8'));
      if (message.id && pending.has(message.id)) {
        const { resolveCall, rejectCall, method } = pending.get(message.id);
        pending.delete(message.id);
        if (message.error) rejectCall(new Error(`${method}: ${message.error.message}`));
        else resolveCall(message.result);
      } else if (message.method) {
        for (const listener of listeners) listener(message);
      }
    });

    const { targetId } = await limit(send('Target.createTarget', { url: 'about:blank' }, null), opts.timeout, 'Target.createTarget');
    ({ sessionId } = await limit(send('Target.attachToTarget', { targetId, flatten: true }, null), opts.timeout, 'Target.attachToTarget'));
    const errors = [];
    listeners.add((message) => {
      if (message.sessionId !== sessionId) return;
      if (message.method === 'Runtime.exceptionThrown') {
        const detail = message.params.exceptionDetails;
        errors.push(String(detail.exception?.description || detail.text).split('\n')[0]);
      } else if (message.method === 'Runtime.consoleAPICalled' && message.params.type === 'error') {
        errors.push(message.params.args.map((a) => a.value ?? a.description ?? '').join(' '));
      } else if (message.method === 'Log.entryAdded' && message.params.entry.level === 'error') {
        errors.push(`${message.params.entry.text} ${message.params.entry.url || ''}`.trim());
      }
    });
    const waitFor = (method, seconds) => limit(new Promise((seen) => {
      const listener = (message) => {
        if (message.sessionId === sessionId && message.method === method) { listeners.delete(listener); seen(message.params); }
      };
      listeners.add(listener);
    }), seconds, method);
    await call('Page.enable');
    await call('Runtime.enable');
    await call('Log.enable');
    await call('Emulation.setDeviceMetricsOverride', {
      width: opts.width, height: opts.height, deviceScaleFactor: opts.scale, mobile: false,
    });
    return { call, waitFor, errors, close, port, browserPath, pid: child.pid, profile };
  } catch (error) {
    await close();
    throw error;
  }
}

export async function capture(opts) {
  const started = Date.now();
  const url = existsSync(opts.target) ? pathToFileURL(resolve(opts.target)).href : opts.target;
  const page = await openPage(opts);
  const result = { ok: false, url, port: page.port, results: [], errors: page.errors };
  try {
    const loaded = page.waitFor('Page.loadEventFired', opts.timeout);
    const nav = await page.call('Page.navigate', { url });
    if (nav.errorText) fail(`could not open ${url}: ${nav.errorText}`);
    await loaded;
    await sleep(opts.waitMs);
    for (const expression of opts.evals) {
      const answer = await page.call('Runtime.evaluate', {
        expression, awaitPromise: true, returnByValue: true, userGesture: true,
      });
      if (answer.exceptionDetails) {
        const detail = answer.exceptionDetails;
        fail(`--eval threw: ${String(detail.exception?.description || detail.text).split('\n')[0]}`);
      }
      result.results.push(answer.result.value ?? null);
    }
    if (opts.evals.length) await sleep(opts.waitMs);
    result.title = (await page.call('Runtime.evaluate', { expression: 'document.title', returnByValue: true })).result.value;
    if (opts.out) {
      const shot = { format: 'png' };
      if (opts.fullPage) {
        const { cssContentSize } = await page.call('Page.getLayoutMetrics');
        shot.captureBeyondViewport = true;
        shot.clip = { x: 0, y: 0, width: Math.ceil(cssContentSize.width), height: Math.ceil(cssContentSize.height), scale: 1 };
      }
      const { data } = await page.call('Page.captureScreenshot', shot);
      const bytes = Buffer.from(data, 'base64');
      writeFileSync(opts.out, bytes);
      result.out = resolve(opts.out);
      result.width = bytes.readUInt32BE(16);
      result.height = bytes.readUInt32BE(20);
    }
  } finally {
    result.closed = await page.close();
    result.seconds = Math.round((Date.now() - started) / 100) / 10;
  }
  result.ok = result.closed.exited && result.closed.profileRemoved;
  return result;
}

async function selftest() {
  if (typeof WebSocket !== 'function') { console.log('WEB CAPTURE SELFTEST: SKIP (needs Node 22 or newer)'); return 0; }
  if (!findBrowser()) { console.log('WEB CAPTURE SELFTEST: SKIP (no Edge or Chrome on this machine)'); return 0; }
  const folder = mkdtempSync(join(tmpdir(), 'uabs-web-capture-test-'));
  try {
    const html = join(folder, 'page.html');
    const out = join(folder, 'shot.png');
    writeFileSync(html, '<!doctype html><title>capture check</title><body style="margin:0;background:#103050">'
      + '<canvas id="c" width="320" height="200"></canvas><div style="height:1500px"></div><script>'
      + 'const g=document.getElementById("c").getContext("2d");g.fillStyle="#f0c020";g.fillRect(10,10,300,180);'
      + 'window.state={ticks:0};window.tick=(n)=>{state.ticks+=n;return state.ticks};console.error("expected test error");'
      + '</script>');
    const result = await capture({
      target: html, out, width: 800, height: 600, scale: 1, waitMs: 100, timeout: 30,
      // A frame callback may never fire in a headless tab after a long
      // synchronous script, so a frame wait is raced against a timer.
      evals: ['tick(5)', 'tick(7)', 'new Promise((r) => { requestAnimationFrame(() => r("frame")); setTimeout(() => r("timer"), 500); })'],
    });
    const png = readFileSync(out);
    const checks = {
      'screenshot is a PNG': png.subarray(1, 4).toString('latin1') === 'PNG',
      'viewport size': result.width === 800 && result.height === 600,
      'evals ran in order': result.results[0] === 5 && result.results[1] === 12,
      'frame wait returned': ['frame', 'timer'].includes(result.results[2]),
      'title read': result.title === 'capture check',
      'page error collected': result.errors.some((e) => e.includes('expected test error')),
      'private port': result.port > 0 && result.port !== 9222,
      'browser closed': result.closed.exited === true,
      'profile removed': result.closed.profileRemoved === true,
    };
    const full = await capture({ target: html, out, width: 800, height: 600, scale: 1, waitMs: 100, timeout: 30, evals: [], fullPage: true });
    checks['full page is taller than the viewport'] = full.height >= 1500;
    checks['full-page browser closed'] = full.closed.exited === true;
    checks['full-page profile removed'] = full.closed.profileRemoved === true;
    const forcedProfile = mkdtempSync(join(folder, 'forced-profile-'));
    const fixture = spawn(process.execPath, ['-e', 'setInterval(() => {}, 1000)'], {
      stdio: 'ignore', windowsHide: true,
    });
    const forced = await browserProcess(fixture, forcedProfile, 0).stop(() => {}, () => {});
    checks['forced shutdown observed process exit'] = forced.forced && forced.exited && forced.signal === 'SIGKILL';
    checks['forced shutdown removed profile'] = forced.profileRemoved === true;
    const failed = Object.entries(checks).filter(([, ok]) => !ok).map(([name]) => name);
    for (const [sample, shot] of [['viewport', result], ['full-page', full]]) {
      if (!shot.ok) failed.push(`${sample} shutdown ${JSON.stringify(shot.closed)}`);
    }
    if (!checks['forced shutdown observed process exit'] || !forced.profileRemoved) {
      failed.push(`forced shutdown ${JSON.stringify(forced)}`);
    }
    console.log(failed.length ? `WEB CAPTURE SELFTEST: FAIL (${failed.join('; ')})` : `WEB CAPTURE SELFTEST: PASS (${Object.keys(checks).length} checks)`);
    return failed.length ? 1 : 0;
  } finally {
    removeFolder(folder);
  }
}

async function main() {
  const opts = parseArgs(process.argv.slice(2));
  if (opts.selftest) return selftest();
  if (opts.help || !opts.target) { console.log(USAGE); return opts.help ? 0 : 1; }
  const result = await capture(opts);
  if (opts.json) console.log(JSON.stringify(result));
  else {
    console.log(`${result.title || '(no title)'}  ${result.url}`);
    result.results.forEach((value, i) => console.log(`eval ${i + 1}: ${JSON.stringify(value)}`));
    if (result.out) console.log(`screenshot ${result.width}x${result.height}: ${result.out}`);
    for (const error of result.errors) console.log(`page error: ${error}`);
    if (!result.ok) console.error(`browser shutdown: ${JSON.stringify(result.closed)}`);
  }
  if (!result.ok) return 1;
  return opts.failOnError && result.errors.length ? 2 : 0;
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  main().then((code) => { process.exitCode = code; }, (error) => {
    console.error(`web_capture: ${error.message}`);
    process.exitCode = error.exitCode || 1;
  });
}
