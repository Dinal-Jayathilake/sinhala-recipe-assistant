/* Follow-up questions on the chef's page: record or type, send, show and speak the answer.
 *
 * This file owns the network, microphone and audio-playback logic only. The page renders everything, by
 * listening to these events on `document`:
 *   ask:state    {state: "idle"|"recording"|"sending", seconds?, level?}
 *   ask:question {qid, text, byVoice}
 *   ask:answer   {qid, id, heard_si, answer_si, answer_en, audio}
 *   ask:failed   {qid?, reason: "network"|"server"|"too_short"|"unclear"|"no_mic"|"limit", message}
 *   ask:audio    {id, state: "loading"|"playing"|"paused"|"ended"|"blocked"|"error"}
 * Markup hooks: <form data-ask-form> with [name=text], <button data-ask-mic>, optional <button data-ask-cancel>.
 * The mic button sends the typed question when there is one, and records otherwise.
 * API: Ask.play(id[, url]) toggles an answer's voice, Ask.stopAudio(), Ask.send(text), Ask.toggleMic().
 * Ask.media is the answer player and Ask.key() names the answer loaded in it ("qa:<id>", or null), for seek bars.
 *
 * Phones only allow sound that starts inside a tap. The answer arrives ~10 s after the tap, so the shared
 * player is "unlocked" with a silent clip during the tap itself, and the answer later plays on that same element.
 */
