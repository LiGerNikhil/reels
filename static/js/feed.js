/* NWX Reels: autoplay-in-view, capture viewer location when a reel plays. */
(function () {
  'use strict';

  var cfg = window.NWX || {};
  var CONSENT_KEY = 'nwx_visit_location';
  var consent = null;
  try { consent = localStorage.getItem(CONSENT_KEY); } catch (e) {}
  var gate = document.getElementById('gate');
  var toastEl = document.getElementById('toast');
  var reels = Array.prototype.slice.call(document.querySelectorAll('.reel'));
  var tracked = {};          // reel ids already reported in this page load
  var soundOn = false;       // global mute state (starts muted for autoplay)
  var ready = consent === 'yes' || consent === 'no';

  function getCookie(name) {
    var m = document.cookie.match('(?:^|; )' + name + '=([^;]*)');
    return m ? decodeURIComponent(m[1]) : '';
  }

  function toast(msg) {
    toastEl.textContent = msg;
    toastEl.classList.add('show');
    clearTimeout(toast.t);
    toast.t = setTimeout(function () { toastEl.classList.remove('show'); }, 2600);
  }

  /* ----- geolocation ----- */
  function getPosition() {
    return new Promise(function (resolve) {
      if (!('geolocation' in navigator)) { return resolve({ status: 'unavailable' }); }
      navigator.geolocation.getCurrentPosition(
        function (pos) {
          resolve({
            status: 'granted',
            lat: pos.coords.latitude,
            lng: pos.coords.longitude,
            accuracy: pos.coords.accuracy
          });
        },
        function (err) { resolve({ status: err && err.code === 1 ? 'denied' : 'unavailable' }); },
        { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 }
      );
    });
  }

  function send(payload) {
    return fetch(cfg.trackUrl, {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': getCookie('csrftoken') },
      body: JSON.stringify(payload)
    }).catch(function () { /* never break playback */ });
  }

  function trackPlay(reelEl) {
    var id = reelEl.dataset.reelId;
    if (tracked[id]) { return; }
    tracked[id] = true;
    if (consent !== 'yes') {
      send({ reel_id: id, status: 'skipped' });
      return;
    }
    getPosition().then(function (positionStatus) {
      var body = { reel_id: id, status: positionStatus.status };
      if (positionStatus.status === 'granted') {
        body.lat = positionStatus.lat;
        body.lng = positionStatus.lng;
        body.accuracy = positionStatus.accuracy;
      }
      send(body).then(function () {
        if (positionStatus.status === 'granted') { toast('Precise visit location captured'); }
      });
    });
  }

  /* ----- playback ----- */
  function stageOf(el) { return el.querySelector('.stage'); }
  function videoOf(el) { return el.querySelector('video'); }

  function applySound(v, stage) {
    v.muted = !soundOn;
    stage.classList.toggle('sound', soundOn);
  }

  function playReel(el) {
    var v = videoOf(el), stage = stageOf(el);
    applySound(v, stage);
    var p = v.play();
    if (p && p.catch) { p.catch(function () { stage.classList.add('paused'); }); }
  }

  reels.forEach(function (el, i) {
    var v = videoOf(el), stage = stageOf(el), bar = el.querySelector('.progress i');
    el.classList.add('reveal');
    el.style.animationDelay = Math.min(i * 90, 360) + 'ms';

    v.addEventListener('play', function () { stage.classList.remove('paused'); trackPlay(el); });
    v.addEventListener('pause', function () { if (!v.ended) { stage.classList.add('paused'); } });
    v.addEventListener('timeupdate', function () {
      if (v.duration) { bar.style.width = (v.currentTime / v.duration * 100) + '%'; }
    });

    stage.addEventListener('click', function (e) {
      if (e.target.closest('.mute')) { return; }
      if (v.paused) { playReel(el); } else { v.pause(); }
    });

    el.querySelector('.mute').addEventListener('click', function () {
      soundOn = !soundOn;
      reels.forEach(function (r) { applySound(videoOf(r), stageOf(r)); });
    });

    el.querySelector('.share').addEventListener('click', function () {
      var data = { title: el.dataset.title, text: el.dataset.title + ' \u2013 NWX Global Services', url: location.href };
      if (navigator.share) { navigator.share(data).catch(function () {}); }
      else if (navigator.clipboard) { navigator.clipboard.writeText(location.href).then(function () { toast('Link copied'); }); }
    });
  });

  var io = null;
  if ('IntersectionObserver' in window) {
    io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        var el = en.target, v = videoOf(el);
        if (en.isIntersecting && en.intersectionRatio >= 0.6) {
          if (ready) { playReel(el); }
        } else if (!v.paused) {
          v.pause();
        }
      });
    }, { threshold: [0, 0.6, 1] });
    reels.forEach(function (el) { io.observe(el); });
  }

  function start() {
    ready = true;
    // play whichever reel is currently in view
    var best = null, bestRatio = 0;
    reels.forEach(function (el) {
      var r = el.getBoundingClientRect(), h = window.innerHeight;
      var visible = Math.max(0, Math.min(r.bottom, h) - Math.max(r.top, 0)) / r.height;
      if (visible > bestRatio) { bestRatio = visible; best = el; }
    });
    if (best && bestRatio >= 0.5) { playReel(best); }
  }

  /* ----- visit location gate ----- */
  var visitGate = document.getElementById('visit-gate');

  function chooseVisit(value) {
    consent = value;
    try { localStorage.setItem(CONSENT_KEY, value); } catch (e) {}
    visitGate.hidden = true;
    start();
  }

  if (visitGate && reels.length) {
    document.getElementById('visit-allow').addEventListener('click', function () {
      consent = 'yes';
      try { localStorage.setItem(CONSENT_KEY, 'yes'); } catch (e) {}
      visitGate.hidden = true;
      getPosition().then(start);
    });
    document.getElementById('visit-without').addEventListener('click', function () { chooseVisit('no'); });
    if (consent !== 'yes' && consent !== 'no') { visitGate.hidden = false; }
  }

  /* ----- download location gate ----- */
  var downloadGate = document.getElementById('download-gate');
  var pendingDownload = null;

  function trackDownload(reelEl, positionStatus) {
    var body = { reel_id: reelEl.dataset.reelId, status: positionStatus.status };
    if (positionStatus.status === 'granted') {
      body.lat = positionStatus.lat;
      body.lng = positionStatus.lng;
      body.accuracy = positionStatus.accuracy;
    }
    return fetch(cfg.trackDownloadUrl, {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': getCookie('csrftoken') },
      body: JSON.stringify(body)
    }).catch(function () {});
  }

  function beginDownload(reelEl, positionStatus) {
    trackDownload(reelEl, positionStatus).then(function () {
      window.location.href = reelEl.dataset.downloadUrl;
    });
  }

  reels.forEach(function (el) {
    el.querySelector('.download').addEventListener('click', function () {
      pendingDownload = el;
      document.getElementById('download-gate-copy').textContent = 'Download "' + el.dataset.title + '" with your choice for this download only. Chrome will show a location prompt only after you allow.';
      downloadGate.hidden = false;
    });
  });

  document.getElementById('download-allow').addEventListener('click', function () {
    if (!pendingDownload) { return; }
    var reelEl = pendingDownload;
    pendingDownload = null;
    downloadGate.hidden = true;
    getPosition().then(function (positionStatus) {
      beginDownload(reelEl, positionStatus);
      if (positionStatus.status === 'granted') { toast('Location captured for download'); }
    });
  });

  document.getElementById('download-cancel').addEventListener('click', function () {
    pendingDownload = null;
    downloadGate.hidden = true;
  });
})();
