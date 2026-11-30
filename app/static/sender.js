/* The sender's side: live progress (the stage list, both for a first make and for "Making it again"), the round
   copy-link button, play a step or an answer (with its seek bar, seek.js), the ⋮ menu and its two confirm sheets,
   show password. Plain JS, no deps. Everything here is an enhancement: the pages work without it. */
(function () {
  'use strict';
  var doc = document;
  function $(s, el) { return (el || doc).querySelector(s); }
  function $$(s, el) { return Array.prototype.slice.call((el || doc).querySelectorAll(s)); }
  var calm = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;

  // progressive enhancements that only make sense with JS
  $$('[data-js-only][hidden]').forEach(function (el) { el.hidden = false; });

  // a one-off note ("Recipe removed", "being made right now") is not shown again on reload
  if (/[?&](removed|busy)=1/.test(location.search) && history.replaceState) history.replaceState(null, '', location.pathname);
  $$('[data-toast]').forEach(function (el) { setTimeout(function () { el.hidden = true; }, 3800); });   // out of the way once it has faded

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

  // ---------- copy the cook's link: the round button turns into a green tick for a moment ----------
  var copyStatus = $('[data-copy-status]');
  $$('[data-copy]').forEach(function (b) {
    var timer = null;
    b.addEventListener('click', function () {
      var text = b.dataset.copy;
      var done = function () {
        b.classList.add('did'); b.setAttribute('aria-label', 'Link copied');
        if (copyStatus) copyStatus.textContent = 'Link copied';
        clearTimeout(timer);
        timer = setTimeout(function () {
          b.classList.remove('did'); b.setAttribute('aria-label', 'Copy link');
          if (copyStatus) copyStatus.textContent = '';
        }, 1600);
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

  // ---------- accordion rows: <details> that open without JS; with it, the body grows open (sender.css) ----------
  $$('details.acc').forEach(function (d) {
    var sum = $('summary', d), body = $('.acc-in', d);
    if (!sum || !body) return;
    var wrap = doc.createElement('div'), clip = doc.createElement('div');
    wrap.className = 'acc-body'; clip.className = 'acc-clip';
    body.parentNode.insertBefore(wrap, body); wrap.appendChild(clip); clip.appendChild(body);
    d.classList.add('js-acc');
    if (d.open) d.classList.add('is-open');
    var closing = null;
    sum.addEventListener('click', function (e) {
      e.preventDefault();
      clearTimeout(closing);
      if (!d.classList.contains('is-open')) {
        d.open = true;
        void wrap.offsetHeight;                 // so the row starts from closed
        d.classList.add('is-open');
      } else {
        d.classList.remove('is-open');
        closing = setTimeout(function () { d.open = false; }, calm ? 0 : 330);   // after it has closed
      }
    });
  });

  // ---------- the ⋮ menu and its confirm sheets ----------
  var more = $('#more'), menu = $('#menu'), scrim = $('#scrim'), opener = null;
  function menuItems() { return $$('[role=menuitem]', menu); }
  function openMenu() {
    menu.hidden = false; more.setAttribute('aria-expanded', 'true');
    var first = menuItems()[0]; if (first) first.focus();
  }
  function closeMenu(focusBack) {
    if (!menu || menu.hidden) return;
    menu.hidden = true; more.setAttribute('aria-expanded', 'false');
    if (focusBack) more.focus();
  }
  function openDialog(name) {
    var dlg = $('#dlg-' + name); if (!dlg || !scrim) return;
    $$('.dialog', scrim).forEach(function (d) { d.hidden = d !== dlg; });
    scrim.hidden = false;
    doc.documentElement.classList.add('sheet-open');
    var cancel = $('[data-cancel]', dlg); if (cancel) cancel.focus();   // the safe choice has the focus
  }
  function closeDialog() {
    if (!scrim || scrim.hidden) return;
    scrim.hidden = true;
    doc.documentElement.classList.remove('sheet-open');
    if (opener) opener.focus();
  }
  if (more && menu) {
    more.addEventListener('click', function () { if (menu.hidden) openMenu(); else closeMenu(true); });
    menu.addEventListener('keydown', function (e) {
      var items = menuItems(), i = items.indexOf(doc.activeElement);
      if (e.key === 'ArrowDown') { e.preventDefault(); items[(i + 1) % items.length].focus(); }
      else if (e.key === 'ArrowUp') { e.preventDefault(); items[(i - 1 + items.length) % items.length].focus(); }
      else if (e.key === 'Tab') closeMenu(false);
    });
    menuItems().forEach(function (b) {
      b.addEventListener('click', function () { closeMenu(false); opener = more; openDialog(b.dataset.open); });
    });
    doc.addEventListener('click', function (e) {
      if (!menu.hidden && !menu.contains(e.target) && !more.contains(e.target)) closeMenu(false);
    });
  }
  if (scrim) {
    scrim.addEventListener('click', function (e) {
      if (e.target === scrim || (e.target.closest && e.target.closest('[data-cancel]'))) closeDialog();
    });
    scrim.addEventListener('keydown', function (e) {   // keep Tab inside the open sheet
      if (e.key !== 'Tab') return;
      var dlg = $$('.dialog', scrim).filter(function (d) { return !d.hidden; })[0]; if (!dlg) return;
      var f = $$('button:not([disabled]), [href], input:not([type=hidden])', dlg);
      if (!f.length) return;
      if (e.shiftKey && doc.activeElement === f[0]) { e.preventDefault(); f[f.length - 1].focus(); }
      else if (!e.shiftKey && doc.activeElement === f[f.length - 1]) { e.preventDefault(); f[0].focus(); }
    });
  }
  doc.addEventListener('keydown', function (e) {
    if (e.key !== 'Escape') return;
    if (scrim && !scrim.hidden) { e.preventDefault(); closeDialog(); }
    else if (menu && !menu.hidden) { e.preventDefault(); closeMenu(true); }
  });

  // ---------- step and answer audio ----------
  var player = $('#player'), current = null;
  function paint(btn, playing) {
    if (!btn) return;
    btn.classList.toggle('is-playing', playing); btn.setAttribute('aria-pressed', playing ? 'true' : 'false');
    if (playing) btn.classList.add('was-played');   // its seek bar stays once a clip has been started
  }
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

  // ---------- live progress: a first make, or a finished recipe being made again ----------
  var box = $('#progress');
  if (!box) return;
  var token = box.dataset.token, order = ['queued', 'watching', 'adapting', 'voicing', 'done'];
  var remake = box.hasAttribute('data-remake');   // its list starts at "Watching the video"
  var started = parseFloat(box.dataset.started) || Date.now() / 1000;
  var clock = $('[data-elapsed]', box);
  function fmt(s) { s = Math.max(0, Math.floor(s)); return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0'); }
  if (clock) setInterval(function () { clock.textContent = fmt(Date.now() / 1000 - started); }, 1000);

  var said = box.dataset.state, live = $('[data-stage-status]', box);
  function paintStages(state) {
    if (remake && state === 'queued') state = 'watching';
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
        if (s.state === 'done' || s.state === 'error') {
          paintStages('done');   // the last stage ticks before the page comes back in its new state
          setTimeout(function () { location.reload(); }, calm ? 0 : 500);
          return;
        }
        paintStages(s.state);
        wait = 2500;
        setTimeout(poll, wait);
      })
      .catch(function () { wait = Math.min(wait * 2, 20000); setTimeout(poll, wait); });
  }
  setTimeout(poll, 1500);
})();
