// Serves each gift from R2 (a Cloudflare Pages Function), so publishing or
// removing one gift never touches the others or the rest of the site.
//
//   GET /g/<slug>/   the gift's page: gifts/<slug>.html in the GIFTS bucket
//
// gift.py publish uploads a gift through the admin side of the order function
// (functions/api/[[route]].js), with its online_until date as metadata; after
// that date the page answers 410 instead. Each gift page is encrypted with its
// password, so the bucket only ever holds ciphertext.

const SLUG = /^[a-z0-9]{6,32}$/;

const HEADERS = {
  'X-Robots-Tag': 'noindex',
  'Referrer-Policy': 'no-referrer',
  'Cache-Control': 'no-cache',
};

function page(status, title, text) {
  const html = `<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>${title}</title>
<style>:root{--paper:#fff8ec;--ink:#2b1d2a;--muted:#6f6170;--accent:#d4507a}
@media (prefers-color-scheme:dark){:root{--paper:#141419;--ink:#eeeaf0;--muted:#a49cab;--accent:#e86a8e}}
body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;padding:0 16px;
background:var(--paper);color:var(--ink);font:16px/1.5 system-ui,sans-serif;text-align:center}
h1{font-size:22px;margin:0 0 8px}p{color:var(--muted);margin:0 0 8px;max-width:420px}a{color:var(--accent)}</style>
</head><body><main><h1>${title}</h1><p>${text}</p><p><a href="/">Pixel gift games</a></p></main></body></html>`;
  return new Response(html, { status, headers: { ...HEADERS, 'Content-Type': 'text/html; charset=utf-8' } });
}

export async function onRequest({ request, env, params }) {
  if (request.method !== 'GET' && request.method !== 'HEAD') return new Response('Method not allowed', { status: 405 });
  const parts = params.path || [];
  const slug = parts[0] || '';
  if (!SLUG.test(slug) || parts.length > 2 || (parts.length === 2 && parts[1] !== 'index.html' && parts[1] !== ''))
    return page(404, 'Nothing here', 'Check the link on your card, or scan its QR code again.');
  const url = new URL(request.url);
  if (!url.pathname.endsWith('/') && parts.length === 1)
    return Response.redirect(`${url.origin}/g/${slug}/${url.search}`, 301);
  if (!env.GIFTS) return page(500, 'Not set up', 'The gift store (GIFTS) isn\'t set up yet.');

  const head = await env.GIFTS.head(`gifts/${slug}.html`);
  if (!head) return page(404, 'This gift isn\'t here', 'Check the link on your card, or scan its QR code again. If it still doesn\'t open, message the shop on Etsy.');
  const until = head.customMetadata?.online_until;
  if (until && until < new Date().toISOString().slice(0, 10))
    return page(410, 'This gift\'s time online is up', 'The copy you were sent to keep still works: open it from your downloads.');

  const etag = head.httpEtag;
  if (request.headers.get('If-None-Match') === etag)
    return new Response(null, { status: 304, headers: { ...HEADERS, ETag: etag } });
  const headers = { ...HEADERS, 'Content-Type': 'text/html; charset=utf-8', ETag: etag };
  if (request.method === 'HEAD') return new Response(null, { headers: { ...headers, 'Content-Length': String(head.size) } });
  const obj = await env.GIFTS.get(`gifts/${slug}.html`);
  if (!obj) return page(404, 'This gift isn\'t here', 'Check the link on your card, or scan its QR code again.');
  return new Response(obj.body, { headers });
}
