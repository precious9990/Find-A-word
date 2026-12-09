/* Results page: count the final score up from zero. */
(() => {
  const el = document.getElementById('final-score');
  if (!el || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  const target = Number(el.dataset.value) || 0;
  const start = performance.now();
  const duration = 900;
  (function frame(now) {
    const t = Math.min(1, (now - start) / duration);
    const eased = 1 - Math.pow(1 - t, 3);
    el.textContent = Math.round(target * eased).toLocaleString('en-US');
    if (t < 1) requestAnimationFrame(frame);
  })(start);
})();