(function () {
  'use strict';
  var T = (window.SRA || {}).token;
  if (!T) return;

  // what to say when something goes wrong, in the page's language (ui.STRINGS via window.SRA.t)
  var TT = (window.SRA || {}).t || {};
  var SAY = {};
  ['network', 'server', 'too_short', 'no_mic', 'mic_denied', 'limit', 'unclear'].forEach(function (k) { SAY[k] = TT['err_' + k] || ''; });
  var MAX_SECONDS = 30, MIN_SECONDS = 0.8;
  var SILENT = 'data:audio/mpeg;base64,SUQzBAAAAAAAI1RTU0UAAAAPAAADTGF2ZjYwLjE2LjEwMAAAAAAAAAAAAAAA//NwwAAAAAAAAAAAAEluZm8AAAAPAAAABgAAAykAWlpaWlpaWlpaWlpaWlpaWnt7e3t7e3t7e3t7e3t7e3t7nJycnJycnJycnJycnJycnL29vb29vb29vb29vb29vb293t7e3t7e3t7e3t7e3t7e3t7/////////////////////AAAAAExhdmM2MC4zMQAAAAAAAAAAAAAAACQCowAAAAAAAAMpso+sIAAAAAAAAAAAAAAAAAD/80DEAAAAA0gAAAAATEFNRTMuMTAwVVVVVVVVVVVVVUxBTUUzLjEwMFVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVf/zQsRbAAADSAAAAABVVVVVVVVVVVVVVVVVVVVVVVVVVUxBTUUzLjEwMFVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVf/zQMSkAAADSAAAAABVVVVVVVVVVVVVVVVVVVVVVVVVTEFNRTMuMTAwVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVV//NCxKMAAANIAAAAAFVVVVVVVVVVVVVVVVVVVVVVVVVVTEFNRTMuMTAwVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVV//NAxKQAAANIAAAAAFVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVX/80LEowAAA0gAAAAAVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVVU=';

  function fire(name, detail) { document.dispatchEvent(new CustomEvent('ask:' + name, { detail: detail })); }

  // ---------- answer audio ----------
  var player = new Audio();
  player.preload = 'auto';
  var unlocked = false, currentId = null, retries = 0;

  function unlock() {
    if (unlocked) return;
    unlocked = true;
    try {
      player.src = SILENT;
      var p = player.play();
      if (p && p.catch) p.then(function () { if (player.src.indexOf('data:') === 0) player.pause(); }).catch(function () { unlocked = false; });
    } catch (e) { unlocked = false; }
  }

  function pauseOthers() {
    var media = document.querySelectorAll('audio, video');
    for (var i = 0; i < media.length; i++) if (media[i] !== player && !media[i].paused) media[i].pause();
  }

  function urlFor(id) { return '/r/' + encodeURIComponent(T) + '/qa/' + id + '.mp3'; }

  function audioState(state) { if (currentId != null) fire('audio', { id: currentId, state: state }); }

  function playAnswer(id, url) {
    pauseOthers();
    if (currentId !== id || !player.src || player.src.indexOf('data:') === 0) {
      if (currentId != null && currentId !== id && !player.paused) player.pause();
      currentId = id; retries = 0;
      player.src = url || urlFor(id);
    }
    audioState('loading');
    var p = player.play();
    if (p && p.catch) p.catch(function (err) {
      if (err && err.name === 'NotAllowedError') audioState('blocked');
      else if (err && err.name !== 'AbortError') audioState('error');
    });
  }

  player.addEventListener('playing', function () { if (player.src.indexOf('data:') !== 0) audioState('playing'); });
  player.addEventListener('pause', function () { if (!player.ended && player.src.indexOf('data:') !== 0) audioState('paused'); });
  player.addEventListener('ended', function () { if (player.src.indexOf('data:') !== 0) audioState('ended'); });
  player.addEventListener('error', function () {
    if (!player.src || player.src.indexOf('data:') === 0 || currentId == null) return;
    // The server holds the request until the voice is ready; a 503 means "try again in a moment".
    if (retries < 3) {
      retries++;
      var id = currentId;
      setTimeout(function () {
        if (currentId !== id) return;
        player.src = urlFor(id) + '?try=' + retries;
        var p = player.play();
        if (p && p.catch) p.catch(function (err) { audioState(err && err.name === 'NotAllowedError' ? 'blocked' : 'error'); });
      }, 3000);
    } else audioState('error');
  });

  function toggle(id, url) {
    if (currentId === id && !player.paused) { player.pause(); return; }
    unlocked = true; // called from a tap
    playAnswer(id, url);
  }

  function stopAudio() { if (!player.paused) player.pause(); }

  // ---------- sending ----------
  var seq = 0, inflight = 0;

  function setState(state, extra) {
    var d = { state: state };
    if (extra) for (var k in extra) d[k] = extra[k];
    fire('state', d);
  }

  function send(fd, text, byVoice) {
    var qid = 'q' + (++seq) + '-' + Date.now();
    fire('question', { qid: qid, text: text || '', byVoice: !!byVoice });
    inflight++;
    setState('sending');
    var ctrl = window.AbortController ? new AbortController() : null;
    var timer = setTimeout(function () { if (ctrl) ctrl.abort(); }, 90000);
    var done = function () {
      clearTimeout(timer);
      inflight--;
      if (inflight <= 0) { inflight = 0; if (!rec || rec.state !== 'recording') setState('idle'); }
    };
    return fetch('/r/' + encodeURIComponent(T) + '/ask', { method: 'POST', body: fd, signal: ctrl ? ctrl.signal : undefined })
      .then(function (r) {
        return r.json().catch(function () { return {}; }).then(function (j) {
          if (!r.ok) {
            var reason = j.reason || (r.status === 429 ? 'limit' : r.status === 422 ? 'too_short' : 'server');
            fire('failed', { qid: qid, reason: reason, message: SAY[reason] || j.error || SAY.server });
            return;
          }
          fire('answer', { qid: qid, id: j.id, heard_si: j.heard_si || '', answer_si: j.answer_si || '', answer_en: j.answer_en || '',
                            audio: j.audio || urlFor(j.id) });
          playAnswer(j.id, j.audio);
        });
      })
      .catch(function () { fire('failed', { qid: qid, reason: 'network', message: SAY.network }); })
      .then(done, done);
  }

  function sendText(text) {
    text = (text || '').trim();
    if (!text) return;
    unlock();
    var fd = new FormData();
    fd.append('text', text);
    return send(fd, text, false);
  }

  // ---------- recording ----------
  var rec = null, stream = null, chunks = [], t0 = 0, tick = null, cancelled = false, starting = false;
  var actx = null, meterTimer = null;

  function pickType() {
    var c = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg;codecs=opus'];
    if (!window.MediaRecorder || !MediaRecorder.isTypeSupported) return '';
    for (var i = 0; i < c.length; i++) if (MediaRecorder.isTypeSupported(c[i])) return c[i];
    return '';
  }

  function startMeter() {
    try {
      if (!actx || !stream) return;
      var src = actx.createMediaStreamSource(stream), an = actx.createAnalyser();
      an.fftSize = 512;
      src.connect(an);
      var buf = new Uint8Array(an.fftSize);
      meterTimer = setInterval(function () {
        an.getByteTimeDomainData(buf);
        var sum = 0;
        for (var i = 0; i < buf.length; i++) { var v = (buf[i] - 128) / 128; sum += v * v; }
        var level = Math.min(1, Math.sqrt(sum / buf.length) * 4);
        setState('recording', { seconds: Math.floor((Date.now() - t0) / 1000), level: level });
      }, 100);
    } catch (e) { /* the level is decoration only */ }
  }

  function cleanup() {
    clearInterval(tick); tick = null;
    clearInterval(meterTimer); meterTimer = null;
    if (stream) stream.getTracks().forEach(function (t) { t.stop(); }); // releases the mic so playback uses the speaker
    stream = null;
    if (actx) { try { actx.close(); } catch (e) {} actx = null; }
  }

  function startRec() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || !window.MediaRecorder) {
      fire('failed', { reason: 'no_mic', message: SAY.no_mic });
      return;
    }
    unlock();
    stopAudio();
    pauseOthers();
    try { var AC = window.AudioContext || window.webkitAudioContext; if (AC) { actx = new AC(); if (actx.resume) actx.resume(); } } catch (e) { actx = null; }
    starting = true;
    navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } })
      .then(function (s) {
        starting = false;
        stream = s;
        var type = pickType();
        try { rec = type ? new MediaRecorder(s, { mimeType: type }) : new MediaRecorder(s); } catch (e) { rec = new MediaRecorder(s); }
        chunks = []; cancelled = false;
        rec.ondataavailable = function (e) { if (e.data && e.data.size) chunks.push(e.data); };
        rec.onstop = onStop;
        rec.start();
        t0 = Date.now();
        setState('recording', { seconds: 0, level: 0 });
        tick = setInterval(function () {
          var secs = (Date.now() - t0) / 1000;
          if (!meterTimer) setState('recording', { seconds: Math.floor(secs) });
          if (secs >= MAX_SECONDS) stopRec();
        }, 1000);
        startMeter();
      })
      .catch(function () {
        starting = false;
        cleanup();
        fire('failed', { reason: 'no_mic', message: SAY.mic_denied });
        setState('idle');
      });
  }

  function onStop() {
    var secs = (Date.now() - t0) / 1000;
    var type = (rec && rec.mimeType) || (chunks[0] && chunks[0].type) || 'audio/webm';
    cleanup();
    if (!inflight) setState('idle'); else setState('sending');
    if (cancelled) return;
    var blob = new Blob(chunks, { type: type });
    chunks = [];
    if (secs < MIN_SECONDS || blob.size < 1000) {
      fire('failed', { reason: 'too_short', message: SAY.too_short });
      return;
    }
    var ext = type.indexOf('mp4') >= 0 ? 'm4a' : type.indexOf('ogg') >= 0 ? 'ogg' : 'webm';
    var fd = new FormData();
    fd.append('audio_file', blob, 'question.' + ext);
    send(fd, '', true);
  }

  function stopRec() { if (rec && rec.state === 'recording') rec.stop(); }
  function cancelRec() { if (rec && rec.state === 'recording') { cancelled = true; rec.stop(); } }

  function toggleMic() {
    if (rec && rec.state === 'recording') { stopRec(); return; }
    if (starting) return;
    startRec();
  }

  // ---------- wiring ----------
  document.addEventListener('submit', function (e) {
    var f = e.target.closest && e.target.closest('[data-ask-form]');
    if (!f) return;
    e.preventDefault();
    var inp = f.querySelector('[name=text]');
    var t = inp ? inp.value : '';
    if (!t.trim()) return;
    if (inp) { inp.value = ''; inp.dispatchEvent(new Event('input', { bubbles: true })); }
    sendText(t);
  });
  document.addEventListener('click', function (e) {
    var m = e.target.closest && e.target.closest('[data-ask-mic]');
    if (m) {
      e.preventDefault();
      // words in the box: the button is a send arrow and sends them; an empty box: it records
      var f = m.closest('[data-ask-form]'), inp = f && f.querySelector('[name=text]');
      if (inp && inp.value.trim() && !(rec && rec.state === 'recording')) {
        var t = inp.value; inp.value = '';
        inp.dispatchEvent(new Event('input', { bubbles: true }));
        sendText(t);
        return;
      }
      toggleMic();
      return;
    }
    var c = e.target.closest && e.target.closest('[data-ask-cancel]');
    if (c) { e.preventDefault(); cancelRec(); }
  });
  document.addEventListener('visibilitychange', function () { if (document.hidden) cancelRec(); });

  function key() { return currentId != null && player.src && player.src.indexOf('data:') !== 0 ? 'qa:' + currentId : null; }

  window.Ask = { play: toggle, stopAudio: stopAudio, send: sendText, toggleMic: toggleMic, cancel: cancelRec, media: player, key: key };
})();
