(function () {
  var sb = document.getElementById('dashboard-sidebar'), bd = document.getElementById('sidebar-backdrop');
  function setOpen(o) { if (sb) sb.classList.toggle('is-open', o); if (bd) bd.classList.toggle('is-open', o); }
  [['sidebar-open-btn', true], ['sidebar-close-btn', false]].forEach(function (p) {
    var el = document.getElementById(p[0]); if (el) el.addEventListener('click', function () { setOpen(p[1]); });
  });
  if (bd) bd.addEventListener('click', function () { setOpen(false); });
  var nb = document.getElementById('notif-toggle-btn'), np = document.getElementById('notif-popover');
  if (nb && np) {
    nb.addEventListener('click', function (e) { e.stopPropagation(); nb.setAttribute('aria-expanded', np.classList.toggle('is-open')); });
    document.addEventListener('click', function (e) { if (!np.contains(e.target)) { np.classList.remove('is-open'); nb.setAttribute('aria-expanded', 'false'); } });
  }
})();
