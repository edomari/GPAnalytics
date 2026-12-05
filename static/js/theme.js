// Light / dark theme toggle (the initial theme is set by the inline script in
// _head.html, before the first paint). The choice is saved; without one, the
// page follows the system setting, live.
//
// Other modules redraw what isn't styled by CSS (the charts) on 'themechange'.

const root = document.documentElement;
const systemDark = window.matchMedia('(prefers-color-scheme: dark)');

function savedTheme() {
    try { return localStorage.getItem('theme'); } catch { return null; }
}

function apply(theme) {
    root.dataset.theme = theme;
    const button = document.getElementById('themeToggle');
    if (button) {
        button.setAttribute('aria-label', `Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`);
        button.setAttribute('aria-pressed', String(theme === 'dark'));
    }
    document.dispatchEvent(new CustomEvent('themechange', { detail: { theme } }));
}

document.getElementById('themeToggle')?.addEventListener('click', () => {
    const next = root.dataset.theme === 'dark' ? 'light' : 'dark';
    try { localStorage.setItem('theme', next); } catch { /* private mode: not saved */ }
    apply(next);
});

systemDark.addEventListener('change', event => {
    if (!savedTheme()) apply(event.matches ? 'dark' : 'light');
});

apply(root.dataset.theme === 'dark' ? 'dark' : 'light');
