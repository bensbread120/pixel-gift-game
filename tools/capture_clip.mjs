// Records a stretch of a built gift at real speed, frame by frame, for
// tools/make_montage.py (which runs this):
//
//   node tools/capture_clip.mjs <page url> <out folder> --length <s>
//        [--skip <s>] [--fps 60] [--size 1536x1152] [--every 1] [--manual-at <s>] [--tap <s> ...]
//
// The page runs on a stand-in clock: requestAnimationFrame and
// performance.now are replaced before the game loads, and each frame is
// stepped by hand, exactly 1/fps seconds of game time apart, with a screenshot
// after it. So the clip is smooth however slowly Chrome draws, and the same
// every time (the game's timers and the autopilot only follow its clock).
//
//   --skip       seconds of game time played first, without pictures
//   --every      a picture every so many frames instead of every frame (for
//                looking over a whole play-through; the game still steps at --fps)
//   --manual-at  seconds of game time (counted like --skip) at which the
//                autopilot is switched off, with the game's debug keys (1, F,
//                1), so the line or memory card on screen then stays up
//   --tap        seconds of game time (counted like --skip) at which to press
//                Space, to move the story on by hand once the autopilot is off;
//                give it once for each press
//
// Writes f00001.png, f00002.png, ... to the out folder. Needs Chrome
// (CHROME=<path to chrome.exe> to pick one).
import { spawn } from 'node:child_process';
import { mkdirSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { parseArgs } from 'node:util';

const usage = 'usage: node tools/capture_clip.mjs <page url> <out folder> --length <s> [--skip <s>] [--fps 60] [--size 1536x1152] [--every 1] [--manual-at <s>] [--tap <s> ...]';
let opts;
try {
  opts = parseArgs({
    allowPositionals: true,
    options: {
      length: { type: 'string' }, skip: { type: 'string', default: '0' }, fps: { type: 'string', default: '60' },
      size: { type: 'string', default: '1536x1152' }, every: { type: 'string', default: '1' }, 'manual-at': { type: 'string' },
      tap: { type: 'string', multiple: true, default: [] },
    },
  });
} catch (e) {
  console.error(e.message + '\n' + usage);
  process.exit(2);
}
const [url, out] = opts.positionals;
if (!url || !out || opts.values.length === undefined) {
  console.error(usage);
  process.exit(2);
}
const fps = +opts.values.fps;
const [width, height] = opts.values.size.split('x').map(Number);
const every = Math.max(1, +opts.values.every);
const skipFrames = Math.round(+opts.values.skip * fps);
const frames = Math.round(+opts.values.length * fps);
// what to do before stepping a frame, by frame number
const events = new Map();
const at = (s, what) => { const f = Math.round(+s * fps); events.set(f, [...(events.get(f) || []), what]); };
if (opts.values['manual-at'] !== undefined) at(opts.values['manual-at'], 'manual');
for (const s of opts.values.tap) at(s, 'tap');
const chromePath = process.env.CHROME || 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const port = 9300 + Math.floor(Math.random() * 500);
mkdirSync(out, { recursive: true });

// Runs in the page before any of its own scripts. Until the clip starts, time
// runs as normal (loading may wait on it) but no frame is drawn; from then on
// time only moves when a frame is stepped. Each read of the clock in between
// adds a hair, so anything that waits for the clock to move still finishes.
const CLOCK = `(() => {
  const real = performance.now.bind(performance), realDate = Date.now;
  let held = false, now = 0, reads = 0, dateBase = 0, queue = [], next = 0;
  performance.now = () => held ? now + (reads++) * 1e-4 : real();
  Date.now = () => held ? dateBase + now + (reads++) * 1e-4 : realDate();
  window.requestAnimationFrame = cb => { queue.push([++next, cb]); return next; };
  window.cancelAnimationFrame = id => { queue = queue.filter(q => q[0] !== id); };
  window.__clip = {
    waiting: () => queue.length,
    step: (n, ms) => {
      if (!held) { held = true; now = real(); dateBase = realDate() - now; }
      for (let i = 0; i < n; i++) {
        now += ms; reads = 0;
        const due = queue; queue = [];
        for (const [, cb] of due) cb(now);
      }
      return queue.length;
    },
  };
})();`;

const chrome = spawn(chromePath, ['--headless=new', '--no-first-run', '--mute-audio',
  '--enable-unsafe-swiftshader', '--use-angle=swiftshader', '--allow-file-access-from-files',
  `--remote-debugging-port=${port}`, `--user-data-dir=${join(tmpdir(), 'pixel-gift-clip-' + port)}`,
  `--window-size=${width},${height}`, 'about:blank']);
const sleep = ms => new Promise(r => setTimeout(r, ms));
let ws, id = 0;
const pending = new Map();
function send(method, params = {}) {
  const i = ++id;
  ws.send(JSON.stringify({ id: i, method, params }));
  return new Promise(r => pending.set(i, r));
}
async function evaluate(expression) {
  const r = await send('Runtime.evaluate', { expression, returnByValue: true });
  if (r.error || r.exceptionDetails) throw new Error('in the page: ' + JSON.stringify(r.error || r.exceptionDetails).slice(0, 300));
  return r.result.value;
}
async function press(key, code, vk) {
  for (const type of ['keyDown', 'keyUp'])
    await send('Input.dispatchKeyEvent', { type, key, code, windowsVirtualKeyCode: vk, nativeVirtualKeyCode: vk });
}

let code = 0;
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
  await send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: false });
  await send('Emulation.setFocusEmulationEnabled', { enabled: true });
  await send('Page.addScriptToEvaluateOnNewDocument', { source: CLOCK });
  await send('Page.navigate', { url });

  // the game is running once its main loop has asked for a frame
  let ready = false;
  for (let t = 0; t < 240 && !ready; t++) {
    await sleep(250);
    try { ready = await evaluate('window.__clip ? window.__clip.waiting() : 0') > 0; } catch {}
  }
  if (!ready) throw new Error('the game did not start within a minute');

  // step frame by frame: in big strides while skipping, stopping at each
  // event and each picture
  const ms = 1000 / fps, end = skipFrames + frames;
  const due = [...events.keys()].sort((a, b) => a - b);
  let f = 0, n = 0;
  while (f < end) {
    for (const what of events.get(f) || []) {
      if (what === 'manual') {
        await press('1', 'Digit1', 49);
        await press('f', 'KeyF', 70);
        await press('1', 'Digit1', 49);
      } else {
        await press(' ', 'Space', 32);
      }
    }
    let stride = f < skipFrames ? Math.min(60, skipFrames - f) : every - ((f - skipFrames) % every);
    const nextEvent = due.find(e => e > f);
    if (nextEvent !== undefined) stride = Math.min(stride, nextEvent - f);
    stride = Math.min(stride, end - f);
    await evaluate(`__clip.step(${stride}, ${ms})`);
    f += stride;
    if (f > skipFrames && (f - skipFrames) % every === 0) {
      const shot = await send('Page.captureScreenshot', { format: 'png' });
      if (!shot || shot.error) throw new Error('screenshot failed: ' + JSON.stringify(shot && shot.error));
      writeFileSync(join(out, `f${String(++n).padStart(5, '0')}.png`), Buffer.from(shot.data, 'base64'));
    }
  }
  console.log(`captured ${n} pictures (${opts.values.length} s at ${fps} fps${every > 1 ? ', one every ' + every + ' frames' : ''}, after ${opts.values.skip} s)`);
} catch (e) {
  console.error(e.message);
  code = 1;
} finally {
  chrome.kill();
}
process.exit(code);
