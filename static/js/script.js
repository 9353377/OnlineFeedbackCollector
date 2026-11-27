// Client-side validation + AJAX submit for the feedback form.
(function () {
  const form = document.getElementById('feedback-form');
  if (!form) return;
  const success = document.getElementById('success-panel');
  const successText = document.getElementById('success-text');
  const btn = document.getElementById('submit-btn');
  const comments = document.getElementById('comments');
  const counter = document.getElementById('counter');
  const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

  comments.addEventListener('input', () => { counter.textContent = comments.value.length + ' / 1000'; });

  function showErrors(errors) {
    form.querySelectorAll('[data-error-for]').forEach(el => { el.textContent = errors[el.dataset.errorFor] || ''; });
    ['name', 'email', 'comments'].forEach(id => {
      document.getElementById(id).classList.toggle('is-invalid', Boolean(errors[id]));
    });
    const first = Object.keys(errors)[0];
    if (first && first !== 'form') {
      const target = first === 'rating' ? document.getElementById('rating-1') : document.getElementById(first);
      target.focus();
    }
  }

  function validate() {
    const errors = {};
    const name = form.name.value.trim(), email = form.email.value.trim(), text = comments.value.trim();
    if (name.length < 2) errors.name = 'Enter your name (2 to 100 characters).';
    if (!EMAIL.test(email)) errors.email = 'Enter a valid email address.';
    if (!form.querySelector('input[name="rating"]:checked')) errors.rating = 'Choose a rating from 1 to 5.';
    if (text.length < 5) errors.comments = 'Comments must be at least 5 characters.';
    return errors;
  }

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const errors = validate();
    showErrors(errors);
    if (Object.keys(errors).length) return;

    const payload = {
      name: form.name.value, email: form.email.value, comments: comments.value,
      rating: form.querySelector('input[name="rating"]:checked').value,
      website: form.website.value
    };
    btn.disabled = true; btn.textContent = 'Sending...';
    try {
      const res = await fetch(form.action, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
        body: JSON.stringify(payload)
      });
      const data = await res.json();
      if (data.ok) {
        successText.textContent = data.message;
        form.hidden = true; success.hidden = false; success.focus();
      } else {
        showErrors(data.errors || { form: 'Something went wrong. Please try again.' });
      }
    } catch (err) {
      showErrors({ form: 'Could not reach the server. Check your connection and try again.' });
    } finally {
      btn.disabled = false; btn.textContent = 'Send feedback';
    }
  });

  document.getElementById('another').addEventListener('click', () => {
    form.reset(); counter.textContent = '0 / 1000'; showErrors({});
    success.hidden = true; form.hidden = false; form.name.focus();
  });
})();
