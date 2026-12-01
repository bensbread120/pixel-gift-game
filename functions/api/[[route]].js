// The site's order function (a Cloudflare Pages Function): it keeps each
// buyer's order, encrypted in their browser by the order form, in R2, and hands
// them to tools/gift.py fetch. It never sees an order's contents: only the
// private key on the shop's PC can open them.
//
//   POST /api/order                 a buyer sends (or replaces) their order
//        { order, passphrase, turnstile, envelope }
//   POST /api/status                has this order been sent? is it locked?
//        { order, passphrase }
//   GET  /api/admin/orders          every order kept: number, when, locked   } with the
//   GET  /api/admin/orders/<n>      one order's envelope                     } admin token
//   POST /api/admin/orders/<n>/lock no more changes from the buyer           }
//   DELETE /api/admin/orders/<n>    delete the envelope, keep the lock       }
//   POST /api/admin/alert           send a test alert (ALERT_URL)            }
//   GET    /api/admin/gifts         every published gift: slug, order, until } with the
//   PUT    /api/admin/gifts/<slug>  publish (or replace) one gift's page     } admin token
//   DELETE /api/admin/gifts/<slug>  take one gift offline                    }
//
// Bindings and secrets (wrangler.toml, `wrangler pages secret put`; .dev.vars
// when running locally):
//   ORDERS            the R2 bucket for orders
//   GIFTS             the R2 bucket for published gifts (served by functions/g/)
//   ORDER_PASSPHRASE  the passphrase in the shop's Message to Buyers
//   ADMIN_TOKEN       what gift.py fetch sends (~/.pixel-gift/admin-token.txt)
//   TURNSTILE_SECRET  Cloudflare Turnstile's secret (no bot check without it)
//   ALERT_URL         where to send "an order form came in" (an ntfy.sh topic's
//                     address; no alerts without it). The alert says nothing
//                     about the order, only that one came in.
//   ALERT_TOKEN       an ntfy.sh account's access token (optional). Without one,
//                     ntfy.sh limits by IP, and Cloudflare's outgoing IPs are
//                     shared with other people's sites, so alerts can hit 429.
//
// R2 keys: orders/<order number>/submission.json (the envelope) and
// orders/<order number>/locked in ORDERS; gifts/<slug>.html in GIFTS, with the
// gift's order id and online_until date as metadata. Once a gift is delivered,
// gift.py done deletes its envelope (it holds the photos) and keeps the lock,
// so the order number can't be used to send another.

const MAX_BYTES = 20 * 1024 * 1024;   // an order with six photos is about 2 MB
const ORDER_NUMBER = /^\d{6,15}$/;
const MAX_GIFT_BYTES = 30 * 1024 * 1024;   // a gift is about 1.5 MB
const SLUG = /^[a-z0-9]{6,32}$/;
const DATE = /^\d{4}-\d{2}-\d{2}$/;

function json(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' },
  });
}

function fail(status, error) {
  return json({ error }, status);
}

// letters and digits only, lower case: "Gingerbread-Fox" and "gingerbread fox" match
function plain(s) {
  return String(s || '').toLowerCase().replace(/[^a-z0-9]/g, '');
}

function sameText(a, b) {
  const x = new TextEncoder().encode(a), y = new TextEncoder().encode(b);
  if (x.length !== y.length) return false;
  let d = 0;
  for (let i = 0; i < x.length; i++) d |= x[i] ^ y[i];
  return d === 0;
}

async function readJson(request) {
  const length = +request.headers.get('Content-Length') || 0;
  if (length > MAX_BYTES) throw new Error('too big');
  const text = await request.text();
  if (text.length > MAX_BYTES) throw new Error('too big');
  return JSON.parse(text);
}

async function botCheck(env, token, ip) {
  if (!env.TURNSTILE_SECRET) return true;   // not set up (running locally)
  const form = new FormData();
  form.append('secret', env.TURNSTILE_SECRET);
  form.append('response', token || '');
  if (ip) form.append('remoteip', ip);
  const r = await fetch('https://challenges.cloudflare.com/turnstile/v0/siteverify', { method: 'POST', body: form });
  const out = await r.json();
  return !!out.success;
}

function buyerOk(env, body) {
  if (!ORDER_NUMBER.test(String(body.order || ''))) return 'That doesn\'t look like an Etsy order number (digits only).';
  if (!env.ORDER_PASSPHRASE || !sameText(plain(body.passphrase), plain(env.ORDER_PASSPHRASE)))
    return 'The order passphrase isn\'t right. It\'s in the message Etsy showed you after you ordered.';
  return null;
}

