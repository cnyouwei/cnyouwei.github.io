/* Apply the saved or system theme before first paint to avoid flashing. */
(() => {
  const root = document.documentElement;
  try {
    const stored = localStorage.getItem('wy-theme');
    if (stored === 'light' || stored === 'dark') {
      root.dataset.theme = stored;
      return;
    }
  } catch {}
  root.dataset.theme = matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
})();
