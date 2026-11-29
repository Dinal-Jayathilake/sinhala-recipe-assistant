/* The sender's side: live progress, copy link, play a step (with its seek bar, seek.js), confirm a re-make, show
   password. Plain JS, no deps. */
(function () {
  'use strict';
  var doc = document;
  function $(s, el) { return (el || doc).querySelector(s); }
  function $$(s, el) { return Array.prototype.slice.call((el || doc).querySelectorAll(s)); }

  // progressive enhancements that only make sense with JS
  $$('[data-js-only][hidden]').forEach(function (el) { el.hidden = false; });

  // ---------- buttons that start slow work say so ----------
  $$('form').forEach(function (f) {
    f.addEventListener('submit', function (e) {
      if (e.defaultPrevented) return;
      var b = $('[data-busy]', f); if (!b) return;
      var span = $('span', b);
      setTimeout(function () { b.disabled = true; b.setAttribute('aria-busy', 'true'); if (span) span.textContent = b.dataset.busy; }, 0);
    });
  });

  // ---------- password: show / hide ----------
  var pwBtn = $('[data-pw-toggle]'), pw = $('#pw');
  if (pwBtn && pw) pwBtn.addEventListener('click', function () {
    var show = pw.type === 'password';
    pw.type = show ? 'text' : 'password';
    pwBtn.setAttribute('aria-pressed', show ? 'true' : 'false');
    pwBtn.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
    pw.focus();
  });

  // ---------- copy the chef's link ----------
  $$('[data-copy]').forEach(function (b) {
    var span = $('span', b), label = span.textContent;
    b.addEventListener('click', function () {
      var text = b.dataset.copy;
      var done = function () {
        span.textContent = 'Copied';
        b.classList.add('is-done');
        setTimeout(function () { span.textContent = label; b.classList.remove('is-done'); }, 2200);
      };
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(done, fallback);
      else fallback();
      function fallback() {
        var t = doc.createElement('textarea'); t.value = text; t.setAttribute('readonly', ''); t.style.position = 'fixed'; t.style.opacity = '0';
        doc.body.appendChild(t); t.select();
        try { doc.execCommand('copy'); done(); } catch (e) { window.prompt('Copy this link:', text); }
        t.remove();
      }
    });
  });

  // ---------- re-make: tap twice ----------
  $$('form[data-confirm]').forEach(function (f) {
    var b = $('button', f), span = $('span', b), label = span.textContent, armed = null;
    f.addEventListener('submit', function (e) {
      if (armed) return;
      e.preventDefault();
      f.classList.add('is-armed'); span.textContent = f.dataset.confirm;
      armed = setTimeout(function () { armed = null; f.classList.remove('is-armed'); span.textContent = label; }, 4000);
    });
  });

  // ---------- step audio ----------
  var player = $('#player'), current = null;
  function paint(btn, playing) { if (btn) { btn.classList.toggle('is-playing', playing); btn.setAttribute('aria-pressed', playing ? 'true' : 'false'); } }
  if (player) {
    $$('[data-play]').forEach(function (a) { a.setAttribute('role', 'button'); a.setAttribute('aria-pressed', 'false'); });
    doc.addEventListener('click', function (e) {
      var b = e.target.closest && e.target.closest('[data-play]'); if (!b) return;
      e.preventDefault();
      if (current === b && !player.paused) { player.pause(); return; }
      paint(current, false); current = b;
      var src = b.getAttribute('href');
      if (player.getAttribute('src') !== src) player.src = src;   // the same clip again resumes where it was
      var p = player.play(); if (p && p.catch) p.catch(function () { paint(b, false); });
      paint(b, true);
    });
    if (window.Seek) {
      Seek.attach(player, function () { return player.getAttribute('src'); });
      Seek.play = function (key) { var b = $('[data-play][href="' + key + '"]'); if (b) b.click(); };
    }
    doc.addEventListener('keydown', function (e) {   // a link acting as a button also answers to Space
      if (e.key === ' ' && e.target.matches && e.target.matches('a[role=button]')) { e.preventDefault(); e.target.click(); }
    });
    player.addEventListener('pause', function () { paint(current, false); });
    player.addEventListener('playing', function () { paint(current, true); });
    player.addEventListener('ended', function () { paint(current, false); current = null; });
  }

  // ---------- live progress ----------
  var box = $('#progress');
  if (!box) return;
  var token = box.dataset.token, order = ['queued', 'watching', 'adapting', 'voicing', 'done'];
  var started = parseFloat(box.dataset.started) || Date.now() / 1000;
  var clock = $('[data-elapsed]', box);
  function fmt(s) { s = Math.max(0, Math.floor(s)); return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0'); }
  setInterval(function () { if (clock) clock.textContent = fmt(Date.now() / 1000 - started); }, 1000);

  var said = box.dataset.state, live = $('[data-stage-status]', box);
  function paintStages(state) {
    var i = order.indexOf(state);
    if (state !== said && live) {    // tell screen readers when a stage moves on; the list itself only changes classes
      var now = $('.stage[data-s="' + state + '"] .stage-name', box);
      if (now) live.textContent = 'Now: ' + now.firstChild.textContent;
      said = state;
    }
    $$('.stage', box).forEach(function (li) {
      var j = order.indexOf(li.dataset.s);
      li.classList.toggle('is-done', j < i);
      li.classList.toggle('is-now', j === i);
      if (j === i) li.setAttribute('aria-current', 'step'); else li.removeAttribute('aria-current');
      var mark = $('.stage-mark', li);
      var want = j < i ? 'check' : (j === i ? 'spinner' : '');
      if (mark.dataset.icon !== want) {
        mark.dataset.icon = want;
        mark.innerHTML = want ? '<svg class="i' + (want === 'spinner' ? ' spin' : '') + '" aria-hidden="true" focusable="false"><use href="#i-' + want + '"/></svg>' +
          (want === 'check' ? '<span class="vh">Done: </span>' : '') : '';
      }
    });
  }
  var wait = 2500;
  function poll() {
    fetch('/api/status/' + encodeURIComponent(token), { cache: 'no-store' })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (s) {
        if (s.started) started = s.started;
        if (s.state === 'done' || s.state === 'error') { location.reload(); return; }
        paintStages(s.state);
        wait = 2500;
        setTimeout(poll, wait);
      })
      .catch(function () { wait = Math.min(wait * 2, 20000); setTimeout(poll, wait); });
  }
  setTimeout(poll, 1500);
})();