async function status(env, n) {
  const [sub, locked] = await Promise.all([
    env.ORDERS.head(`orders/${n}/submission.json`),
    env.ORDERS.head(`orders/${n}/locked`),
  ]);
  return { submitted: !!sub, at: sub ? sub.customMetadata?.at || sub.uploaded.toISOString() : null, locked: !!locked };
}

// A phone alert that an order form came in: no names, no order number, nothing
// from the order. It never holds up or fails the buyer's send.
async function alert(env, text) {
  if (!env.ALERT_URL) return { sent: false, why: 'ALERT_URL is not set' };
  const headers = { 'Title': 'Pixel gift order', 'Tags': 'gift' };
  if (env.ALERT_TOKEN) headers['Authorization'] = `Bearer ${env.ALERT_TOKEN}`;
  let last = {};
  // a 429 (too many requests) or a server error gets two more tries, waiting
  // as long as Retry-After asks (at most 8 s), well within waitUntil's 30 s
  for (let attempt = 0; attempt < 3; attempt++) {
    try {
      const r = await fetch(env.ALERT_URL, { method: 'POST', body: text, headers });
      if (r.ok) return { sent: true, status: r.status, attempts: attempt + 1 };
      last = { sent: false, status: r.status, attempts: attempt + 1,
               why: (await r.text()).slice(0, 300), retry_after: r.headers.get('Retry-After') };
      if (r.status !== 429 && r.status < 500) break;
      const wait = Math.min(8, Math.max(1, +r.headers.get('Retry-After') || 2 * (attempt + 1)));
      if (attempt < 2) await new Promise(ok => setTimeout(ok, wait * 1000));
    } catch (e) {
      last = { sent: false, why: String(e), attempts: attempt + 1 };
    }
  }
  return last;
}

async function sendOrder(request, env, waitUntil) {
  let body;
  try { body = await readJson(request); } catch (e) { return fail(413, 'That order is too big to send.'); }
  const problem = buyerOk(env, body);
  if (problem) return fail(403, problem);
  if (!(await botCheck(env, body.turnstile, request.headers.get('CF-Connecting-IP'))))
    return fail(403, 'The "not a robot" check didn\'t pass. Please try again.');
  const e = body.envelope;
  if (!e || e.v !== 1 || typeof e.key !== 'string' || typeof e.iv !== 'string' || typeof e.data !== 'string')
    return fail(400, 'That order didn\'t arrive in one piece. Please try again.');
  const n = String(body.order);
  if (await env.ORDERS.head(`orders/${n}/locked`))
    return fail(409, 'This order is already being made, so it can\'t be changed here. Message me on Etsy if something needs fixing.');
  const had = await env.ORDERS.head(`orders/${n}/submission.json`);
  const at = new Date().toISOString();
  await env.ORDERS.put(`orders/${n}/submission.json`, JSON.stringify(e), {
    httpMetadata: { contentType: 'application/json' },
    customMetadata: { at },
  });
  waitUntil(alert(env, had ? 'An order form was changed. Run gift.py fetch.' : 'A new order form came in. Run gift.py fetch.'));
  return json({ ok: true, at });
}

async function buyerStatus(request, env) {
  let body;
  try { body = await readJson(request); } catch (e) { return fail(400, 'Bad request.'); }
  const problem = buyerOk(env, body);
  if (problem) return fail(403, problem);
  return json(await status(env, String(body.order)));
}

function adminOk(request, env) {
  const auth = request.headers.get('Authorization') || '';
  return !!env.ADMIN_TOKEN && sameText(auth, `Bearer ${env.ADMIN_TOKEN}`);
}

async function listOrders(env) {
  const out = {};
  let cursor;
  do {
    const page = await env.ORDERS.list({ prefix: 'orders/', cursor, include: ['customMetadata'] });
    for (const o of page.objects) {
      const [, n, name] = o.key.split('/');
      out[n] = out[n] || { order: n, at: null, locked: false };
      if (name === 'submission.json') out[n].at = o.customMetadata?.at || o.uploaded.toISOString();
      if (name === 'locked') out[n].locked = true;
    }
    cursor = page.truncated ? page.cursor : undefined;
  } while (cursor);
  return Object.values(out).filter(o => o.at);
}

