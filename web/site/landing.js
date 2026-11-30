// The landing page: the character parade (art and layout from
// landing/cast.json, written by tools/site_landing.py at deploy) and the
// montage: its village tabs, and playing it while it's on screen.
(function () {
  'use strict';
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  // --- the montage ----------------------------------------------------------------
  // Without JavaScript, or with motion turned off, it waits with its controls
  // showing; otherwise it plays, muted and looping, only while it's on screen
  // (so it isn't downloaded until someone scrolls to it).
  var video = document.getElementById('film-video');
  var films = {
    winter: { label: video ? video.getAttribute('aria-label') : '',
              cap: document.getElementById('film-cap') ? document.getElementById('film-cap').textContent : '' },
    summer: { label: 'Clips from the summer village gift: the title card, the dog waking Jordan up, a memory card at the fountain, the bridge over the stream, and a sleeping dragon.',
              cap: 'The summer village: a wake-up call, a memory at the fountain, and a dragon fast asleep.' }
  };
  var inView = false;
  function play() {
    if (!video || reduce || !inView) return;
    var p = video.play();
    // a browser can still refuse (low-power mode, say): then show the controls.
    // (A play cut short by pause() or a new src fails too, harmlessly.)
    if (p && p.catch) p.catch(function (e) { if (e && e.name === 'NotAllowedError') video.controls = true; });
  }
  if (video && !reduce) {
    video.controls = false;
    if ('IntersectionObserver' in window) {
      new IntersectionObserver(function (entries) {
        inView = entries[0].isIntersecting;
        if (inView) play(); else video.pause();
      }, { threshold: 0.25 }).observe(video);
    } else {
      inView = true;
      play();
    }
  }
  var tabs = document.querySelectorAll('[data-film]');
  for (var i = 0; i < tabs.length; i++) {
    tabs[i].addEventListener('click', function () {
      var which = this.getAttribute('data-film');
      for (var j = 0; j < tabs.length; j++) tabs[j].setAttribute('aria-selected', tabs[j] === this ? 'true' : 'false');
      if (video) {
        video.poster = '/media/still-' + which + '.png';
        video.src = '/media/montage-' + which + '.mp4';
        video.setAttribute('aria-label', films[which].label);
        play();
      }
      document.getElementById('film-cap').textContent = films[which].cap;
      document.getElementById('film').setAttribute('aria-labelledby', this.id);
    });
  }

  // --- the parade ---------------------------------------------------------------
  var band = document.getElementById('parade');
  if (!band || !window.fetch) return;
  // art pixels above the lawn, for tall props to stand up into: at least this
  // many, and more if the tallest prop or walker needs it (see fitSky)
  var MIN_SKY = 44, sky = MIN_SKY;
  var info, scale = 0, walkers = [], props = [], ground, visible = true, start = 0;

  // how far below the top of the lawn feet go: back-row props stand on the far
  // lawn, front-row ones on the near lawn, walkers on the path
  function propFoot(row) { return row === 'back' ? info.ground.tile - 2 : 3 * info.ground.tile - 2; }
  function walkFoot() { return info.ground.tile + 13; }

  // a sprite whose top would poke out above the band gets clipped, so the sky
  // grows to fit the tallest one
  function fitSky() {
    sky = MIN_SKY;
    props.forEach(function (p) { sky = Math.max(sky, p.h - propFoot(p.row)); });
    walkers.forEach(function (w) { sky = Math.max(sky, w.h - walkFoot()); });
  }

  function sprite(src, w, h, frames) {
    var el = document.createElement('div');
    el.className = 'sprite px';
    el.style.backgroundImage = 'url("/landing/' + src + '")';
    el._w = w; el._h = h; el._frames = frames;
    band.appendChild(el);
    return el;
  }

  function size(el) {
    el.style.width = el._w * scale + 'px';
    el.style.height = el._h * scale + 'px';
    el.style.backgroundSize = el._w * el._frames * scale + 'px ' + el._h * scale + 'px';
  }

  function frame(el, n) {
    if (el._frame === n) return;
    el._frame = n;
    el.style.backgroundPosition = -n * el._w * scale + 'px 0';
  }

  function layout() {
    var s = window.innerWidth < 560 ? 2 : window.innerWidth < 1100 ? 3 : 4;
    if (s === scale) return;
    scale = s;
    var g = info.ground;
    band.style.height = (sky + g.h) * scale + 'px';
    ground.style.height = g.h * scale + 'px';
    ground.style.backgroundSize = g.w * scale + 'px ' + g.h * scale + 'px';
    var width = band.clientWidth / scale;
    props.forEach(function (p) {
      size(p.el);
      var foot = sky + propFoot(p.row);
      var x = Math.round(p.at * width - p.w / 2);
      p.el.style.transform = 'translate(' + x * scale + 'px,' + (foot - p.h) * scale + 'px)';
      p.el.style.zIndex = p.row === 'back' ? 1 : 3;
      frame(p.el, 0);
    });
    walkers.forEach(function (w) { size(w.el); frame(w.el, 0); });
    if (reduce) place(0);
  }

  // where everyone is at time t (seconds): they walk right in a line, leave on
  // the right and come back in on the left
  function place(t) {
    var width = band.clientWidth / scale, walk = info.walk;
    var spacing = 22, length = walk.slots * spacing;
    var loop = Math.max(width, length) + 60;
    walkers.forEach(function (w) {
      var x;
      if (reduce) {
        x = (width - length) / 2 + w.slot * spacing;   // standing in a line, centred
      } else {
        x = ((t * walk.speed - w.slot * spacing) % loop + loop) % loop - 40;
        frame(w.el, Math.floor(t * walk.fps + w.slot * 1.7) % w.frames);
      }
      var foot = sky + walkFoot();
      w.el.style.transform = 'translate(' + Math.round(x) * scale + 'px,' + (foot - w.h) * scale + 'px)';
    });
  }

  function tick(now) {
    if (!start) start = now;
    var t = (now - start) / 1000;
    if (visible) {
      place(t);
      props.forEach(function (p) { if (p.frames > 1) frame(p.el, Math.floor(t * p.fps) % p.frames); });
    }
    requestAnimationFrame(tick);
  }

  fetch('/landing/cast.json').then(function (r) { return r.json(); }).then(function (data) {
    info = data;
    ground = document.createElement('div');
    ground.className = 'ground px';
    ground.style.backgroundImage = 'url("/landing/' + info.ground.img + '")';
    band.appendChild(ground);
    info.props.forEach(function (p) {
      props.push({ el: sprite(p.img, p.w, p.h, p.frames), w: p.w, h: p.h, at: p.at, row: p.row, frames: p.frames, fps: p.fps });
    });
    info.cast.forEach(function (c) {
      var el = sprite(c.img, c.w, c.h, c.frames);
      el.style.zIndex = 2;
      walkers.push({ el: el, w: c.w, h: c.h, frames: c.frames, slot: c.slot });
    });
    fitSky();
    layout();
    window.addEventListener('resize', function () { scale = 0; layout(); if (reduce) place(0); });
    if (reduce) return;
    if ('IntersectionObserver' in window) {
      new IntersectionObserver(function (entries) { visible = entries[0].isIntersecting; }).observe(band);
    }
    requestAnimationFrame(tick);
  }).catch(function () { band.style.display = 'none'; });
})();
