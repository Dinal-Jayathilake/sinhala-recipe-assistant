/* The chef's page: step audio, cook mode, timers, ingredient ticks, moving around the page, and the Q&A display.
 * Questions themselves (mic, upload, answer audio) live in ask.js; this file only listens to its events
 * (ask:state / ask:question / ask:answer / ask:failed / ask:audio) and renders them. Seek bars are driven by seek.js;
 * this file tells it which clip each player holds and how to start one. See docs/visual-design.md.
 */
(function () {
  'use strict';
  var T = (window.SRA || {}).token || '';
  var doc = document;
  function $(s, el) { return (el || doc).querySelector(s); }
  function $$(s, el) { return Array.prototype.slice.call((el || doc).querySelectorAll(s)); }
  function on(el, ev, fn) { if (el) el.addEventListener(ev, fn); }
  var reduce = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : { matches: false };
  var store = {
    get: function (k) { try { return JSON.parse(localStorage.getItem(k + ':' + T)); } catch (e) { return null; } },
    set: function (k, v) { try { localStorage.setItem(k + ':' + T, JSON.stringify(v)); } catch (e) {} }
  };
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
  function vibrate(p) { try { if (navigator.vibrate) navigator.vibrate(p); } catch (e) {} }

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

  // ---------- recipe audio (intro, each step, everything) ----------
  var player = $('#player');
  var current = null;
  // a play link becomes a button; one whose label flips to "stop" says so in words, the rest use aria-pressed
  $$('[data-play]').forEach(function (a) { a.setAttribute('role', 'button'); if (!$('.lbl[data-lbl-on]', a)) a.setAttribute('aria-pressed', 'false'); });

  function setPlay(btn, state) {
    if (!btn) return;
    btn.classList.toggle('is-playing', state === 'playing');
    btn.classList.toggle('is-loading', state === 'loading');
    btn.classList.toggle('is-paused', state === 'paused');
    var lbl = $('.lbl[data-lbl-on]', btn);
    if (lbl) lbl.textContent = state === 'playing' || state === 'loading' ? lbl.dataset.lblOn : lbl.dataset.lbl;
    else btn.setAttribute('aria-pressed', state === 'playing' || state === 'loading' ? 'true' : 'false');
  }

  function playClip(btn) {
    if (!player) return;
    if (current === btn && !player.paused) { player.pause(); return; }
    if (window.Ask && window.Ask.stopAudio) window.Ask.stopAudio();
    if (current && current !== btn) setPlay(current, 'idle');
    current = btn;
    var src = btn.getAttribute('href');
    if (player.dataset.src !== src) { player.src = src; player.dataset.src = src; }
    setPlay(btn, 'loading');
    var p = player.play();
    if (p && p.catch) p.catch(function (e) { if (!e || e.name !== 'AbortError') setPlay(btn, 'idle'); });
  }

  if (player) {
    on(player, 'playing', function () { setPlay(current, 'playing'); });
    on(player, 'waiting', function () { setPlay(current, 'loading'); });
    on(player, 'pause', function () { if (!player.ended) setPlay(current, 'paused'); });
    on(player, 'ended', function () {
      var was = current; setPlay(current, 'idle'); current = null;
      if (was && was.hasAttribute('data-step-audio') && next && !next.disabled) {
        next.classList.add('is-ready'); setTimeout(function () { next.classList.remove('is-ready'); }, 4000);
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
  function seekHtml(id) { return Seek ? Seek.html('qa:' + id, 'උත්තරය: ඉස්සරහට හෝ පස්සට යන්න') : ''; }

  // ---------- moving around the page: glide there, show where you landed, offer a way back ----------
  function smooth() { return reduce.matches ? 'auto' : 'smooth'; }
  // Briefly light up what you landed on and move focus there, so a jump never leaves you wondering where you are.
  function land(el, focusEl) {
    if (!el) return;
    var f = focusEl || $('h1, h2', el) || el;
    if (!f.hasAttribute('tabindex')) f.setAttribute('tabindex', '-1');
    try { f.focus({ preventScroll: true }); } catch (err) { f.focus(); }
    afterScroll(function () {        // glow once the glide has stopped, so it is seen
      el.classList.remove('is-landed');
      void el.offsetWidth;          // restart the fade when you land on the same place twice
      el.classList.add('is-landed');
      clearTimeout(el._landed);
      el._landed = setTimeout(function () { el.classList.remove('is-landed'); }, 1600);
    });
  }
  // runs fn when the page stops scrolling (or at once if it isn't scrolling)
  function afterScroll(fn) {
    var t = null, done = false, moved = false, ends = 'onscrollend' in window;
    function go() {
      if (done) return; done = true; clearTimeout(t);
      window.removeEventListener('scroll', onScroll); window.removeEventListener('scrollend', go);
      fn();
    }
    function onScroll() { moved = true; if (!ends) { clearTimeout(t); t = setTimeout(go, 150); } }
    window.addEventListener('scroll', onScroll, { passive: true });
    if (ends) window.addEventListener('scrollend', go);
    setTimeout(function () { if (!moved) go(); }, 150);   // already there: nothing to wait for
    setTimeout(go, 2000);                                  // never wait for ever
  }
  // links to a place on this page (the step-by-step tile, "to the top"): the browser glides there (app.css)
  on(doc, 'click', function (e) {
    var a = e.target.closest && e.target.closest('a[href^="#"]');
    if (!a || e.defaultPrevented) return;
    var t = doc.getElementById(a.getAttribute('href').slice(1));
    if (t) setTimeout(function () { land(t); }, 0);
  });
  // "to the top": floats at the top of the screen once the tiles have scrolled away
  var toTop = $('[data-to-top]'), topMark = $('.bento') || $('.c-head');
  if (toTop && topMark && window.IntersectionObserver) {
    toTop.classList.add('is-float');
    new IntersectionObserver(function (es) {
      var en = es[es.length - 1];
      toTop.classList.toggle('is-shown', !en.isIntersecting && en.boundingClientRect.top < 0);
    }).observe(topMark);
  }
  on(doc, 'click', function (e) {
    var b = e.target.closest && e.target.closest('[data-play]');
    if (b) { e.preventDefault(); playClip(b); }
  });
  on(doc, 'keydown', function (e) {
    if (e.key === ' ' && e.target.matches && e.target.matches('a[role=button]')) { e.preventDefault(); e.target.click(); }
  });

  // ---------- cook mode: one step at a time ----------
  var steps = $$('.step');
  var prev = $('[data-cook-prev]'), next = $('[data-cook-next]');
  var status = $('[data-step-status]');
  var jumps = $$('[data-jump]');
  var cur = 0;

  function show(i, opts) {
    opts = opts || {};
    i = Math.max(0, Math.min(i, steps.length - 1));
    var back = i < cur;
    cur = i;
    steps.forEach(function (s, j) {
      var on = j === i;
      s.classList.toggle('is-current', on);
      s.classList.toggle('is-back', on && back);
    });
    var had = doc.activeElement;
    if (prev) prev.disabled = i === 0;
    if (next) next.disabled = i === steps.length - 1;
    if (had === next && next.disabled && prev) prev.focus();       // never drop focus to <body>
    else if (had === prev && prev.disabled && next) next.focus();
    jumps.forEach(function (b, j) { if (j === i) b.setAttribute('aria-current', 'step'); else b.removeAttribute('aria-current'); });
    if (status && opts.announce) status.textContent = 'පියවර ' + (i + 1) + ' / ' + steps.length;
    store.set('step', i);
    var cook = $('#cook');
    if (opts.scroll) {
      // from the list of all steps or a timer chip: glide up to the step, light it up and put focus on it
      cook.scrollIntoView({ behavior: smooth(), block: 'start' });
      land(steps[i], steps[i]);
    } else if (opts.announce && steps[i].getBoundingClientRect().top < 0) {
      // Next or Back pressed low on a long step: bring the new step's start into view, not its middle
      cook.scrollIntoView({ behavior: smooth(), block: 'start' });
    }
    renderDock();
  }
  function stepAudio(i) { return steps[i] && $('[data-step-audio]', steps[i]); }

  if (steps.length) {
    show(Math.min(+(store.get('step') || 0), steps.length - 1));
    on(prev, 'click', function () { show(cur - 1, { announce: true }); });
    on(next, 'click', function () {
      show(cur + 1, { announce: true });
      var a = stepAudio(cur); if (a) playClip(a); // listening first: Next also reads the new step out
    });
    jumps.forEach(function (b) { on(b, 'click', function () { show(+b.dataset.jump, { scroll: true, announce: true }); }); });
    on(doc, 'keydown', function (e) {
      if (e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey) return;
      var t = e.target; if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.isContentEditable)) return;
      if (e.key === 'ArrowRight' && next && !next.disabled) { e.preventDefault(); next.click(); }
      if (e.key === 'ArrowLeft' && prev && !prev.disabled) { e.preventDefault(); prev.click(); }
    });
  }

  // ---------- ingredients: tick off, remember, count ----------
  var boxes = $$('[data-ing]');
  var tally = $('[data-tally]');
  function updateTally() {
    if (!tally) return;
    var n = boxes.filter(function (b) { return b.checked; }).length;
    $('span', tally).textContent = n ? n + ' / ' + boxes.length : String(boxes.length);
    tally.classList.toggle('is-full', n === boxes.length && n > 0);
  }
  var ticked = store.get('ings') || [];
  boxes.forEach(function (b) {
    if (ticked.indexOf(b.dataset.ing) >= 0) b.checked = true;
    on(b, 'change', function () {
      store.set('ings', boxes.filter(function (x) { return x.checked; }).map(function (x) { return x.dataset.ing; }));
      updateTally();
      if (b.checked) vibrate(15);
    });
  });
  updateTally();

  // ---------- timers: keep running while you move between steps ----------
  var timers = {};           // step number -> {end, ms, btn, ringing}
  var dock = $('[data-dock]');
  var tick = null, actx = null, ringAt = 0;
  var SAY = { stop: 'නවත්වන්න', done: 'කාලය හරි!', step: 'පියවර' };

  function beep() {
    try {
      actx = actx || new (window.AudioContext || window.webkitAudioContext)();
      if (actx.resume) actx.resume();
      [0, 0.35, 0.7].forEach(function (t) {
        var o = actx.createOscillator(), g = actx.createGain();
        o.frequency.value = 880; g.gain.value = 0.25;
        o.connect(g); g.connect(actx.destination);
        o.start(actx.currentTime + t); o.stop(actx.currentTime + t + 0.22);
      });
    } catch (e) {}
  }
  function primeSound() {
    try { actx = actx || new (window.AudioContext || window.webkitAudioContext)(); if (actx.resume) actx.resume(); } catch (e) {}
  }
  function saveTimers() {
    var o = {};
    Object.keys(timers).forEach(function (k) { o[k] = { end: timers[k].end, ms: timers[k].ms }; });
    store.set('timers', o);
  }
  function timerBtn(n) { return $('[data-timer][data-step="' + n + '"]'); }
  function paintTimer(n) {
    var t = timers[n], b = timerBtn(n);
    if (!b) return;
    var act = $('.t-act', b), left = $('.t-left', b);
    b.classList.toggle('is-running', !!t && !t.ringing);
    b.classList.toggle('is-ringing', !!(t && t.ringing)); // a bare undefined would flip the class on every tick
    if (!t) { act.textContent = act.dataset.lbl; left.textContent = ''; return; }
    act.textContent = t.ringing ? SAY.done : SAY.stop;
    left.textContent = t.ringing ? '0:00' : mmss((t.end - Date.now()) / 1000);
  }
  function renderDock() {
    if (!dock) return;
    var keys = Object.keys(timers).filter(function (n) { return !steps[cur] || +n !== cur + 1; });
    dock.innerHTML = keys.map(function (n) {
      var t = timers[n];
      return '<button type="button" data-dock-step="' + n + '" class="' + (t.ringing ? 'is-ringing' : '') + '">' +
        iconSvg('timer') + '<span>' + SAY.step + ' ' + n + '</span><span class="t">' +
        (t.ringing ? SAY.done : mmss((t.end - Date.now()) / 1000)) + '</span></button>';
    }).join('');
  }
  function loop() {
    var now = Date.now(), any = false, ringing = false;
    Object.keys(timers).forEach(function (n) {
      var t = timers[n]; any = true;
      if (!t.ringing && now >= t.end) { t.ringing = true; ringAt = 0; }
      if (t.ringing) ringing = true;
      paintTimer(n);
    });
    if (ringing && now - ringAt > 4000 && now - ringAt < 600000) { ringAt = now; beep(); vibrate([400, 200, 400, 200, 400]); }
    renderDock();
    if (!any) { clearInterval(tick); tick = null; }
  }
  function startLoop() { if (!tick) tick = setInterval(loop, 250); loop(); }
  function toggleTimer(n) {
    if (timers[n]) { delete timers[n]; paintTimer(n); saveTimers(); renderDock(); return; }
    var b = timerBtn(n); if (!b) return;
    var ms = Math.round(+b.dataset.min * 60000);
    timers[n] = { end: Date.now() + ms, ms: ms };
    primeSound(); // phones only allow sound that was started from a tap, so wake the beeper now
    saveTimers(); startLoop(); wake();
  }
  $$('[data-timer]').forEach(function (b) { on(b, 'click', function () { toggleTimer(b.dataset.step); }); });
  on(dock, 'click', function (e) {
    var b = e.target.closest('[data-dock-step]'); if (!b) return;
    var n = b.dataset.dockStep;
    if (timers[n] && timers[n].ringing) { delete timers[n]; saveTimers(); paintTimer(n); }
    show(+n - 1, { scroll: true, announce: true });
  });
  (function restore() {
    var saved = store.get('timers') || {}, now = Date.now();
    Object.keys(saved).forEach(function (n) {
      if (timerBtn(n) && saved[n].end > now - 600000) timers[n] = { end: saved[n].end, ms: saved[n].ms, ringing: saved[n].end <= now };
    });
    if (Object.keys(timers).length) startLoop();
  })();

  // ---------- questions: render what ask.js reports ----------
  var bar = $('[data-askbar]');
  if (!bar) return;
  var mic = $('[data-ask-mic]'), micLbl = $('.m-lbl b', mic) || $('.m-lbl', mic), micTime = $('.m-time', mic), lvl = $('.lvl', mic);
  var form = $('[data-ask-form]'), input = form && $('[name=text]', form);
  var typeBtn = $('[data-ask-type]'), cancelBtn = $('[data-ask-cancel]');
  var sheet = $('[data-sheet]'), sheetQ = $('[data-sheet-q]'), sheetA = $('[data-sheet-a]'), sheetIcon = $('.q-icon', sheet);
  var list = $('[data-qa-list]'), answers = $('#answers');
  var MIC = { idle: 'ප්‍රශ්නයක් අහන්න', recording: 'කතා කරලා ඉවර නම් ඔබන්න', sending: 'උත්තරය හොයනවා…' };
  var WAIT = {
    hear: 'ප්‍රශ්නය අහගන්නවා…',   // listening to your question
    find: 'උත්තරය හොයනවා…',       // finding the answer
    soon: 'තව ටිකයි…',            // almost there
    you: 'ඔබේ ප්‍රශ්නය',           // your question (voice, before we know the words)
    voice: 'හඬ ලෑස්ති කරනවා…',    // getting the voice ready
    voiceErr: 'හඬ ආවේ නෑ. ආයෙත් ඔබන්න.', // the voice didn't come, tap again
    listen: 'උත්තරය අහන්න'          // listen to the answer
  };
  var asks = {};        // qid -> {text, byVoice, t0, card}
  var shown = null;     // qid in the sheet
  var waitTimer = null;

  // keep the sheet and the timer dock sitting just above the bar, whatever its height
  function measure() { doc.documentElement.style.setProperty('--askbar-h', bar.offsetHeight + 'px'); }
  measure();
  if (window.ResizeObserver) new ResizeObserver(measure).observe(bar); else on(window, 'resize', measure);

  function setMic(state, d) {
    bar.dataset.state = state;
    micLbl.textContent = MIC[state] || MIC.idle;
    mic.disabled = state === 'sending';
    micTime.textContent = state === 'recording' && d && d.seconds != null ? mmss(d.seconds) : '';
    if (lvl && d && d.level != null) lvl.style.setProperty('--l', Math.max(0, Math.min(1, d.level)).toFixed(2));
    if (cancelBtn) cancelBtn.hidden = state !== 'recording';
    if (typeBtn) typeBtn.hidden = state === 'recording';
    if (state === 'recording') closeSheet();
  }
  on(doc, 'ask:state', function (e) { setMic(e.detail.state, e.detail); });

  on(typeBtn, 'click', function () {
    var open = form.hidden;
    form.hidden = !open;
    typeBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
    if (open && input) input.focus();
  });

  function openSheet() { if (sheet.hidden) sheet.hidden = false; }
  function closeSheet() { sheet.hidden = true; shown = null; stopWait(); }
  function dismissSheet() {
    var inSheet = sheet.contains(doc.activeElement);
    closeSheet();
    if (inSheet) mic.focus();
  }
  on($('[data-sheet-close]'), 'click', dismissSheet);
  on(doc, 'keydown', function (e) { if (e.key === 'Escape' && !sheet.hidden) dismissSheet(); });

  function answerButton(id, url) {
    return '<a class="play play-quiet" href="' + esc(url) + '" role="button" aria-pressed="false" data-answer="' + esc(id) + '">' +
      '<span class="disc" aria-hidden="true">' + iconSvg('play', 'i-play') + iconSvg('pause', 'i-pause') + iconSvg('spinner', 'i-spinner') +
      '</span><span class="lbl">' + WAIT.listen + '</span></a>' + seekHtml(id);
  }
  function setQuestionLine(q) {
    var words = q.heard || q.text;
    sheetQ.textContent = words || WAIT.you;
    if (sheetIcon) sheetIcon.innerHTML = '<use href="#i-' + (q.byVoice ? 'mic' : 'keyboard') + '"/>';
  }
  function renderWait(qid) {
    var q = asks[qid]; if (!q) return;
    sheetA.innerHTML = '<div class="wait"><p class="wait-line">' + iconSvg('spinner') + '<span data-wait-text></span>' +
      '<span class="secs" data-wait-secs aria-hidden="true"></span></p><div class="wait-bar" aria-hidden="true"><span></span></div></div>';
    stopWait();
    var text = $('[data-wait-text]', sheetA), secs = $('[data-wait-secs]', sheetA), barEl = $('.wait-bar span', sheetA);
    function step() {
      var s = (Date.now() - q.t0) / 1000;
      var say = q.byVoice ? (s < 4 ? WAIT.hear : s < 11 ? WAIT.find : WAIT.soon) : (s < 8 ? WAIT.find : WAIT.soon);
      if (text.textContent !== say) text.textContent = say;
      secs.textContent = mmss(Math.floor(s));
      barEl.style.setProperty('--p', (0.08 + 0.84 * (1 - Math.exp(-s / 7))).toFixed(3));
    }
    step(); waitTimer = setInterval(step, 500);
  }
  function stopWait() { clearInterval(waitTimer); waitTimer = null; }

  function card(qid) {
    var q = asks[qid];
    if (!q.card) {
      q.card = doc.createElement('li');
      q.card.className = 'qa-card';
      list.insertBefore(q.card, list.firstChild);
      answers.hidden = false;
    }
    return q.card;
  }
  function paintCard(qid) {
    var q = asks[qid], c = card(qid);
    var body = q.answer != null
      ? '<p>' + esc(q.answer) + '</p>' + answerButton(q.id, q.audio)
      : '<p class="wait-line">' + iconSvg('spinner') + '<span>' + WAIT.find + '</span></p>';
    c.innerHTML = '<p class="qa-ask">' + iconSvg(q.byVoice ? 'mic' : 'keyboard') + '<span>' + esc(q.heard || q.text || WAIT.you) + '</span></p>' +
      '<div class="qa-ans">' + body + '</div>';
    if (q.id != null && Seek) Seek.refresh('qa:' + q.id);
  }

  on(doc, 'ask:question', function (e) {
    var d = e.detail;
    asks[d.qid] = { text: d.text || '', byVoice: !!d.byVoice, t0: Date.now() };
    shown = d.qid;
    setQuestionLine(asks[d.qid]);
    renderWait(d.qid);
    openSheet();
    paintCard(d.qid);
    if (form && !form.hidden && d.byVoice === false && input) input.blur();
  });

  on(doc, 'ask:answer', function (e) {
    var d = e.detail, q = asks[d.qid];
    if (!q) { q = asks[d.qid] = { text: '', byVoice: !!d.heard_si, t0: Date.now() }; }
    q.id = d.id; q.heard = d.heard_si || ''; q.answer = d.answer_si || ''; q.audio = d.audio;
    paintCard(d.qid);
    if (shown === d.qid || shown === null) {
      shown = d.qid;
      stopWait();
      setQuestionLine(q);
      sheetA.innerHTML = '<p class="answer-text">' + esc(q.answer) + '</p>' + answerButton(q.id, q.audio) +
        '<p class="voice-note" data-voice-note hidden></p>';
      if (Seek) Seek.refresh('qa:' + q.id);
      openSheet();
    }
  });

  on(doc, 'ask:failed', function (e) {
    var d = e.detail || {};
    if (d.reason === 'no_mic' && form) {
      form.hidden = false;
      if (typeBtn) typeBtn.setAttribute('aria-expanded', 'true');
      if (input) input.focus();
    }
    if (d.qid && asks[d.qid] && asks[d.qid].card) { asks[d.qid].card.remove(); if (!list.children.length) answers.hidden = true; }
    if (!d.qid || shown === d.qid || shown === null) {
      stopWait();
      var q = d.qid && asks[d.qid];
      if (q) setQuestionLine(q); else { sheetQ.textContent = ''; if (sheetIcon) sheetIcon.innerHTML = '<use href="#i-question"/>'; }
      var icon = d.reason === 'network' ? 'wifi-off' : (d.reason === 'no_mic' ? 'keyboard' : 'alert');
      sheetA.innerHTML = '<p class="fail">' + iconSvg(icon) + '<span>' + esc(d.message || 'සමාවෙන්න, දැන් උත්තර දෙන්න බැරි වුණා. ආයෙත් අහන්න.') + '</span></p>';
      shown = d.qid || null;
      openSheet();
    }
  });

  function answerButtons(id) { return $$('[data-answer="' + id + '"]'); }
  on(doc, 'ask:audio', function (e) {
    var d = e.detail, st = d.state;
    answerButtons(d.id).forEach(function (b) {
      setPlay(b, st === 'playing' ? 'playing' : st === 'loading' ? 'loading' : st === 'paused' ? 'paused' : 'idle');
      b.classList.toggle('is-attn', st === 'blocked');
    });
    var note = $('[data-voice-note]', sheetA);
    var q = asks[shown];
    if (note && q && q.id === d.id) {
      note.hidden = !(st === 'loading' || st === 'error');
      note.innerHTML = st === 'loading' ? iconSvg('spinner', 'i-spinner') + '<span>' + WAIT.voice + '</span>'
        : st === 'error' ? iconSvg('alert') + '<span>' + WAIT.voiceErr + '</span>' : '';
    }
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
