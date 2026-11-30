/* The cook's page: three views in one page (get ready, one step at a time, finished), the app bar, ingredient
 * ticks, recipe audio, the language switch, and the Q&A display.
 * Questions themselves (mic, upload, answer audio) live in ask.js; this file only listens to its events
 * (ask:state / ask:question / ask:answer / ask:failed / ask:audio) and renders them. Seek bars are driven by seek.js;
 * this file tells it which clip each player holds and how to start one. Every word comes from window.SRA.t
 * (ui.STRINGS). See docs/visual-design.md, "The cook's page".
 */
(function () {
  'use strict';
  var SRA = window.SRA || {};
  var T = SRA.token || '';
  var TT = SRA.t || {};
  var EN = SRA.lang === 'en';
  var doc = document;
  function $(s, el) { return (el || doc).querySelector(s); }
  function $$(s, el) { return Array.prototype.slice.call((el || doc).querySelectorAll(s)); }
  function on(el, ev, fn, o) { if (el) el.addEventListener(ev, fn, o); }
  var reduce = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : { matches: false };
  function fmt(s, o) { return String(s || '').replace(/\{(\w+)\}/g, function (m, k) { return o && o[k] != null ? o[k] : m; }); }
  function mmss(s) {
    s = Math.max(0, Math.ceil(s));
    var h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), r = s % 60;
    return (h ? h + ':' + String(m).padStart(2, '0') : m) + ':' + String(r).padStart(2, '0');
  }
  function iconSvg(name, cls) {
    return '<svg class="i ' + (name === 'play' || name === 'pause' ? 'i-solid ' : '') + (cls || '') +
      '" aria-hidden="true" focusable="false"><use href="#i-' + name + '"/></svg>';
  }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function siAttr(s) { return EN && /[඀-෿]/.test(s || '') ? ' lang="si"' : ''; }
  function vibrate(p) { try { if (navigator.vibrate) navigator.vibrate(p); } catch (e) {} }

  // ---------- where the cook is: view, step and ticks, kept for this tab (a refresh or the language switch) ----------
  var KEY = 'cook:' + T;
  var state = { v: 'home', s: 0, t: [], a: false };   // view, step index, ticked ingredient ids, audio in use
  try {
    var saved = JSON.parse(sessionStorage.getItem(KEY));
    if (saved && typeof saved === 'object') {
      if (['home', 'step', 'done'].indexOf(saved.v) >= 0) state.v = saved.v;
      state.s = Math.max(0, +saved.s || 0);
      state.t = Array.isArray(saved.t) ? saved.t : [];
      state.a = !!saved.a;
    }
  } catch (e) {}
  function save() { try { sessionStorage.setItem(KEY, JSON.stringify(state)); } catch (e) {} }

  // ---------- keep the screen awake while cooking ----------
  var lock = null;
  function wake() {
    try {
      if ('wakeLock' in navigator && !lock && doc.visibilityState === 'visible') {
        navigator.wakeLock.request('screen').then(function (l) { lock = l; l.addEventListener('release', function () { lock = null; }); }).catch(function () {});
      }
    } catch (e) {}
  }
  on(doc, 'visibilitychange', wake);
  doc.addEventListener('pointerdown', wake, { once: true });

  // ---------- recipe audio (ingredients, each step, the whole recipe) ----------
  var player = $('#player');
  var current = null;
  $$('[data-play]').forEach(function (a) { a.setAttribute('role', 'button'); a.setAttribute('aria-pressed', 'false'); });

  // the state shows on the button and on its whole player card (the disc turns to pause, the card lights up)
  function setPlay(btn, st) {
    if (!btn) return;
    var card = btn.closest('.player') || btn;
    [btn, card].forEach(function (el) {
      el.classList.toggle('is-playing', st === 'playing');
      el.classList.toggle('is-loading', st === 'loading');
      el.classList.toggle('is-paused', st === 'paused');
    });
    btn.setAttribute('aria-pressed', st === 'playing' || st === 'loading' ? 'true' : 'false');
  }

  function playClip(btn) {
    if (!player || !btn) return;
    if (current === btn && !player.paused) { player.pause(); return; }
    if (window.Ask && window.Ask.stopAudio) window.Ask.stopAudio();
    if (current && current !== btn) setPlay(current, 'idle');
    current = btn;
    if (btn.hasAttribute('data-step-audio') && !state.a) { state.a = true; save(); }
    var src = btn.getAttribute('href');
    if (player.dataset.src !== src) { player.src = src; player.dataset.src = src; }
    setPlay(btn, 'loading');
    var p = player.play();
    if (p && p.catch) p.catch(function (e) { if (!e || e.name !== 'AbortError') setPlay(btn, 'idle'); });
  }
  function stopClip() { if (player && !player.paused) player.pause(); }

  if (player) {
    on(player, 'playing', function () { setPlay(current, 'playing'); });
    on(player, 'waiting', function () { setPlay(current, 'loading'); });
    on(player, 'pause', function () { if (!player.ended) setPlay(current, 'paused'); });
    on(player, 'ended', function () {
      var was = current; setPlay(current, 'idle'); current = null;
      if (was && was.hasAttribute('data-step-audio') && next && state.v === 'step') {   // the step was read out: Next is the way on
        next.classList.remove('is-ready'); void next.offsetWidth; next.classList.add('is-ready');
        setTimeout(function () { next.classList.remove('is-ready'); }, 4000);
      }
    });
    on(player, 'error', function () { setPlay(current, 'idle'); });
  }

  // ---------- seek bars (seek.js): which clip each player holds, and how to start one ----------
  var Seek = window.Seek;
  if (Seek) {
    if (player) Seek.attach(player, function () { return player.dataset.src || null; });
    if (window.Ask && window.Ask.media) Seek.attach(window.Ask.media, window.Ask.key);
    Seek.play = function (key) {
      var b = key.indexOf('qa:') === 0 ? $('[data-answer="' + key.slice(3) + '"]') : $('[data-play][href="' + key + '"]');
      if (b) b.click();
    };
  }
  function seekHtml(id) { return Seek ? Seek.html('qa:' + id, TT.answer_seek || '') : ''; }

  on(doc, 'click', function (e) {
    var b = e.target.closest && e.target.closest('[data-play]');
    if (b) { e.preventDefault(); playClip(b); }
  });
  on(doc, 'keydown', function (e) {
    if (e.key === ' ' && e.target.matches && e.target.matches('a[role=button]')) { e.preventDefault(); e.target.click(); }
  });

  // ---------- the three views and the app bar ----------
  var views = {};
  $$('[data-view]').forEach(function (v) { views[v.dataset.view] = v; });
  var steps = $$('.step'), N = steps.length;
  var backBtn = $('[data-back]'), where = $('[data-where]'), track = $('[data-track]');
  var prev = $('[data-cook-prev]'), next = $('[data-cook-next]'), nextLbl = $('[data-next-lbl]');
  var startBtn = $('[data-start]'), againBtn = $('[data-again]');
  if (!N && state.v === 'step') state.v = 'home';
  state.s = Math.min(state.s, Math.max(0, N - 1));

  // direction-aware entrance: the new content slides in from the side you are going to, or fades in
  function enter(el, dir) {
    if (!el || !dir || reduce.matches) return;
    el.classList.remove('in-fwd', 'in-back', 'in-fade');
    void el.offsetWidth;
    el.classList.add('in-' + dir);
  }
  function stepAudio(i) { return steps[i] && $('[data-step-audio]', steps[i]); }

  function render(dir) {
    var v = state.v, last = state.s === N - 1;
    Object.keys(views).forEach(function (k) { views[k].classList.toggle('is-on', k === v); });
    steps.forEach(function (s, j) { s.classList.toggle('is-current', j === state.s); });
    if (backBtn) backBtn.hidden = v === 'home';
    if (where) where.textContent = v === 'step' ? fmt(TT.step_of, { n: state.s + 1, total: N }) : v === 'done' ? TT.where_done : TT.where_home;
    if (track) {
      track.classList.toggle('on', v === 'step');
      track.style.setProperty('--w', v === 'step' && N ? ((state.s + 1) / N * 100).toFixed(2) + '%' : '0%');
    }
    if (nextLbl) nextLbl.textContent = last ? TT.finish : TT.next;
    if (next) next.classList.toggle('is-last', last);
    if (views.step) views.step.setAttribute('aria-label', fmt(TT.step_of, { n: state.s + 1, total: N }));
    if (dir) {
      enter(v === 'step' ? steps[state.s] : views[v], dir);
      window.scrollTo(0, 0);
    }
    save();
  }

  // move somewhere; keep focus on something that is still on screen
  function go(v, s, dir) {
    var had = doc.activeElement;
    state.v = v;
    if (s != null) state.s = Math.max(0, Math.min(s, N - 1));
    render(dir || 'fade');
    if (had && had !== doc.body && !had.offsetParent && where) {
      if (!where.hasAttribute('tabindex')) where.setAttribute('tabindex', '-1');
      try { where.focus({ preventScroll: true }); } catch (e) { where.focus(); }
    }
  }
  // a new step: if the cook has been listening, the new step is read out too; otherwise nothing starts
  function toStep(i, dir) {
    var playingStep = current && current.hasAttribute('data-step-audio') && player && !player.paused;
    go('step', i, dir);
    var a = stepAudio(state.s);
    if (state.a && a) playClip(a);
    else if (playingStep) stopClip();
  }
  function leaveSteps(v, dir) {
    if (current && current.hasAttribute('data-step-audio')) stopClip();
    go(v, null, dir);
  }
  function back() {
    if (state.v === 'done') toStep(N - 1, 'back');
    else if (state.v === 'step' && state.s > 0) toStep(state.s - 1, 'back');
    else leaveSteps('home', 'back');
  }

  on(startBtn, 'click', function (e) { if (!N) return; e.preventDefault(); toStep(0, 'fwd'); });
  on(prev, 'click', back);
  on(backBtn, 'click', back);
  on(next, 'click', function () {
    if (state.s < N - 1) toStep(state.s + 1, 'fwd');
    else leaveSteps('done', 'fwd');
  });
  on(againBtn, 'click', function () {
    state.t = []; state.s = 0;
    paintTicks();
    leaveSteps('home', 'back');
  });
  on(doc, 'keydown', function (e) {
    if (state.v !== 'step' || e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey) return;
    var t = e.target; if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.isContentEditable)) return;
    if (e.key === 'ArrowRight' && next) { e.preventDefault(); next.click(); }
    if (e.key === 'ArrowLeft' && prev) { e.preventDefault(); prev.click(); }
  });

  // ---------- ingredients: tick off (dims the row), count, a gentle nudge when all are ready ----------
  var rows = $$('[data-ing]');
  var tally = $('[data-tally]');
  function paintTicks(fresh) {
    var n = 0;
    rows.forEach(function (b) {
      var onIt = state.t.indexOf(b.dataset.ing) >= 0;
      b.setAttribute('aria-pressed', onIt ? 'true' : 'false');
      if (onIt) n++;
    });
    if (tally) tally.textContent = n + ' / ' + rows.length;
    var all = n === rows.length && n > 0;
    if (startBtn) {
      if (all && fresh) { startBtn.classList.remove('ready'); void startBtn.offsetWidth; }
      startBtn.classList.toggle('ready', all && !!fresh);
    }
  }
  rows.forEach(function (b) {
    on(b, 'click', function () {
      var id = b.dataset.ing, k = state.t.indexOf(id);
      if (k >= 0) state.t.splice(k, 1); else { state.t.push(id); vibrate(15); }
      paintTicks(k < 0);
      save();
    });
  });
  paintTicks(false);
  render(null);

  // ---------- the language switch: the thumb slides, the choice is kept (cookie), the page comes back in it ----------
  var langSw = $('.langsw');
  if (/[?&]lang=/.test(location.search) && history.replaceState) {
    try { history.replaceState(null, '', location.pathname + location.hash); } catch (e) {}
  }
  $$('[data-set-lang]').forEach(function (a) {
    on(a, 'click', function (e) {
      var l = a.dataset.setLang;
      e.preventDefault();
      if (l === SRA.lang) return;
      if (langSw) langSw.dataset.lang = l;
      $$('[data-set-lang]').forEach(function (x) { if (x === a) x.setAttribute('aria-current', 'true'); else x.removeAttribute('aria-current'); });
      save();
      doc.cookie = 'lang=' + l + '; path=/; max-age=31536000; samesite=lax';
      var kept = new RegExp('(?:^|; )lang=' + l + '(?:;|$)').test(doc.cookie);
      setTimeout(function () { location.replace(location.pathname + (kept ? '' : '?lang=' + l)); }, reduce.matches ? 0 : 240);
    });
  });

  // ---------- questions: render what ask.js reports ----------
  var bar = $('[data-askbar]');
  if (!bar) return;
  var form = $('[data-ask-form]'), input = form && $('[name=text]', form);
  var mic = $('[data-ask-mic]'), micTime = $('.m-time', bar), lvl = $('.lvl', bar), cancelBtn = $('[data-ask-cancel]');
  var sheet = $('[data-sheet]'), sheetQ = $('[data-sheet-q]'), sheetA = $('[data-sheet-a]');
  var asks = {};        // qid -> {text, byVoice, t0, id, answer, audio, audioState, revealed, hold}
  var shown = null;     // qid in the sheet
  var waitTimer = null;
  var micState = 'idle';

  // Keep the sheet (and "to the top") a fixed gap above the bar's visible edge, whatever the bar's height.
  // --askbar-h is how far that edge is from the bottom of the screen, measured from the edge itself and again
  // whenever the screen changes (an iPhone's toolbar sliding away changes no element's size).
  // --appbar-h is the app bar's own height, so a step can fill exactly what is left between the two bars.
  var barIn = $('.askbar-in', bar) || bar, lastH = null, appbar = $('.appbar'), lastTop = null;
  function measure() {
    var top = appbar ? Math.ceil(appbar.getBoundingClientRect().height) : 0;
    if (top > 0 && top !== lastTop) { lastTop = top; doc.documentElement.style.setProperty('--appbar-h', top + 'px'); }
    var h = Math.round(window.innerHeight - barIn.getBoundingClientRect().top);
    if (h > 0 && h !== lastH) { lastH = h; doc.documentElement.style.setProperty('--askbar-h', h + 'px'); }
  }
  measure();
  doc.documentElement.classList.remove('cook-boot');   // the cook is back where they were, the heights are known: show it
  if (window.ResizeObserver) {
    var ro = new ResizeObserver(measure);
    if (appbar) { try { ro.observe(appbar, { box: 'border-box' }); } catch (e) { ro.observe(appbar); } }
    try { ro.observe(bar, { box: 'border-box' }); ro.observe(barIn, { box: 'border-box' }); } catch (e) { ro.observe(bar); }
  }
  on(window, 'resize', measure);
  on(window, 'orientationchange', measure);
  on(window, 'pageshow', measure);
  if (window.visualViewport) on(window.visualViewport, 'resize', measure);
  on(window, 'scroll', function () { if (!measure.q) { measure.q = requestAnimationFrame(function () { measure.q = 0; measure(); }); } }, { passive: true });

  // the round button: a black mic when the box is empty, a green send arrow once there are words in it
  function paintMic() {
    var typed = !!(input && input.value.trim());
    var send = typed && micState !== 'recording';
    form.classList.toggle('has-text', send);
    mic.setAttribute('aria-label', micState === 'recording' ? TT.stop : send ? TT.send : TT.mic);
  }
  on(input, 'input', paintMic);

  function setMic(st, d) {
    micState = st;
    bar.dataset.state = st;
    mic.disabled = st === 'sending' && !(input && input.value.trim());
    micTime.textContent = st === 'recording' && d && d.seconds != null ? mmss(d.seconds) : '';
    if (lvl && d && d.level != null) lvl.style.setProperty('--l', Math.max(0, Math.min(1, d.level)).toFixed(2));
    if (cancelBtn) cancelBtn.hidden = st !== 'recording';
    if (st === 'recording') closeSheet();
    paintMic();
  }
  on(doc, 'ask:state', function (e) { setMic(e.detail.state, e.detail); });
  paintMic();

  function openSheet() { if (sheet.hidden) sheet.hidden = false; }
  function closeSheet() { sheet.hidden = true; shown = null; stopWait(); }
  function dismissSheet() {
    var inSheet = sheet.contains(doc.activeElement);
    closeSheet();
    if (inSheet) (input || mic).focus();
  }
  on($('[data-sheet-close]'), 'click', dismissSheet);
  on(doc, 'keydown', function (e) { if (e.key === 'Escape' && !sheet.hidden) dismissSheet(); });

  function answerPlayer(id, url) {
    return '<div class="player"><a class="disc" href="' + esc(url) + '" role="button" aria-pressed="false" data-answer="' + esc(id) +
      '" aria-label="' + esc(TT.hear) + '"><span aria-hidden="true">' + iconSvg('play', 'i-play') + iconSvg('pause', 'i-pause') +
      iconSvg('spinner', 'i-spinner') + '</span></a><b class="player-lbl">' + esc(TT.hear) + '</b>' + seekHtml(id) + '</div>';
  }
  // One thing at a time in the sheet: a single waiting line until the written answer AND its voice are both ready,
  // then the answer with its voice already playing.
  var HOLD_MS = 30000; // if the voice takes this long, show the written answer and let the voice follow
  function setHeader() { sheetQ.textContent = TT.answer; }
  function renderWait(qid) {
    var q = asks[qid]; if (!q) return;
    sheetA.innerHTML = '<div class="wait"><p class="wait-line"><span class="spin-ring" aria-hidden="true"></span><span data-wait-text></span></p>' +
      '<div class="wait-bar" aria-hidden="true"><span></span></div></div>';
    stopWait();
    var text = $('[data-wait-text]', sheetA), barEl = $('.wait-bar span', sheetA);
    function step() {
      var s = (Date.now() - q.t0) / 1000;
      var say = q.answer != null ? TT.w_voice
        : q.byVoice ? (s < 4 ? TT.w_hear : s < 11 ? TT.w_find : TT.w_soon) : (s < 8 ? TT.w_find : TT.w_soon);
      if (text.textContent !== say) text.textContent = say;
      barEl.style.setProperty('--p', (0.08 + 0.84 * (1 - Math.exp(-s / 9))).toFixed(3));
    }
    step(); waitTimer = setInterval(step, 500);
  }
  function stopWait() { clearInterval(waitTimer); waitTimer = null; }

  function answerButtons(id) { return $$('[data-answer="' + id + '"]'); }
  function paintAudio(id, st) {
    answerButtons(id).forEach(function (b) {
      setPlay(b, st === 'playing' ? 'playing' : st === 'loading' ? 'loading' : st === 'paused' ? 'paused' : 'idle');
      b.classList.toggle('is-attn', st === 'blocked');
    });
    var note = $('[data-voice-note]', sheetA), q = asks[shown];
    if (note && q && q.id === id) {  // only for a voice that failed; while it loads, the play button itself spins
      note.hidden = st !== 'error';
      note.innerHTML = st === 'error' ? iconSvg('alert') + '<span>' + esc(TT.voice_err) + '</span>' : '';
    }
  }
  function reveal(qid) {
    var q = asks[qid];
    if (!q || q.revealed || q.answer == null) return;
    q.revealed = true;
    clearTimeout(q.hold);
    if (shown === qid || shown === null) {
      shown = qid;
      stopWait();
      setHeader();
      sheetA.innerHTML = '<div class="reveal"><p class="answer-text"' + siAttr(q.answer) + '>' + esc(q.answer) + '</p>' +
        answerPlayer(q.id, q.audio) + '<p class="voice-note" data-voice-note hidden></p></div>';
      if (Seek) Seek.refresh('qa:' + q.id);
      openSheet();
    }
    paintAudio(q.id, q.audioState || 'idle');
  }

  on(doc, 'ask:question', function (e) {
    var d = e.detail;
    asks[d.qid] = { text: d.text || '', byVoice: !!d.byVoice, t0: Date.now() };
    shown = d.qid;
    setHeader();
    renderWait(d.qid);
    openSheet();
    if (d.byVoice === false && input) input.blur();
  });

  on(doc, 'ask:answer', function (e) {
    var d = e.detail, q = asks[d.qid];
    if (!q) { q = asks[d.qid] = { text: '', byVoice: !!d.heard_si, t0: Date.now() }; }
    q.id = d.id; q.heard = d.heard_si || ''; q.audio = d.audio;
    q.answer = (EN && d.answer_en) || d.answer_si || '';   // the English when the page is in English; the voice stays Sinhala
    // not shown yet: the waiting line now says the voice is being prepared, and ask:audio reveals both together
    q.hold = setTimeout(function () { reveal(d.qid); }, HOLD_MS);
  });

  on(doc, 'ask:failed', function (e) {
    var d = e.detail || {};
    if (d.reason === 'no_mic' && input) input.focus();
    var q = d.qid && asks[d.qid];
    if (q) clearTimeout(q.hold);
    if (!d.qid || shown === d.qid || shown === null) {
      stopWait();
      setHeader();
      var icon = d.reason === 'network' ? 'wifi-off' : (d.reason === 'no_mic' ? 'keyboard' : 'alert');
      sheetA.innerHTML = '<p class="fail">' + iconSvg(icon) + '<span>' + esc(d.message || TT.err_server) + '</span></p>';
      shown = d.qid || null;
      openSheet();
    }
  });

  on(doc, 'ask:audio', function (e) {
    var d = e.detail, st = d.state, qid = null;
    for (var k in asks) if (asks[k].id === d.id) qid = k;
    if (qid) {
      asks[qid].audioState = st;
      // the voice has started, or it can't start by itself (blocked, failed): either way the wait is over
      if (!asks[qid].revealed) { if (st !== 'loading') reveal(qid); return; }
    }
    paintAudio(d.id, st);
  });

  on(doc, 'click', function (e) {
    var b = e.target.closest && e.target.closest('[data-answer]');
    if (!b) return;
    e.preventDefault();
    if (window.Ask && window.Ask.play) {
      if (player && !player.paused) player.pause();
      window.Ask.play(+b.dataset.answer, b.getAttribute('href'));
    }
  });
})();
