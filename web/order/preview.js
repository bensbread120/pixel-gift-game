// The order form's live preview: each person drawn as the buyer picks their
// looks, and everyone together outside the player's cottage at the end.
//
// The art comes from options.js (ORDER_OPTIONS.preview and .scene), which
// tools/gift.py deploy writes with tools/form_preview.py: every part of a
// person (each outfit's walk, the hair under each hat, the beard, glasses,
// hats) with each pixel's colour, or its class and step along the buyer's
// ramp. This only stacks the parts and looks the colours up, the same way
// form_preview.render() does, and deploy checks that against the game's own
// sprites, so what the buyer sees here is what the game will draw.
(function () {
  'use strict';
  var O = window.ORDER_OPTIONS || {}, P = O.preview, S = O.scene;
  var canvasOk = !!document.createElement('canvas').getContext;
  if (!P || !S || !window.atob || !canvasOk) { window.GiftPreview = null; return; }
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var DIRS = ['south', 'east', 'north', 'west'];
  var WALK_FPS = 8;   // the game's walk
  var FW = P.frame[0], FH = P.frame[1];
  var CLASSES = [['skin', 'skin'], ['hair', 'hair'], ['top', 'outfit'], ['bottom', 'trousers']];

  // --- a person, from the parts ----------------------------------------------------
  function codes(part) {
    if (!part._px) {
      var s = atob(part.px), a = new Uint8Array(s.length);
      for (var i = 0; i < s.length; i++) a[i] = s.charCodeAt(i);
      part._px = a;
    }
    return part._px;
  }
  function blit(g, W, H, part, dx, dy) {
    if (!part) return;
    var a = codes(part), hole = P.codes.hole;
    for (var y = 0; y < part.h; y++) {
      for (var x = 0; x < part.w; x++) {
        var v = a[y * part.w + x];
        if (!v) continue;
        var X = part.x + x + dx, Y = part.y + y + dy;
        if (X >= 0 && X < W && Y >= 0 && Y < H) g[Y * W + X] = v === hole ? 0 : v;
      }
    }
  }
  function rgb(hex) { var n = parseInt(hex, 16); return [n >> 16 & 255, n >> 8 & 255, n & 255]; }
  function first(table) { return table[Object.keys(table)[0]]; }

  // a look as the form names it, with anything unknown swapped for a choice that exists
  function tidy(look) {
    var out = {}, d = O.defaults && O.defaults.hero || {};
    out.clothes = P.outfits[look.clothes] ? look.clothes : (P.outfits[d.clothes] ? d.clothes : Object.keys(P.outfits)[0]);
    out.hairstyle = P.hairstyles[look.hairstyle] ? look.hairstyle : 'bald';
    var hat = false;
    out.extras = Object.keys(P.extras).filter(function (e) {
      if ((look.extras || []).indexOf(e) < 0) return false;
      if (P.extras[e].hat) { if (hat) return false; hat = true; }   // one hat at a time
      return true;
    });
    CLASSES.forEach(function (c) {
      var t = P.ramps[c[1]];
      out[c[1]] = t[look[c[1]]] ? look[c[1]] : Object.keys(t)[0];
    });
    return out;
  }

  // code -> [r, g, b] for a look
  function colours(look) {
    var pal = [], steps = P.codes.steps;
    P.colours.forEach(function (h, i) { pal[i + 1] = rgb(h); });
    pal[P.codes.blush] = rgb(P.blush[look.skin] || first(P.blush));
    CLASSES.forEach(function (c) {
      var r = P.ramps[c[1]][look[c[1]]], cols = r[0], base = r[1];
      for (var s = 1 - steps; s < steps; s++) pal[P.codes[c[0]] + s] = rgb(cols[Math.max(0, Math.min(cols.length - 1, base + s))]);
    });
    return pal;
  }

  function compose(look, d) {
    var outfit = P.outfits[look.clothes], W = outfit.size[0], H = outfit.size[1];
    var hs = P.hairstyles[look.hairstyle];
    var face = look.extras.filter(function (e) { return !P.extras[e].hat; });
    var hats = look.extras.filter(function (e) { return P.extras[e].hat; });
    return outfit[d].map(function (body) {
      var g = new Uint8Array(W * H), dx = body.head[0], dy = body.head[1];
      blit(g, W, H, body, 0, 0);
      var er = hs.erase ? hs.erase[d] : [];
      for (var i = 0; i < er.length; i += 2) {
        var X = er[i] + dx, Y = er[i + 1] + dy;
        if (X >= 0 && X < W && Y >= 0 && Y < H) g[Y * W + X] = 0;
      }
      face.forEach(function (e) { var x = P.extras[e]; blit(g, W, H, x.parts[x.by_hair ? look.hairstyle : '*'][d], dx, dy); });
      if (hs.hair) blit(g, W, H, hs.hair[hats[0] || ''][d], dx, dy);
      hats.forEach(function (e) { blit(g, W, H, P.extras[e].parts['*'][d], dx, dy); });
      return g;
    }).concat([W, H]);
  }

  // The four walk frames facing d, each FW x FH with the feet on the bottom row,
  // as canvases: what the game's sprite sheet has (people.place()).
  var cache = {}, cached = 0;
  function frames(look, d) {
    look = tidy(look);
    var key = JSON.stringify([look, d]);
    if (cache[key]) return cache[key];
    if (++cached > 400) { cache = {}; cached = 1; }
    var out;
    if (d === 'west') {
      out = frames(look, 'east').map(function (src) {
        var c = canvas(FW, FH), ctx = c.getContext('2d');
        ctx.translate(FW, 0); ctx.scale(-1, 1); ctx.drawImage(src, 0, 0);
        return c;
      });
    } else {
      var made = compose(look, d), H = made.pop(), W = made.pop(), pal = colours(look);
      var x0 = W, y0 = H, x1 = -1, y1 = -1;
      made.forEach(function (g) {
        for (var i = 0; i < g.length; i++) {
          if (!g[i]) continue;
          var x = i % W, y = (i / W) | 0;
          if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y;
        }
      });
      var ox = Math.floor((FW - (x1 - x0 + 1)) / 2), oy = FH - (y1 - y0 + 1);
      out = made.map(function (g) {
        var c = canvas(FW, FH), ctx = c.getContext('2d'), img = ctx.createImageData(FW, FH), p = img.data;
        for (var y = y0; y <= y1; y++) {
          for (var x = x0; x <= x1; x++) {
            var v = g[y * W + x];
            if (!v) continue;
            var k = ((y - y0 + oy) * FW + (x - x0 + ox)) * 4, col = pal[v];
            p[k] = col[0]; p[k + 1] = col[1]; p[k + 2] = col[2]; p[k + 3] = 255;
          }
        }
        ctx.putImageData(img, 0, 0);
        return c;
      });
    }
    cache[key] = out;
    return out;
  }

  function canvas(w, h) { var c = document.createElement('canvas'); c.width = w; c.height = h; return c; }

  // the front view standing still, cropped with a pixel round it, as a data
  // URL: for the form's picture tiles (like order_site._save)
  var stills = {};
  function still(look) {
    var key = JSON.stringify(tidy(look));
    if (stills[key]) return stills[key];
    var f = frames(look, 'south')[0], p = f.getContext('2d').getImageData(0, 0, FW, FH).data;
    var x0 = FW, y0 = FH, x1 = -1, y1 = -1;
    for (var i = 3; i < p.length; i += 4) {
      if (!p[i]) continue;
      var x = (i >> 2) % FW, y = ((i >> 2) / FW) | 0;
      if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y;
    }
    var c = canvas(x1 - x0 + 3, y1 - y0 + 3);
    c.getContext('2d').drawImage(f, x0, y0, x1 - x0 + 1, y1 - y0 + 1, 1, 1, x1 - x0 + 1, y1 - y0 + 1);
    return (stills[key] = c.toDataURL());
  }

  // --- the game's drawing -------------------------------------------------------------
  // The engine's drop shadow (sdl3-demo.cpp, drawShadow), in its game pixels
  // (two to an art pixel), onto an art-scale canvas: see-through ink rows.
  function shadow(ctx, cx, cy, rx, ry) {
    var snap = function (v) { return Math.floor(v / 2 + 0.5) * 2; };
    cx = snap(cx); cy = snap(cy);
    ctx.fillStyle = 'rgba(44, 27, 46, ' + 80 / 255 + ')';
    for (var y = -ry; y < ry; y += 2) {
      var t = (y + 1) / ry, half = Math.floor(rx * Math.sqrt(Math.max(0, 1 - t * t)) / 2) * 2;
      if (half > 0) ctx.fillRect(Math.floor((cx - half) / 2), Math.floor((cy + y) / 2), half, 1);
    }
  }
  // an actor standing at the engine's actor position (x, y: the top-left of
  // its cell), as drawActor() places it, with its shadow (actorShadow())
  var SHADOW_RX = { hero: 13, partner: 16, pet: 12 };
  function actorShadow(ctx, who, x, y) { shadow(ctx, 2 * x + S.tile + 2, 2 * y + 2 * S.tile, SHADOW_RX[who], 5); }
  function drawActor(ctx, img, w, h, x, y, at) {
    ctx.drawImage(img, x + Math.floor((S.tile - w) / 2) + (at ? at[0] : 0), y + S.tile - h + (at ? at[1] : 0));
  }

  var images = {};
  function image(src, then) {
    var im = images[src];
    if (!im) {
      im = images[src] = new Image();
      im.onload = function () { (im._wait || []).forEach(function (f) { f(); }); im._wait = null; };
      im._wait = [];
      im.src = src;
    }
    if (im.complete && im.naturalWidth) return im;
    if (im._wait && then) im._wait.push(then);
    return null;
  }

  // one animation clock for everything that moves
  var movers = [];
  function tick(now) {
    var t = now / 1000;
    movers.forEach(function (m) { if (m.visible) m.tick(t); });
    requestAnimationFrame(tick);
  }
  function animate(m, el) {
    m.visible = true;
    if ('IntersectionObserver' in window) {
      new IntersectionObserver(function (e) { m.visible = e[0].isIntersecting; }).observe(el);
    }
    movers.push(m);
    if (movers.length === 1) requestAnimationFrame(tick);
  }

  // --- a person on their own: walking on the spot, on the theme's ground -----------
  // The canvas is at art scale; the page scales it up (pixelated).
  var STAGE_W = 32, STAGE_H = 40;
  function Stage(cv, who) {
    this.cv = cv; this.ctx = cv.getContext('2d'); this.who = who;
    cv.width = STAGE_W; cv.height = STAGE_H;
    this.dir = 0; this.frame = 0; this.look = null; this.theme = null;
    animate(this, cv);
  }
  Stage.prototype.set = function (look, theme) {
    this.look = look; this.theme = theme; this.draw();
  };
  Stage.prototype.turn = function (by) { this.dir = (this.dir + by + 4) % 4; this.draw(); };
  Stage.prototype.tick = function (t) {
    var f = reduce ? 0 : Math.floor(t * WALK_FPS) % 4;
    if (f !== this.frame) { this.frame = f; this.draw(); }
  };
  Stage.prototype.draw = function () {
    if (!this.look) return;
    var self = this, ctx = this.ctx, th = S.themes[this.theme] || first(S.themes);
    var ground = image(th.ground, function () { self.draw(); });
    if (ground) { ctx.fillStyle = ctx.createPattern(ground, 'repeat'); }
    else { ctx.fillStyle = '#' + P.colours[0]; }
    ctx.fillRect(0, 0, STAGE_W, STAGE_H);
    var x = (STAGE_W - S.tile) / 2, y = STAGE_H - 4 - S.tile;
    actorShadow(ctx, this.who, x, y);
    drawActor(ctx, frames(this.look, DIRS[this.dir])[this.frame], FW, FH, x, y);
  };

  // --- everyone together: the start of the walk ------------------------------------------
  function Scene(cv) {
    this.cv = cv; this.ctx = cv.getContext('2d'); this.state = null; this.t = 0;
    animate(this, cv);
  }
  // state: {theme, hero: look, partner: look, pet: {img, at, w, h}}
  Scene.prototype.set = function (state) { this.state = state; this.fit(); };
  // as wide as the page allows, up to the whole scene, centred on the door
  // (a phone shows the middle 150 or so art pixels); the scale is a whole
  // number so the pixels stay square
  Scene.prototype.fit = function () {
    var box = this.cv.parentNode.clientWidth || S.w * 2;
    var scale = box >= 450 ? 3 : box >= 240 ? 2 : 1;
    this.w = Math.min(S.w, Math.floor(box / scale));
    this.x0 = Math.floor((S.w - this.w) / 2);
    this.cv.width = this.w; this.cv.height = S.h;
    this.cv.style.width = this.w * scale + 'px';
    this.cv.style.height = S.h * scale + 'px';
    this.draw();
  };
  Scene.prototype.tick = function (t) {
    this.t = t;
    if (!reduce && this.state && S.themes[this.state.theme] && this.state.theme === 'winter') this.draw();
  };
  Scene.prototype.draw = function () {
    var st = this.state;
    if (!st) return;
    var self = this, ctx = this.ctx, th = S.themes[st.theme] || first(S.themes), x0 = this.x0;
    var redraw = function () { self.draw(); };
    var back = image(th.back, redraw), front = image(th.front, redraw), pet = st.pet && image(st.pet.img, redraw);
    ctx.clearRect(0, 0, this.w, S.h);
    if (!back) return;
    ctx.drawImage(back, -x0, 0);
    var a = S.actors;
    ['partner', 'hero', 'pet'].forEach(function (k) { actorShadow(ctx, k, a[k][0] - x0, a[k][1]); });
    // the engine draws by how far down the screen each one's feet are
    drawActor(ctx, frames(st.partner, 'south')[0], FW, FH, a.partner[0] - x0, a.partner[1]);
    drawActor(ctx, frames(st.hero, 'south')[0], FW, FH, a.hero[0] - x0, a.hero[1]);
    if (pet) drawActor(ctx, pet, st.pet.w, st.pet.h, a.pet[0] - x0, a.pet[1], st.pet.at);
    if (front) ctx.drawImage(front, -x0, 0);
    if (st.theme === 'winter') this.snow();
  };
  // The engine's snowfall (drawSnow) at art scale: one-pixel flakes, each with
  // its own speed and sway, the nearer ones brighter; about as many to the
  // area as the game has.
  Scene.prototype.snow = function () {
    var ctx = this.ctx, W = this.w, H = S.h, t = reduce ? 0 : this.t;
    var n = Math.round(70 * W * H / (192 * 144));
    for (var i = 0; i < n; i++) {
      var h = Math.imul(i + 1, 2654435761) >>> 0;
      var speed = (14 + h % 17) / 2;
      var x0 = (h >>> 8) % W, y0 = (h >>> 16) % H;
      var sway = Math.sin(t * (0.6 + (h % 7) * 0.1) + i) * 3;
      var x = ((x0 + sway) % W + W) % W, y = ((y0 + t * speed) % H + H) % H;
      ctx.fillStyle = (h >>> 5) % 4 === 0 ? 'rgb(255, 244, 224)' : 'rgba(255, 244, 224, ' + 150 / 255 + ')';
      ctx.fillRect(Math.floor(x + 0.5), Math.floor(y + 0.5), 1, 1);
    }
  };

  window.GiftPreview = { frames: frames, still: still, Stage: Stage, Scene: Scene, dirs: DIRS };
})();
