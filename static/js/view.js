// Compact view toggle: a plain, dense results page (no rider photos, team
// artwork, event photo or track layout). Compact is the default; choosing the
// full view is saved. The inline script in result.html applies the view before
// the first paint, so there's no flash.

const root = document.documentElement;

function sync() {
    const compact = root.dataset.view === 'compact';
    document.querySelectorAll('[data-action="toggle-compact"]').forEach(button => {
        button.setAttribute('aria-pressed', String(compact));
    });
}

export function toggleCompact() {
    const compact = root.dataset.view !== 'compact';
    if (compact) root.dataset.view = 'compact';
    else delete root.dataset.view;
    try { localStorage.setItem('view', compact ? 'compact' : 'full'); } catch { /* private mode: not saved */ }
    sync();
}

// Height of the sticky site nav, so the standings header can stick right under it
function measureNav() {
    const nav = document.querySelector('.site-nav');
    if (nav) root.style.setProperty('--nav-h', `${nav.offsetHeight}px`);
}

export function initView() {
    sync();
    measureNav();
    window.addEventListener('resize', measureNav);
}
