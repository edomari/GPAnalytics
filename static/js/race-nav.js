// Previous / next round (or test): show that the next analysis is loading.

export function initRaceNav() {
    document.addEventListener('click', event => {
        const link = event.target.closest('a[data-race-nav]');
        if (!link) return;
        const label = link.querySelector('.race-nav-label');
        if (label) {
            label.dataset.label ??= label.textContent;
            label.textContent = 'Loading…';
        }
        link.classList.add('is-loading');
    });

    // Coming back with the browser's Back button: undo the loading state
    window.addEventListener('pageshow', () => {
        document.querySelectorAll('a[data-race-nav].is-loading').forEach(link => {
            link.classList.remove('is-loading');
            const label = link.querySelector('.race-nav-label');
            if (label?.dataset.label) label.textContent = label.dataset.label;
        });
    });
}
