import {Blob5} from './blob.js';
const $ = s => document.querySelector(s),
  code = location.pathname.split('/')[2],
  SECS = 5;
const T = {
  en: {
    title: 'How was it?',
    tap: 'Tap and speak',
    quiet: "Can't talk? Tap a face.",
    live: 'Speak now',
    wait: 'Allow the mic',
    send: 'Sending…',
    thanks: 'Got it. Thank you!',
    note: (s, d) =>
      `You get 5 seconds. Only ${s} hears it. The recording, and your number if you leave one, are deleted after ${d} days.`,
    sent: s => `${s} will hear this.`,
    callq: 'Want a call back? Leave your number.',
    callb: 'Send',
    callok: 'Done. They have your number.',
    share: s => `${s} can post my words online. Not my voice, not my name.`,
    said: {
      staff: 'our staff',
      wait: 'the waiting',
      quality: 'our work',
      price: 'our prices',
      clean: 'cleanliness',
      place: 'the place',
    },
    fixed: (a, b) => [`You told us about ${a}. `, b],
    hear: 'Play my recording',
    google: 'You can also post a review on Google',
    undo: 'Delete what I sent',
    undone: 'Deleted. Nothing was kept.',
    nomic: 'The microphone is blocked here. Tap a face, or open this page in Chrome or Safari.',
    fail: "That didn't send. Check your internet and tap again.",
    short: 'Too short. Tap and speak again.',
    happy: 'Happy',
    mixed: 'Okay',
    unhappy: 'Unhappy',
    other: 'हिंदी',
  },
  hi: {
    title: 'कैसा रहा?',
    tap: 'दबाइए और बोलिए',
    quiet: 'बोल नहीं सकते? चेहरा चुनिए।',
    live: 'अब बोलिए',
    wait: 'माइक की अनुमति दीजिए',
    send: 'भेज रहे हैं…',
    thanks: 'मिल गया। धन्यवाद!',
    note: (s, d) => `आपके पास 5 सेकंड हैं। इसे सिर्फ़ ${s} सुनेगा। रिकॉर्डिंग और आपका नंबर ${d} दिन बाद मिटा दिए जाते हैं।`,
    sent: s => `${s} इसे सुनेगा।`,
    callq: 'फ़ोन चाहिए? अपना नंबर छोड़िए।',
    callb: 'भेजिए',
    callok: 'हो गया। नंबर पहुँच गया।',
    share: s => `${s} मेरे शब्द ऑनलाइन डाल सकता है। मेरी आवाज़ या नाम नहीं।`,
    said: {staff: 'स्टाफ', wait: 'इंतज़ार', quality: 'काम', price: 'दाम', clean: 'सफ़ाई', place: 'जगह'},
    fixed: (a, b) => [`आपने ${a} के बारे में बताया। `, b],
    hear: 'मेरी रिकॉर्डिंग सुनिए',
    google: 'आप Google पर भी रिव्यू लिख सकते हैं',
    undo: 'मेरा रिव्यू मिटाइए',
    undone: 'मिटा दिया। कुछ नहीं रखा गया।',
    nomic: 'यहाँ माइक बंद है। चेहरा चुनिए, या यह पेज Chrome या Safari में खोलिए।',
    fail: 'नहीं भेज पाए। इंटरनेट देखकर फिर दबाइए।',
    short: 'बहुत छोटा था। फिर से बोलिए।',
    happy: 'खुश',
    mixed: 'ठीक-ठाक',
    unhappy: 'नाखुश',
    other: 'English',
  },
};
let lang = localStorage.vcLang || (navigator.language.startsWith('hi') ? 'hi' : 'en'),
  info,
  token,
  rec,
  busy = false,
  stateKey = 'tap';