async function listGifts(env) {
  const out = [];
  let cursor;
  do {
    const page = await env.GIFTS.list({ prefix: 'gifts/', cursor, include: ['customMetadata'] });
    for (const o of page.objects) {
      const m = /^gifts\/([a-z0-9]+)\.html$/.exec(o.key);
      if (!m) continue;
      out.push({ slug: m[1], id: o.customMetadata?.id || null, online_until: o.customMetadata?.online_until || null,
                 at: o.customMetadata?.at || o.uploaded.toISOString(), size: o.size });
    }
    cursor = page.truncated ? page.cursor : undefined;
  } while (cursor);
  return out;
}

async function putGift(request, env, slug) {
  const until = request.headers.get('X-Online-Until') || '';
  const id = (request.headers.get('X-Order-Id') || '').slice(0, 80);
  if (!DATE.test(until)) return fail(400, 'X-Online-Until must be a date (YYYY-MM-DD).');
  if ((+request.headers.get('Content-Length') || 0) > MAX_GIFT_BYTES) return fail(413, 'That gift is too big.');
  const body = await request.arrayBuffer();
  if (!body.byteLength || body.byteLength > MAX_GIFT_BYTES) return fail(413, 'That gift is empty or too big.');
  const old = await env.GIFTS.head(`gifts/${slug}.html`);
  if (old && old.customMetadata?.id && id && old.customMetadata.id !== id && request.headers.get('X-Replace') !== 'yes')
    return fail(409, `That link already belongs to ${old.customMetadata.id}.`);
  const at = new Date().toISOString();
  await env.GIFTS.put(`gifts/${slug}.html`, body, {
    httpMetadata: { contentType: 'text/html; charset=utf-8' },
    customMetadata: { id, online_until: until, at },
  });
  return json({ ok: true, slug, id, online_until: until, at, size: body.byteLength, replaced: !!old });
}

export async function onRequest({ request, env, params, waitUntil }) {
  const route = (params.route || []).join('/');
  const method = request.method;
  if (!env.ORDERS) return fail(500, 'The order store (ORDERS) isn\'t set up.');

  if (route === 'order' && method === 'POST') return sendOrder(request, env, waitUntil);
  if (route === 'status' && method === 'POST') return buyerStatus(request, env);

  if (route.startsWith('admin/')) {
    if (!adminOk(request, env)) return fail(401, 'Not allowed.');
    const parts = route.split('/');   // admin, orders, <n>, lock  /  admin, gifts, <slug>
    if (parts[1] === 'gifts') {
      if (!env.GIFTS) return fail(500, 'The gift store (GIFTS) is not set up.');
      if (parts.length === 2 && method === 'GET') return json(await listGifts(env));
      const slug = parts[2];
      if (parts.length !== 3 || !SLUG.test(slug || '')) return fail(400, 'Bad gift link.');
      if (method === 'PUT') return putGift(request, env, slug);
      if (method === 'DELETE') {
        const had = await env.GIFTS.head(`gifts/${slug}.html`);
        await env.GIFTS.delete(`gifts/${slug}.html`);
        return json({ ok: true, slug, removed: !!had });
      }
      return fail(404, 'Not found.');
    }
    if (parts[1] === 'alert' && parts.length === 2 && method === 'POST')
      return json(await alert(env, 'A test alert from gift.py alerts --test. Order alerts will look like this.'));
    if (parts[1] !== 'orders') return fail(404, 'Not found.');
    if (parts.length === 2 && method === 'GET') return json(await listOrders(env));
    const n = parts[2];
    if (!ORDER_NUMBER.test(n || '')) return fail(400, 'Bad order number.');
    if (parts.length === 3 && method === 'GET') {
      const obj = await env.ORDERS.get(`orders/${n}/submission.json`);
      if (!obj) return fail(404, 'No such order.');
      return new Response(obj.body, { headers: { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' } });
    }
    if (parts.length === 3 && method === 'DELETE') {
      // after delivery: the envelope goes (it holds the buyer's photos), the lock
      // stays, so the form still refuses a new order under this number
      const had = await env.ORDERS.head(`orders/${n}/submission.json`);
      if (!(await env.ORDERS.head(`orders/${n}/locked`)))
        await env.ORDERS.put(`orders/${n}/locked`, new Date().toISOString());
      await env.ORDERS.delete(`orders/${n}/submission.json`);
      return json({ ok: true, removed: !!had, ...(await status(env, n)) });
    }
    if (parts.length === 4 && parts[3] === 'lock' && method === 'POST') {
      await env.ORDERS.put(`orders/${n}/locked`, new Date().toISOString());
      return json({ ok: true, ...(await status(env, n)) });
    }
    return fail(404, 'Not found.');
  }
  return fail(404, 'Not found.');
}
