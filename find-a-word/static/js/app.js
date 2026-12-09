/* Shared helpers: CSRF-aware fetch, toasts, sound effects, bell button. */
window.WW = (() => {
  const csrf = document.querySelector('meta[name="csrf-token"]')?.content || '';

  async function api(url, { method = 'GET', body } = {}) {
    const res = await fetch(url, {
      method,
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf, Accept: 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    let data = null;
    try { data = await res.json(); } catch (_) { /* non-JSON response */ }
    if (!res.ok) {
      const err = new Error((data && (data.error || data.message)) || 'Something went wrong.');
      err.status = res.status;
      err.data = data;
      throw err;
    }
    return data;
  }

  let toastTimer;
  function toast(message, kind = '') {
    const el = document.getElementById('toast');
    if (!el) return;
    el.textContent = message;
    el.className = `toast show ${kind}`;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.className = 'toast'; }, 2600);
  }

  // Tiny synthesized sound effects (no audio files needed).
  const sound = (() => {
    let ctx = null;
    const enabled = () => document.body.dataset.sound === '1';
    function tone(freq, dur, type = 'sine', delay = 0, vol = 0.07) {
      const t = ctx.currentTime + delay;
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = type;
      osc.frequency.value = freq;
      gain.gain.setValueAtTime(vol, t);
      gain.gain.exponentialRampToValueAtTime(0.0001, t + dur);
      osc.connect(gain).connect(ctx.destination);
      osc.start(t);
      osc.stop(t + dur + 0.02);
    }
    const effects = {
      click: () => tone(660, 0.05, 'triangle', 0, 0.05),
      ok: () => { tone(523, 0.12, 'sine'); tone(659, 0.12, 'sine', 0.09); tone(784, 0.2, 'sine', 0.18); },
      bad: () => tone(170, 0.2, 'sawtooth', 0, 0.04),
      hint: () => tone(880, 0.14, 'sine'),
      win: () => [523, 659, 784, 1047].forEach((f, i) => tone(f, 0.22, 'sine', i * 0.12)),
    };
    return {
      play(name) {
        if (!enabled()) return;
        try {
          ctx = ctx || new (window.AudioContext || window.webkitAudioContext)();
          if (ctx.state === 'suspended') ctx.resume();
          effects[name] && effects[name]();
        } catch (_) { /* audio unavailable */ }
      },
    };
  })();

  document.getElementById('bell')?.addEventListener('click', () => toast('You have no new notifications.'));

  return { api, toast, sound };
})();
