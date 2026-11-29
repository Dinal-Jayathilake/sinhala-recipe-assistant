/* Seek bars for audio clips, on the chef's page and the review page. See docs/visual-design.md, "Seek bar".
 *
 * Markup (ui.seek_bar, or Seek.html for answers that arrive later):
 *   <div class="seek" data-seek="KEY" data-dur="38.2"><input class="seek-in" type="range" ...>
 *     <span class="seek-t"><span data-seek-at>0:00</span><span data-seek-len>0:38</span></span></div>
 * KEY names the clip: its URL, or "qa:<id>" for an answer. Several bars may share a key (an answer in the sheet
 * and in the list); they move together.
 *
 * API: Seek.attach(audio, keyFn) wires a player; keyFn() names the clip loaded in it, or null.
 *      Seek.play = function (key) {...} is set by the page to start a clip (called when a bar is released on a
 *      clip that isn't playing, so dragging means "play from here").
 * A bar for a clip that isn't loaded remembers where it was put, and the clip starts there once it loads.
 */
(function () {
  'use strict';
  var doc = document;
  var SI = (doc.documentElement.lang || '').indexOf('si') === 0;
  var players = [];       // {media, key}
  var pending = {};       // key -> seconds to start from once the clip loads
  var dragging = {};      // key -> true while a finger or mouse holds the thumb
  var STEP = 5;           // arrow keys move 5 s

  function mmss(s) {
    s = Math.max(0, Math.floor(s || 0));
    return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0');
  }
  function words(s) {     // for screen readers: "1 min 5 s" / "විනාඩි 1 තත්පර 5"
    s = Math.max(0, Math.round(s || 0));
    var m = Math.floor(s / 60), r = s % 60;
    if (SI) return (m ? 'විනාඩි ' + m + (r ? ' ' : '') : '') + (r || !m ? 'තත්පර ' + r : '');
    return (m ? m + ' min' + (r ? ' ' : '') : '') + (r || !m ? r + ' s' : '');
  }
  function rows(key) { return key == null ? [] : Array.prototype.slice.call(doc.querySelectorAll('[data-seek="' + key + '"]')); }
  function durOf(row) { return +row.dataset.dur || 0; }

  function paint(row, t, dur) {
    var inp = row.querySelector('.seek-in'), at = row.querySelector('[data-seek-at]'), len = row.querySelector('[data-seek-len]');
    if (dur != null && isFinite(dur) && dur > 0 && Math.abs(dur - durOf(row)) > 0.05) {
      row.dataset.dur = dur.toFixed(2);
      inp.max = row.dataset.dur;
      len.textContent = mmss(Math.round(dur));
    }
    dur = durOf(row);
    t = Math.max(0, Math.min(t || 0, dur || 0));
    if (doc.activeElement !== inp || !dragging[row.dataset.seek]) inp.value = t;
    inp.style.setProperty('--p', dur ? (t / dur).toFixed(4) : 0);
    var sec = Math.floor(t);
    if (row._sec !== sec || row._dur !== dur) {
      row._sec = sec; row._dur = dur;
      at.textContent = mmss(t);
      inp.setAttribute('aria-valuetext', dur ? (SI ? words(t) + ', මුළු ' + words(dur) : words(t) + ' of ' + words(dur)) : words(t));
    }
  }
  function paintKey(key, t, dur) { rows(key).forEach(function (r) { paint(r, t, dur); }); }

  function playerFor(key) {
    for (var i = 0; i < players.length; i++) if (key != null && players[i].key() === key) return players[i].media;
    return null;
  }

  // ---------- players -> bars ----------
  function attach(media, keyFn) {
    var p = { media: media, key: keyFn, last: null };
    players.push(p);
    function k() { var x = keyFn(); if (x !== p.last) { if (p.last != null && pending[p.last] == null) paintKey(p.last, 0); p.last = x; } return x; }
    function meta() {
      var key = k(); if (key == null) return;
      var d = media.duration;
      if (pending[key] != null && isFinite(d)) {
        try { media.currentTime = Math.min(pending[key], Math.max(0, d - 0.25)); } catch (e) {}
        delete pending[key];
      }
      paintKey(key, media.currentTime, d);
    }
    media.addEventListener('loadedmetadata', meta);
    media.addEventListener('durationchange', meta);
    media.addEventListener('timeupdate', function () {
      var key = k(); if (key == null || dragging[key]) return;
      paintKey(key, media.currentTime, media.duration);
    });
    media.addEventListener('seeked', function () { var key = k(); if (key != null && !dragging[key]) paintKey(key, media.currentTime); });
    media.addEventListener('ended', function () { var key = k(); if (key != null) paintKey(key, 0); });
    media.addEventListener('loadstart', k);
  }

  // ---------- bars -> players ----------
  var lastSeek = 0, seekTimer = null;
  function seekTo(key, t, now) {
    var m = playerFor(key);
    if (!m || m.readyState < 1) { pending[key] = t; return; }   // not loaded: start there later
    clearTimeout(seekTimer);
    var go = function () { lastSeek = Date.now(); try { m.currentTime = t; } catch (e) {} };
    if (now || Date.now() - lastSeek > 150) go(); else seekTimer = setTimeout(go, 150);
  }
  function playing(key) { var m = playerFor(key); return !!(m && !m.paused && !m.ended); }

  function from(e) { var i = e.target; return i && i.classList && i.classList.contains('seek-in') ? i : null; }
  doc.addEventListener('pointerdown', function (e) {
    var i = from(e); if (!i) return;
    var key = i.parentNode.dataset.seek; dragging[key] = true; i._byHand = true;
  });
  doc.addEventListener('input', function (e) {
    var i = from(e); if (!i) return;
    var row = i.parentNode, key = row.dataset.seek, t = +i.value;
    paintKey(key, t);
    seekTo(key, t, false);
  });
  doc.addEventListener('change', function (e) {
    var i = from(e); if (!i) return;
    var row = i.parentNode, key = row.dataset.seek, t = +i.value, byHand = i._byHand;
    dragging[key] = false; i._byHand = false;
    paintKey(key, t);
    seekTo(key, t, true);
    if (byHand && !playing(key) && durOf(row) && Seek.play) Seek.play(key);   // dragged: play from here
  });
  ['pointerup', 'pointercancel'].forEach(function (ev) {
    doc.addEventListener(ev, function (e) { var i = from(e); if (i) setTimeout(function () { dragging[i.parentNode.dataset.seek] = false; }, 0); });
  });
  doc.addEventListener('keydown', function (e) {   // arrows move 5 s; Home and End work as usual
    var i = from(e); if (!i) return;
    var d = { ArrowRight: STEP, ArrowUp: STEP, ArrowLeft: -STEP, ArrowDown: -STEP }[e.key];
    if (!d) return;
    e.preventDefault();
    var row = i.parentNode, key = row.dataset.seek, dur = durOf(row);
    if (!dur) return;
    var t = Math.max(0, Math.min(dur, +i.value + d));
    i.value = t;
    paintKey(key, t);
    seekTo(key, t, true);
  });

  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function html(key, label, dur) {
    dur = +dur || 0;
    return '<div class="seek" data-seek="' + esc(key) + '" data-dur="' + dur.toFixed(2) + '">' +
      '<input class="seek-in" type="range" min="0" max="' + dur.toFixed(2) + '" step="any" value="0" aria-label="' + esc(label) + '">' +
      '<span class="seek-t" aria-hidden="true"><span data-seek-at>0:00</span><span data-seek-len>' + (dur ? mmss(Math.round(dur)) : '–:––') + '</span></span></div>';
  }

  // bars rendered by the server start with words for screen readers too
  Array.prototype.forEach.call(doc.querySelectorAll('.seek'), function (r) { paint(r, 0); });

  var Seek = window.Seek = { attach: attach, html: html, play: null, fmt: mmss, refresh: function (key) {
    var m = playerFor(key);
    rows(key).forEach(function (r) { paint(r, m ? m.currentTime : (pending[key] || 0), m ? m.duration : null); });
  } };
})();