const t = k => T[lang][k];
const K = new URLSearchParams(location.search).get('k') || '';
const PROBLEMS = ['nomic', 'fail', 'short'];
function paint() {
  document.documentElement.lang = lang;
  document.querySelectorAll('[data-t]').forEach(e => (e.textContent = t(e.dataset.t)));
  document.querySelectorAll('[data-l]').forEach(e => e.setAttribute('aria-label', t(e.dataset.l)));
  $('#lang').textContent = t('other');
  $('#mic').setAttribute('aria-label', t('tap'));
  $('#yours').setAttribute('aria-label', t('hear'));
  say(stateKey);
  const q = info?.question || t('title');
  $('#title').textContent = q;
  $('#title').className = q.length > 16 ? 'long' : '';
  if (!info) return;
  $('#shop').textContent = info.shop;
  $('#note').textContent = t('note')(info.shop, info.keep_days);
  $('#sentto').textContent = t('sent')(info.shop);
  $('#sharet').textContent = t('share')(info.shop);
  const f = info.fixes[0];
  $('#fixed').hidden = !f;
  if (f) {
    const [x, y] = t('fixed')(t('said')[f.topic], f.did),
      b = document.createElement('b');
    b.textContent = y;
    $('#fixed').replaceChildren(x, b);
  }
}
// Problems get their own line, so the button always says what tapping it does.
const say = k => {
  stateKey = k;
  const bad = PROBLEMS.includes(k);
  $('#state').textContent = t(bad ? 'tap' : k);
  $('#problem').textContent = bad ? t(k) : '';
};
const step = s =>
  fetch(`/api/r/${code}/step`, {
    method: 'POST',
    keepalive: true,
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({step: s}),
  }).catch(() => {});
const show = id => ['ask', 'done', 'gone'].forEach(x => ($('#' + x).hidden = x !== id));
document.querySelectorAll('[data-face]').forEach((b, i) => {
  b.className = b.dataset.face;
  b.innerHTML = Blob5.svg(b.dataset.face, '', i + 3);
});

// The character: calm when idle, its outline follows the voice while recording.
const CALM = Blob5.levels('', 5),
  body = $('#body');
let voice = [];
const rest = () => {
  body.setAttribute('d', Blob5.outline(CALM, 68));
  $('#still').toggleAttribute('hidden', false);
  $('#mouth').toggleAttribute('hidden', true);
};
$('#ticks').innerHTML = [0, 1, 2, 3, 4]
  .map(i => {
    const p = x => {
      const a = ((x * 72 - 90) * Math.PI) / 180;
      return `${(100 + 103 * Math.cos(a)).toFixed(1)} ${(100 + 103 * Math.sin(a)).toFixed(1)}`;
    };
    return `<path d="M${p(i + 0.1)}A103 103 0 0 1 ${p(i + 0.9)}"/>`;
  })
  .join('');
const ticks = [...$('#ticks').children];
rest();
$('#lang').onclick = () => {
  lang = localStorage.vcLang = lang === 'en' ? 'hi' : 'en';
  paint();
};

