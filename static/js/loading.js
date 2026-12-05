// Loading screen while the server downloads and parses the timing PDF.
//
// The results page is rendered in one request, so there are no real progress
// events: the steps below advance on typical timings, and the bar eases towards
// 95% without ever claiming to be done. A session already analysed is cached
// on the server and usually opens before the second step.
//
// Shown by home.js on submit, and here for links marked data-loading (the
// previous / next round buttons). Hidden again when the page is restored from
// the back/forward cache.

const STEPS = [
    [0, 'Downloading the timing document'],
    [1200, 'Reading every lap, sector and speed'],
    [2600, 'Fetching rider profiles and team colours'],
    [4500, 'Building the comparison and charts'],
    [9000, 'Still working: the first analysis of a session takes longest'],
];

let screen = null;
let timers = [];
let frame = 0;

function build(label) {
    const element = document.createElement('div');
    element.className = 'loading-screen';
    element.setAttribute('role', 'status');
    element.setAttribute('aria-live', 'polite');
    element.innerHTML = `
        <div class="loading-hero">
            <div class="loading-hero-inner">
                <p class="loading-eyebrow">Analysing</p>
                <p class="loading-title"></p>
                <div class="loading-bar" aria-hidden="true"><span></span></div>
                <p class="loading-step"></p>
            </div>
        </div>
        <div class="loading-cards" aria-hidden="true">
            ${'<div class="skeleton-card"><div class="sk sk-hero"></div><div class="sk sk-line"></div><div class="sk sk-line short"></div><div class="sk sk-rows"></div></div>'.repeat(3)}
        </div>`;
    element.querySelector('.loading-title').textContent = label || 'Session';
    return element;
}

export function showLoading(label) {
    hideLoading();
    screen = build(label);
    document.body.appendChild(screen);
    document.body.classList.add('is-loading-page');

    const step = screen.querySelector('.loading-step');
    STEPS.forEach(([delay, text]) => {
        timers.push(setTimeout(() => { step.textContent = text; }, delay));
    });

    // Eases towards 95%: fast at first, then slower and slower
    const bar = screen.querySelector('.loading-bar span');
    const start = performance.now();
    const tick = now => {
        const progress = 95 * (1 - Math.exp(-(now - start) / 3500));
        bar.style.width = `${progress.toFixed(1)}%`;
        frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
}

export function hideLoading() {
    timers.forEach(clearTimeout);
    timers = [];
    cancelAnimationFrame(frame);
    screen?.remove();
    screen = null;
    document.body.classList.remove('is-loading-page');
}

document.addEventListener('click', event => {
    const link = event.target.closest('a[data-loading]');
    // Leave new-tab / new-window clicks alone
    if (!link || event.defaultPrevented || event.button !== 0
        || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    showLoading(link.dataset.loading);
});

// Back button: the page comes back from the cache with the screen still on it
window.addEventListener('pageshow', hideLoading);
