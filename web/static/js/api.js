const apiFetch = async (url) => {
  const spinner = document.getElementById('global-spinner');
  if (spinner) spinner.style.display = 'block';
  try {
    const res = await fetch(url);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return await res.json();
  } catch (e) {
    const t = document.createElement('div');
    t.className = 'error-toast';
    t.textContent = `Could not load data — ${e.message}`;
    document.body.appendChild(t);
    setTimeout(() => t.remove(), 5000);
    return null;
  } finally {
    if (spinner) spinner.style.display = 'none';
  }
};
window.apiFetch = apiFetch;