async function send(form, blob, mood) {
  if (K) form.append('k', K);
  say('send');
  try {
    const r = await fetch('/api/r/' + code, {method: 'POST', body: form}),
      j = await r.json();
    if (!r.ok) {
      if (r.status === 429) {
        say('tap');
        $('#problem').textContent = j.detail;
        return;
      }
      throw 0;
    }
    token = j.token;
    if (blob) {
      $('#play').src = URL.createObjectURL(blob);
    }
    const top = Math.max(0.02, ...voice);
    $('#yours').className = mood || '';
    $('#yours').innerHTML = Blob5.svg(
      mood || 'none',
      blob ? voice.map(x => Math.round((9 * x) / top)).join('') : '',
      5,
    );
    $('#yours').disabled = !blob;
    $('#sharebox').hidden = !blob;
    if (info.google_url) {
      $('#google').hidden = false;
      $('#google a').href = info.google_url;
    } // shown to everyone, whatever they said
    show('done');
  } catch {
    say('fail');
  }
}
$('#mic').onclick = async () => {
  if (rec) return rec.stop();
  if (busy) return;
  busy = true;
  let stream;
  try {
    if (!navigator.mediaDevices || !window.MediaRecorder) throw 0;
    say('wait');
    stream = await navigator.mediaDevices.getUserMedia({
      audio: {echoCancellation: true, noiseSuppression: true, channelCount: 1},
    });
    const type = ['audio/webm;codecs=opus', 'audio/mp4', 'audio/ogg;codecs=opus'].find(x =>
      MediaRecorder.isTypeSupported(x),
    );
    rec = new MediaRecorder(stream, {...(type && {mimeType: type}), audioBitsPerSecond: 48000});
  } catch {
    stream?.getTracks().forEach(x => x.stop());
    busy = false;
    step('refused');
    say('nomic');
    return;
  }
  const parts = [];
  let t0, raf, timer, ear, buf, ctx;
  voice = Array(Blob5.N).fill(0);
  try {
    ctx = new (window.AudioContext || window.webkitAudioContext)();
    ear = ctx.createAnalyser();
    ear.fftSize = 1024;
    buf = new Uint8Array(1024);
    ctx.createMediaStreamSource(stream).connect(ear);
    ctx.resume();
  } catch {
    ear = null;
  }
  rec.ondataavailable = e => e.data.size && parts.push(e.data);
  rec.onstart = () => {
    t0 = performance.now();
    timer = setTimeout(() => rec?.state === 'recording' && rec.stop(), SECS * 1000);
    say('live');
    step('started');
    $('#mic').classList.add('live');
    $('#still').toggleAttribute('hidden', true);
    $('#mouth').toggleAttribute('hidden', false);
    tick();
  };
  const tick = () => {
    const s = (performance.now() - t0) / 1000;
    let v = 0;
    if (ear) {
      ear.getByteTimeDomainData(buf);
      let e = 0;
      for (const x of buf) e += (x - 128) ** 2;
      v = Math.min(1, Math.pow(Math.sqrt(e / buf.length) / 40, 0.6));
    }
    const i = Math.min(Blob5.N - 1, Math.floor((s / SECS) * Blob5.N));
    voice[i] = Math.max(voice[i], v);
    body.setAttribute(
      'd',
      Blob5.outline(
        voice.map((x, k) => 9 * x + (k === i ? 3 * v : 0)),
        66 + 5 * v,
      ),
    );
    $('#mouth').setAttribute('ry', 3 + 17 * v);
    $('#mouth').setAttribute('rx', 15 - 3 * v);
    ticks.forEach((p, k) => p.classList.toggle('on', s > k));
    $('#state').textContent = `${t('live')} · ${Math.max(1, Math.ceil(SECS - s))}`;
    raf = requestAnimationFrame(tick);
  };
  rec.onstop = async () => {
    const secs = (performance.now() - t0) / 1000,
      blob = new Blob(parts, {type: rec.mimeType || 'audio/webm'});
    clearTimeout(timer);
    cancelAnimationFrame(raf);
    stream.getTracks().forEach(x => x.stop());
    rec = null;
    ctx?.close();
    $('#mic').classList.remove('live');
    ticks.forEach(p => p.classList.remove('on'));
    rest();
    if (secs < 0.6 || !blob.size) say('short');
    else {
      step('recorded');
      const f = new FormData();
      f.append('audio', blob, 'review');
      await send(f, blob);
    }
    busy = false;
  };
  rec.start();
};
document.querySelectorAll('[data-face]').forEach(
  b =>
    (b.onclick = async () => {
      if (busy) return;
      busy = true;
      const f = new FormData();
      f.append('face', b.dataset.face);
      voice = [];
      await send(f, null, b.dataset.face);
      busy = false;
    }),
);
$('#call').onsubmit = async e => {
  e.preventDefault();
  const r = await fetch(`/api/sent/${token}/phone`, {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({phone: $('#phone').value}),
  }).catch(() => null);
  $('#callok').textContent = r?.ok
    ? t('callok')
    : r
      ? (await r.json()).detail?.toString() || t('fail')
      : t('fail');
};
const play = $('#play');
$('#yours').onclick = () => (play.paused ? play.play() : play.pause());
play.onplay = () => $('#yours').classList.add('play');
play.onpause = play.onended = () => $('#yours').classList.remove('play');
$('#share').onchange = async e => {
  const r = await fetch(`/api/sent/${token}/share`, {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({share: e.target.checked}),
  }).catch(() => null);
  if (!r?.ok) e.target.checked = !e.target.checked;
};
$('#undo').onclick = async () => {
  const r = await fetch('/api/sent/' + token, {method: 'DELETE'}).catch(() => null);
  if (r?.ok) {
    $('#gonemsg').textContent = t('undone');
    show('gone');
  }
};
fetch('/api/r/' + code + (K ? '?k=' + encodeURIComponent(K) : ''))
  .then(async r => {
    const j = await r.json();
    if (!r.ok) throw j.detail;
    info = j;
    paint();
    show('ask');
  })
  .catch(e => {
    $('#gonemsg').textContent = typeof e === 'string' ? e : t('fail');
    show('gone');
  });
paint();
