(function () {
  var t = document.querySelector('[data-mobile-toggle]'), m = document.querySelector('[data-mobile-menu]');
  if (t && m) t.addEventListener('click', function () { var o = m.classList.toggle('is-open'); t.setAttribute('aria-expanded', o); });
  document.querySelectorAll('.password-toggle').forEach(function (b) {
    b.addEventListener('click', function () {
      var i = b.parentElement.querySelector('input'), show = i.type === 'password';
      i.type = show ? 'text' : 'password'; b.setAttribute('aria-pressed', show);
      var on = b.querySelector('.icon-eye'), off = b.querySelector('.icon-eye-off');
      if (on) on.style.display = show ? 'none' : ''; if (off) off.style.display = show ? '' : 'none';
    });
  });
  var TEXT = {privacy: ['Privacy Policy', 'Find A Word stores only the details you give us (name, username, email) and your game results. We never sell your data.'],
              terms: ['Terms and Conditions', 'Find A Word is an educational game. Play fairly, keep your password private, and be respectful on the leaderboard.']};
  document.querySelectorAll('[data-legal-modal]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var d = TEXT[btn.getAttribute('data-legal-modal')], el = document.createElement('div');
      el.className = 'modal-backdrop is-open';
      el.innerHTML = '<div class="modal-card"><div class="modal-header"><h2></h2><button type="button" class="modal-close" aria-label="Close">&times;</button></div><p style="padding:0 24px 24px"></p></div>';
      el.querySelector('h2').textContent = d[0]; el.querySelector('p').textContent = d[1];
      el.addEventListener('click', function (e) { if (e.target === el || e.target.classList.contains('modal-close')) el.remove(); });
      document.body.appendChild(el);
    });
  });
})();
