/* Settings page: save via JSON API, live theme preview, inline field errors. */
(() => {
  const form = document.getElementById('settings-form');
  if (!form) return;
  const saveBtn = document.getElementById('save-btn');
  const html = document.documentElement;
  const savedTheme = html.dataset.theme;

  const clearErrors = () => {
    form.querySelectorAll('[data-error-for]').forEach((p) => { p.textContent = ''; });
    form.querySelectorAll('input.has-error').forEach((i) => i.classList.remove('has-error'));
  };
  const showErrors = (errors) => {
    Object.entries(errors).forEach(([name, msg]) => {
      const p = form.querySelector(`[data-error-for="${name}"]`);
      if (p) p.textContent = msg;
      form.elements[name]?.classList.add('has-error');
    });
    const first = Object.keys(errors)[0];
    form.elements[first]?.focus();
  };

  // Preview the chosen theme immediately; it is only stored when Save Changes is pressed.
  form.querySelectorAll('input[name="theme"]').forEach((r) =>
    r.addEventListener('change', () => { html.dataset.theme = r.value; }));

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    clearErrors();
    const f = form.elements;
    const payload = {
      full_name: f.full_name.value, username: f.username.value, email: f.email.value,
      current_password: f.current_password.value, new_password: f.new_password.value,
      confirm_password: f.confirm_password.value,
      theme: form.querySelector('input[name="theme"]:checked').value,
      notify_daily: f.notify_daily.checked, sound_effects: f.sound_effects.checked,
      notify_rank: f.notify_rank.checked,
    };
    saveBtn.disabled = true;
    try {
      const r = await WW.api('/api/settings', { method: 'POST', body: payload });
      document.body.dataset.sound = r.sound ? '1' : '0';
      document.getElementById('chip-name').textContent = r.username;
      document.getElementById('chip-avatar').textContent = r.initials;
      ['current_password', 'new_password', 'confirm_password'].forEach((n) => { f[n].value = ''; });
      WW.toast('Settings saved.', 'success');
    } catch (err) {
      html.dataset.theme = savedTheme;
      form.querySelector(`input[name="theme"][value="${savedTheme}"]`).checked = true;
      if (err.data && err.data.errors) { showErrors(err.data.errors); WW.toast('Please fix the highlighted fields.', 'error'); }
      else WW.toast(err.message, 'error');
    } finally {
      saveBtn.disabled = false;
    }
  });
})();
