/* Word-search gameplay: grid rendering, selection (click or drag), timer, hints, pause. */
(() => {
  const root = document.getElementById('game-root');
  if (!root) return;

  const gameId = root.dataset.gameId;
  const base = `/api/game/${gameId}`;
  const $ = (id) => document.getElementById(id);
  const el = {
    grid: $('grid'), timer: $('timer'), timerChip: $('timer-chip'), score: $('score'),
    found: $('found-count'), banner: $('banner'), bannerText: $('banner-text'),
    bannerIcon: $('banner-icon'), bannerStreak: $('banner-streak'),
    selWord: $('selection-word'), clear: $('btn-clear'), submit: $('btn-submit'),
    list: $('word-list'), wordCount: $('word-count'), hint: $('btn-hint'), hintLeft: $('hint-left'),
    pause: $('btn-pause'), resume: $('btn-resume'), overlay: $('pause-overlay'),
    exit: $('btn-exit'), restart: $('btn-restart'), difficulty: $('btn-difficulty'),
    dialog: $('confirm-dialog'), dTitle: $('confirm-title'), dText: $('confirm-text'), dOk: $('confirm-ok'),
  };
  const ICONS = {
    check: '<svg class="icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><path d="m9 12 2 2 4-4"/></svg>',
    bulb: '<svg class="icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M15 14c.2-1 .7-1.7 1.5-2.5 1-.9 1.5-2.2 1.5-3.5A6 6 0 0 0 6 8c0 1 .2 2.2 1.5 3.5.7.7 1.3 1.5 1.5 2.5"/><path d="M9 18h6"/><path d="M10 22h4"/></svg>',
    alert: '<svg class="icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="12" x2="12" y1="8" y2="12"/><line x1="12" x2="12.01" y1="16" y2="16"/></svg>',
  };

  let size = 0;
  let letters = [];       // letters[r][c]
  let cells = [];         // cells[r][c] -> button element
  let words = [];         // [{id, length, pattern, found, word}]
  let sel = null;         // {start:[r,c], end:[r,c]}
  let drag = null;
  let deadline = 0;       // performance.now() timestamp when time runs out
  let timerId = null;
  let paused = false;
  let busy = false;
  let ended = false;
  let hintTimer = null;
  let skipSync = false;

  const same = (a, b) => a[0] === b[0] && a[1] === b[1];
  const collinear = (a, b) => {
    const dr = b[0] - a[0], dc = b[1] - a[1];
    return dr === 0 || dc === 0 || Math.abs(dr) === Math.abs(dc);
  };
  function lineCells(a, b) {
    if (!collinear(a, b)) return [a];
    const steps = Math.max(Math.abs(b[0] - a[0]), Math.abs(b[1] - a[1]));
    const sr = Math.sign(b[0] - a[0]), sc = Math.sign(b[1] - a[1]);
    return Array.from({ length: steps + 1 }, (_, i) => [a[0] + sr * i, a[1] + sc * i]);
  }
  const fmt = (s) => {
    s = Math.max(0, Math.ceil(s));
    return String(Math.floor(s / 60)).padStart(2, '0') + ':' + String(s % 60).padStart(2, '0');
  };

  /* ---------- rendering ---------- */
  function buildGrid() {
    el.grid.innerHTML = '';
    el.grid.style.setProperty('--n', size);
    cells = [];
    for (let r = 0; r < size; r++) {
      cells.push([]);
      for (let c = 0; c < size; c++) {
        const b = document.createElement('button');
        b.type = 'button';
        b.className = 'cell';
        b.textContent = letters[r][c];
        b.dataset.r = r;
        b.dataset.c = c;
        b.tabIndex = r === 0 && c === 0 ? 0 : -1;
        b.setAttribute('role', 'gridcell');
        b.setAttribute('aria-label', `Row ${r + 1}, column ${c + 1}, letter ${letters[r][c]}`);
        el.grid.appendChild(b);
        cells[r].push(b);
      }
    }
  }

  function renderWords() {
    const ordered = [...words.filter((w) => w.found), ...words.filter((w) => !w.found)];
    el.list.innerHTML = '';
    ordered.forEach((w) => {
      const li = document.createElement('li');
      li.className = 'word-row' + (w.found ? ' found' : '') + (w.flash ? ' flash' : '');
      li.dataset.id = w.id;
      if (w.found) {
        li.innerHTML = `<span>${w.word}</span>${ICONS.check}`;
      } else {
        li.innerHTML = `<span class="pattern">${w.pattern}</span><small>${w.length} letters</small>`;
      }
      el.list.appendChild(li);
      w.flash = false;
    });
    el.wordCount.textContent = `${words.length} Target Words`;
  }

  function renderSelection() {
    const chosen = sel ? lineCells(sel.start, sel.end) : [];
    const keys = new Set(chosen.map(([r, c]) => `${r},${c}`));
    cells.forEach((row, r) => row.forEach((b, c) => b.classList.toggle('sel', keys.has(`${r},${c}`))));
    const text = chosen.map(([r, c]) => letters[r][c]).join('');
    el.selWord.textContent = text || '—';
    el.selWord.classList.toggle('empty', !text);
    el.submit.disabled = chosen.length < 3 || busy || paused;
  }

  function paintFound(coords) {
    coords.forEach(([r, c]) => cells[r][c].classList.add('found'));
  }

  function setBanner(kind, message, streak) {
    const map = { info: ['banner-info', ICONS.bulb], success: ['banner-success', ICONS.check], error: ['banner-error', ICONS.alert] };
    el.banner.className = `banner ${map[kind][0]}`;
    el.bannerIcon.innerHTML = map[kind][1];
    el.bannerText.textContent = message;
    if (streak && streak > 1) {
      el.bannerStreak.hidden = false;
      el.bannerStreak.textContent = `Streak ×${streak}`;
    } else {
      el.bannerStreak.hidden = true;
    }
  }

  function applySummary(s) {
    el.score.textContent = Number(s.score).toLocaleString('en-US');
    el.found.textContent = `${s.found} / ${s.total}`;
    el.hintLeft.textContent = `${s.hints_left} remaining`;
    el.hint.disabled = s.hints_left <= 0;
  }

  /* ---------- timer ---------- */
  function startTimer(seconds) {
    deadline = performance.now() + seconds * 1000;
    clearInterval(timerId);
    tick();
    timerId = setInterval(tick, 200);
  }
  function stopTimer() { clearInterval(timerId); timerId = null; }
  function tick() {
    if (paused || ended) return;
    const left = (deadline - performance.now()) / 1000;
    el.timer.textContent = fmt(left);
    el.timerChip.classList.toggle('low', left <= 30);
    if (left <= 0) onTimeUp();
  }
  async function onTimeUp() {
    if (ended) return;
    stopTimer();
    try {
      const r = await WW.api(`${base}/timeout`, { method: 'POST' });
      if (r.redirect) { ended = true; location.href = r.redirect; return; }
      startTimer(r.remaining);          // server says there is still time: resync
    } catch (e) {
      setTimeout(onTimeUp, 1000);
    }
  }

  /* ---------- selection input ---------- */
  const cellAt = (node) => {
    const b = node && node.closest && node.closest('.cell');
    return b ? [Number(b.dataset.r), Number(b.dataset.c)] : null;
  };

  function clickCell(c) {
    if (!sel) sel = { start: c, end: c };
    else if (same(sel.start, c) && same(sel.end, c)) sel = null;
    else if (!same(sel.start, c) && collinear(sel.start, c)) sel = { start: sel.start, end: c };
    else sel = { start: c, end: c };
    WW.sound.play('click');
    renderSelection();
  }

  el.grid.addEventListener('pointerdown', (e) => {
    if (busy || paused || ended) return;
    const c = cellAt(e.target);
    if (!c) return;
    e.preventDefault();
    drag = { start: c, last: c, moved: false };
    el.grid.setPointerCapture(e.pointerId);
  });
  el.grid.addEventListener('pointermove', (e) => {
    if (!drag) return;
    const c = cellAt(document.elementFromPoint(e.clientX, e.clientY));
    if (!c || same(c, drag.last) || !collinear(drag.start, c)) return;
    drag.last = c;
    drag.moved = true;
    sel = { start: drag.start, end: c };
    renderSelection();
  });
  el.grid.addEventListener('pointerup', () => {
    if (!drag) return;
    const d = drag;
    drag = null;
    if (!d.moved) clickCell(d.start);
    else WW.sound.play('click');
  });
  el.grid.addEventListener('pointercancel', () => { drag = null; });

  // Keyboard: arrows move focus, Enter/Space (native button click) selects a cell.
  el.grid.addEventListener('click', (e) => {
    if (e.detail !== 0) return;               // mouse/touch clicks are handled by pointer events
    const c = cellAt(e.target);
    if (c && !busy && !paused) clickCell(c);
  });
  el.grid.addEventListener('keydown', (e) => {
    const c = cellAt(e.target);
    const moves = { ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1] };
    if (!c || !moves[e.key]) return;
    e.preventDefault();
    const r = Math.min(size - 1, Math.max(0, c[0] + moves[e.key][0]));
    const k = Math.min(size - 1, Math.max(0, c[1] + moves[e.key][1]));
    cells[c[0]][c[1]].tabIndex = -1;
    cells[r][k].tabIndex = 0;
    cells[r][k].focus();
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && !el.dialog.open) clearSelection();
  });

  function clearSelection() { sel = null; renderSelection(); }
  el.clear.addEventListener('click', clearSelection);

  /* ---------- actions ---------- */
  async function submitWord() {
    if (!sel || busy || paused || ended) return;
    const chosen = lineCells(sel.start, sel.end);
    if (chosen.length < 3) { setBanner('error', 'Select at least 3 letters in a straight line.'); return; }
    busy = true;
    renderSelection();
    try {
      const r = await WW.api(`${base}/submit`, { method: 'POST', body: { start: sel.start, end: sel.end } });
      if (r.redirect && !r.correct) { ended = true; location.href = r.redirect; return; }
      applySummary(r);
      if (r.correct) {
        paintFound(r.cells);
        const w = words.find((x) => x.id === r.word_id);
        if (w) { w.found = true; w.word = r.word; w.flash = true; }
        renderWords();
        setBanner('success', `Great find! "${r.word}" discovered (+${r.points} pts).`, r.streak);
        WW.sound.play(r.finished ? 'win' : 'ok');
        sel = null;
        if (r.finished) {
          ended = true;
          stopTimer();
          setTimeout(() => { location.href = r.redirect; }, 1100);
          return;
        }
      } else {
        setBanner('error', "That's not one of the hidden words. Your streak was reset.");
        WW.sound.play('bad');
        chosen.forEach(([rr, cc]) => {
          cells[rr][cc].classList.remove('shake');
          void cells[rr][cc].offsetWidth;
          cells[rr][cc].classList.add('shake');
        });
        setTimeout(clearSelection, 380);
      }
    } catch (e) {
      setBanner('error', e.message);
    } finally {
      busy = false;
      renderSelection();
    }
  }
  el.submit.addEventListener('click', submitWord);

  el.hint.addEventListener('click', async () => {
    if (busy || paused || ended) return;
    busy = true;
    try {
      const r = await WW.api(`${base}/hint`, { method: 'POST' });
      applySummary(r);
      const [row, col] = r.cell;
      cells.flat().forEach((b) => b.classList.remove('hint'));
      cells[row][col].classList.add('hint');
      clearTimeout(hintTimer);
      hintTimer = setTimeout(() => cells[row][col].classList.remove('hint'), 4000);
      setBanner('info', `Hint: a ${r.length}-letter word starts at the highlighted tile (−${r.penalty} pts).`);
      WW.sound.play('hint');
    } catch (e) {
      setBanner('error', e.message);
    } finally {
      busy = false;
    }
  });

  async function setPaused(next) {
    try {
      const r = await WW.api(`${base}/${next ? 'pause' : 'resume'}`, { method: 'POST' });
      if (r.redirect) { location.href = r.redirect; return; }
      paused = next;
      el.overlay.hidden = !next;
      el.pause.querySelector('span').textContent = next ? 'Resume Game' : 'Pause Game';
      if (next) { stopTimer(); el.timer.textContent = fmt(r.remaining); }
      else startTimer(r.remaining);
      renderSelection();
    } catch (e) {
      WW.toast(e.message, 'error');
    }
  }
  el.pause.addEventListener('click', () => setPaused(!paused));
  el.resume.addEventListener('click', () => setPaused(false));

  function confirmDialog({ title, text, ok }, action) {
    el.dTitle.textContent = title;
    el.dText.textContent = text;
    el.dOk.textContent = ok;
    el.dialog.returnValue = '';
    el.dialog.onclose = async () => {
      if (el.dialog.returnValue !== 'confirm') return;
      try {
        const r = await WW.api(`${base}/${action}`, { method: 'POST' });
        ended = true;
        location.href = r.redirect;
      } catch (e) { WW.toast(e.message, 'error'); }
    };
    el.dialog.showModal();
  }
  el.exit.addEventListener('click', () => confirmDialog(
    { title: 'Exit this game?', text: 'Your progress in this round will be lost and it will not count toward your score.', ok: 'Exit Game' }, 'abandon'));
  el.difficulty.addEventListener('click', () => confirmDialog(
    { title: 'Change difficulty?', text: 'This round will end without a score so you can pick a new level.', ok: 'Change Level' }, 'abandon'));
  el.restart.addEventListener('click', () => confirmDialog(
    { title: 'Restart this game?', text: 'You will get a brand-new puzzle at the same difficulty and the current round will be discarded.', ok: 'Restart' }, 'restart'));

  /* ---------- boot ---------- */
  async function load() {
    try {
      const s = await WW.api(`${base}/state`);
      if (s.redirect) { location.href = s.redirect; return; }
      size = s.size;
      letters = s.grid;
      words = s.words;
      buildGrid();
      words.forEach((w) => { if (w.found) paintFound(w.cells); });
      renderWords();
      applySummary(s);
      renderSelection();
      if (s.streak > 1) setBanner('info', 'Welcome back — keep your streak going!', s.streak);
      paused = s.paused;
      el.overlay.hidden = !paused;
      if (paused) { el.pause.querySelector('span').textContent = 'Resume Game'; el.timer.textContent = fmt(s.remaining); }
      else startTimer(s.remaining);
    } catch (e) {
      setBanner('error', e.message);
    }
  }
  load();
})();
