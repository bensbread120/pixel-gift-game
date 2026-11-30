// Plays a built gift on autopilot in headless Chrome and saves a screenshot
// every so often, for tools/make_timelapse.py (which runs this):
//
//   node tools/capture_frames.mjs <page url> <out folder> [every ms] [max seconds]
//
// Stops when the picture hasn't changed for 15 seconds (the end screen) or
// after max seconds. Needs Chrome (CHROME=<path to chrome.exe> to pick one).
import { spawn } from 'node:child_process';
import { mkdirSync, writeFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const [url, out, everyArg, maxArg] = process.argv.slice(2);
if (!url || !out) {
  console.error('usage: node tools/capture_frames.mjs <page url> <out folder> [every ms] [max seconds]');
  process.exit(2);
}
const every = +everyArg || 500;
const maxSeconds = +maxArg || 480;
const chromePath = process.env.CHROME || 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const port = 9300 + Math.floor(Math.random() * 500);
mkdirSync(out, { recursive: true });

const chrome = spawn(chromePath, ['--headless=new', '--no-first-run', '--mute-audio',
  '--enable-unsafe-swiftshader', '--use-angle=swiftshader', '--allow-file-access-from-files',
  `--remote-debugging-port=${port}`, `--user-data-dir=${join(tmpdir(), 'pixel-gift-capture-' + port)}`,
  '--window-size=960,640', 'about:blank']);
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, id = 0;
const pending = new Map();
function send(method, params = {}) {
  const i = ++id;
  ws.send(JSON.stringify({ id: i, method, params }));
  return new Promise(r => pending.set(i, r));
}

try {
  let target;
  for (let t = 0; t < 60 && !target; t++) {
    await sleep(250);
    try { target = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find(x => x.type === 'page'); } catch {}
  }
  if (!target) throw new Error('Chrome did not start');
  ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise(r => ws.onopen = r);
  ws.onmessage = ev => {
    const m = JSON.parse(ev.data);
    if (m.id && pending.has(m.id)) { pending.get(m.id)(m.error ? { error: m.error } : m.result); pending.delete(m.id); }
    if (m.method === 'Runtime.exceptionThrown') console.error('page error:', m.params.exceptionDetails.exception?.description?.slice(0, 200));
  };
  await send('Runtime.enable');
  await send('Page.enable');
  await send('Emulation.setDeviceMetricsOverride', { width: 960, height: 640, deviceScaleFactor: 1, mobile: false });
  await send('Page.navigate', { url });
  await sleep(1500);   // let the page load before the first picture
  const start = Date.now();
  let n = 0, lastHash = '', sameSince = Date.now();
  while (Date.now() - start < maxSeconds * 1000) {
    const due = start + n * every;
    await sleep(Math.max(0, due - Date.now()));
    const shot = await send('Page.captureScreenshot', { format: 'png' });
    if (!shot || shot.error) { n++; continue; }   // a missed picture: carry on with the next
    const buf = Buffer.from(shot.data, 'base64');
    const hash = createHash('sha1').update(buf).digest('hex');
    if (hash !== lastHash) { lastHash = hash; sameSince = Date.now(); }
    n++;
    writeFileSync(join(out, `f${String(n).padStart(5, '0')}.png`), buf);
    if (n % 60 === 0) console.log(`  ${n} frames, ${Math.round((Date.now() - start) / 1000)} s`);
    if (Date.now() - sameSince > 15000 && n > 40) break;
  }
  console.log(`captured ${n} frames in ${Math.round((Date.now() - start) / 1000)} s`);
} finally {
  chrome.kill();
}
process.exit(0);
