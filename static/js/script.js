// Selected (included) lap times for each rider
let selectedLapTimes = {};
// First lap of each rider (always left out of the chart)
let firstLapTimes = {};
// Riders whose chart has been opened at least once
let chartRequested = {};
// Live Chart.js instances, destroyed before redrawing
let chartInstances = {};
// State of the global "exclude lap 1" toggle
let firstLapsExcluded = false;

const CHART_RED = '#c80502';
const CHART_INK = '#111111';
const CHART_GRID = '#e4e4e4';

document.addEventListener('DOMContentLoaded', () => {
    document.querySelectorAll('.pilot[data-laps]').forEach(card => {
        const pilotIndex = Number(card.dataset.pilotIndex);
        initializeSelectedTimes(pilotIndex, JSON.parse(card.dataset.laps));
    });
});

function initializeSelectedTimes(pilotIndex, lapTimes) {
    selectedLapTimes[pilotIndex] = [...lapTimes];
    firstLapTimes[pilotIndex] = lapTimes.length > 0 ? lapTimes[0] : null;
    refreshPilot(pilotIndex);
}

// Recomputes stats, best-lap marker and (if open) chart for one rider
function refreshPilot(pilotIndex) {
    calculateAverageTime(pilotIndex);
    displayFastestAndSlowestLap(pilotIndex, selectedLapTimes[pilotIndex]);
    highlightBestSectors(pilotIndex);
    renderChartForPilot(pilotIndex);
}

function setLapButton(buttonElement, included) {
    buttonElement.classList.toggle('selected', included);
    buttonElement.classList.toggle('unselected', !included);
    buttonElement.setAttribute('aria-pressed', String(included));
}

function toggleLapTime(pilotIndex, lapTime, buttonElement) {
    if (!selectedLapTimes[pilotIndex]) {
        selectedLapTimes[pilotIndex] = [];
    }

    const index = selectedLapTimes[pilotIndex].indexOf(lapTime);
    if (index > -1) {
        selectedLapTimes[pilotIndex].splice(index, 1);
        setLapButton(buttonElement, false);
    } else {
        selectedLapTimes[pilotIndex].push(lapTime);
        setLapButton(buttonElement, true);
    }
    refreshPilot(pilotIndex);
}

// Shows/hides a rider's chart; draws it the first time it is opened
function toggleChart(pilotIndex, buttonElement) {
    const panel = document.getElementById(`chart-panel-${pilotIndex}`);
    if (!panel) return;

    const isVisible = panel.classList.toggle('visible');
    buttonElement.textContent = isVisible ? 'Hide chart' : 'Show chart';
    buttonElement.setAttribute('aria-expanded', String(isVisible));

    if (isVisible) {
        chartRequested[pilotIndex] = true;
        renderChartForPilot(pilotIndex);
    }
}

// Draws (or redraws) a rider's chart, always leaving out lap 1
function renderChartForPilot(pilotIndex) {
    if (!chartRequested[pilotIndex] || typeof Chart === 'undefined') {
        return;
    }

    const times = (selectedLapTimes[pilotIndex] || []).filter(
        time => time !== firstLapTimes[pilotIndex]
    );
    drawChart(pilotIndex, times);
}

function calculateAverageTime(pilotIndex) {
    const averageDisplay = document.getElementById(`average-time-${pilotIndex}`);
    const laps = selectedLapTimes[pilotIndex];

    if (!laps || laps.length === 0) {
        averageDisplay.textContent = '–';
        return;
    }

    const total = laps.reduce((sum, time) => sum + timeToSeconds(time), 0);
    averageDisplay.textContent = formatTime(total / laps.length);
}

function timeToSeconds(time) {
    const parts = time.split(':');
    return parseInt(parts[0]) * 60 + parseFloat(parts[1]);
}

function formatTime(seconds) {
    const minutes = Math.floor(seconds / 60);
    const secs = (seconds % 60).toFixed(3);
    return `${minutes}:${secs.padStart(6, '0')}`;
}

// Global toggle: excludes or re-includes lap 1 for every rider
function toggleAllFirstLaps(buttonElement) {
    firstLapsExcluded = !firstLapsExcluded;

    Object.keys(selectedLapTimes).forEach(pilotIndexStr => {
        const pilotIndex = Number(pilotIndexStr);
        const firstLapTime = firstLapTimes[pilotIndex];
        if (firstLapTime == null) return;

        const button = document.querySelector(
            `.pilot[data-pilot-index="${pilotIndex}"] .lap-time[data-lap-index="0"] button`
        );
        const index = selectedLapTimes[pilotIndex].indexOf(firstLapTime);

        if (firstLapsExcluded && index > -1) {
            selectedLapTimes[pilotIndex].splice(index, 1);
        } else if (!firstLapsExcluded && index === -1) {
            selectedLapTimes[pilotIndex].unshift(firstLapTime);
        }
        if (button) setLapButton(button, !firstLapsExcluded);

        refreshPilot(pilotIndex);
    });

    buttonElement.textContent = firstLapsExcluded
        ? 'Include lap 1 for all riders'
        : 'Exclude lap 1 for all riders';
    buttonElement.setAttribute('aria-pressed', String(firstLapsExcluded));
}

function drawChart(pilotIndex, lapTimes) {
    const ctx = document.getElementById(`chart-${pilotIndex}`).getContext('2d');

    if (chartInstances[pilotIndex]) {
        chartInstances[pilotIndex].destroy();
    }

    // Label each point with its real lap number, so excluded laps leave a visible gap in the numbering
    const rows = document.querySelectorAll(`.pilot[data-pilot-index="${pilotIndex}"] .lap-time`);
    const lapNumberByTime = {};
    rows.forEach(row => { lapNumberByTime[row.dataset.time] ??= Number(row.dataset.lapIndex) + 1; });

    const ordered = [...lapTimes].sort(
        (a, b) => (lapNumberByTime[a] ?? 0) - (lapNumberByTime[b] ?? 0)
    );

    chartInstances[pilotIndex] = new Chart(ctx, {
        type: 'line',
        data: {
            labels: ordered.map(time => `L${lapNumberByTime[time] ?? '?'}`),
            datasets: [{
                label: 'Lap time',
                data: ordered.map(timeToSeconds),
                borderColor: CHART_RED,
                backgroundColor: CHART_RED,
                pointBackgroundColor: '#ffffff',
                pointBorderColor: CHART_RED,
                pointRadius: 3,
                pointHoverRadius: 5,
                borderWidth: 2,
                fill: false,
                tension: 0.15
            }]
        },
        options: {
            animation: false,
            plugins: {
                legend: { display: false },
                tooltip: {
                    backgroundColor: '#000000',
                    titleColor: '#ffffff',
                    bodyColor: '#ffffff',
                    displayColors: false,
                    callbacks: {
                        title: items => items[0].label.replace('L', 'Lap '),
                        label: item => formatTime(item.raw)
                    }
                }
            },
            scales: {
                x: {
                    grid: { display: false },
                    ticks: { color: CHART_INK, autoSkip: true, maxRotation: 0 }
                },
                y: {
                    grid: { color: CHART_GRID },
                    border: { display: false },
                    ticks: { color: CHART_INK, callback: value => formatTime(value) }
                }
            }
        }
    });
}

function displayFastestAndSlowestLap(pilotIndex, lapTimes) {
    const fastestLapDisplay = document.getElementById(`fastest-lap-${pilotIndex}`);
    const slowestLapDisplay = document.getElementById(`slowest-lap-${pilotIndex}`);
    const rows = document.querySelectorAll(`.pilot[data-pilot-index="${pilotIndex}"] .lap-time`);
    rows.forEach(row => row.classList.remove('is-best'));

    if (!lapTimes || lapTimes.length === 0) {
        fastestLapDisplay.textContent = '–';
        slowestLapDisplay.textContent = '–';
        return;
    }

    const seconds = lapTimes.map(timeToSeconds);
    const fastest = Math.min(...seconds);
    const slowest = Math.max(...seconds);

    fastestLapDisplay.textContent = formatTime(fastest);
    slowestLapDisplay.textContent = formatTime(slowest);

    // Highlight the best lap among the included ones
    const bestRow = [...rows].find(row =>
        !row.querySelector('button.unselected') && timeToSeconds(row.dataset.time) === fastest
    );
    if (bestRow) bestRow.classList.add('is-best');
}

// Sector time ("28.615" or, after a long pit stop, "2:34.760") in seconds
function sectorToSeconds(value) {
    return value.includes(':') ? timeToSeconds(value) : parseFloat(value);
}

// Highlights the rider's best time in each sector (T1..T4) among the included laps,
// and shows the ideal lap: the sum of those best sectors
function highlightBestSectors(pilotIndex) {
    const card = document.querySelector(`.pilot[data-pilot-index="${pilotIndex}"]`);
    if (!card) return;

    const cells = [...card.querySelectorAll('.sector')];
    cells.forEach(cell => cell.classList.remove('is-best-sector'));

    const best = {};
    const included = cells.filter(cell =>
        cell.dataset.value && !cell.closest('.lap-time').querySelector('button.unselected')
    );
    included.forEach(cell => {
        const seconds = sectorToSeconds(cell.dataset.value);
        const sector = cell.dataset.sector;
        if (!(sector in best) || seconds < best[sector]) best[sector] = seconds;
    });
    included.forEach(cell => {
        if (sectorToSeconds(cell.dataset.value) === best[cell.dataset.sector]) {
            cell.classList.add('is-best-sector');
        }
    });

    // Ideal lap: only when every sector has a time among the included laps
    const idealDisplay = document.getElementById(`ideal-lap-${pilotIndex}`);
    if (!idealDisplay) return;
    const sectorCount = card.querySelectorAll('.lap-head .lap-sectors span').length;
    const bests = Object.values(best);
    idealDisplay.textContent = sectorCount > 0 && bests.length === sectorCount
        ? formatTime(bests.reduce((sum, s) => sum + s, 0))
        : '–';
}

// ---------------------------------------------------------------------------
// Track layout: trim the empty margins of the SVG so the track fills its box.
// The official layouts are square SVGs with the circuit drawn somewhere inside,
// so a fixed CSS crop would cut some of them. Instead we draw the SVG on a
// canvas, find the bounding box of what is actually drawn, and tighten the
// SVG's viewBox to it. The result stays a vector and is never cut.
// If anything fails, the original (whole) image is simply left in place.
// ---------------------------------------------------------------------------
document.addEventListener('DOMContentLoaded', () => {
    document.querySelectorAll('img[data-autocrop]').forEach(img => {
        if (img.src.includes('/svg?')) trimSvgMargins(img).catch(() => {});
    });
});

async function trimSvgMargins(img) {
    const text = await (await fetch(img.src)).text();
    const svg = new DOMParser().parseFromString(text, 'image/svg+xml').documentElement;
    if (svg.nodeName.toLowerCase() !== 'svg') return;

    // Current coordinate system: viewBox, or width/height as a fallback
    let [vx, vy, vw, vh] = (svg.getAttribute('viewBox') || '').trim().split(/[\s,]+/).map(Number);
    if ([vx, vy, vw, vh].some(n => !Number.isFinite(n)) || !vw || !vh) {
        vx = 0; vy = 0;
        vw = parseFloat(svg.getAttribute('width'));
        vh = parseFloat(svg.getAttribute('height'));
        if (!vw || !vh) return;
    }

    // Render at a fixed resolution to measure the drawing
    const scale = 800 / Math.max(vw, vh);
    const W = Math.round(vw * scale), H = Math.round(vh * scale);
    svg.setAttribute('viewBox', `${vx} ${vy} ${vw} ${vh}`);
    svg.setAttribute('width', W);
    svg.setAttribute('height', H);

    const pixels = await rasterize(svg, W, H);
    const box = opaqueBounds(pixels, W, H);
    if (!box) return;

    // Small breathing room around the track, then back to SVG units
    const pad = Math.round(Math.max(W, H) * 0.02);
    const x0 = Math.max(0, box.x0 - pad), y0 = Math.max(0, box.y0 - pad);
    const x1 = Math.min(W, box.x1 + pad), y1 = Math.min(H, box.y1 + pad);
    const nx = vx + x0 / scale, ny = vy + y0 / scale;
    const nw = (x1 - x0) / scale, nh = (y1 - y0) / scale;

    svg.setAttribute('viewBox', `${nx} ${ny} ${nw} ${nh}`);
    svg.setAttribute('width', Math.round(x1 - x0));
    svg.setAttribute('height', Math.round(y1 - y0));

    const blob = new Blob([new XMLSerializer().serializeToString(svg)], { type: 'image/svg+xml' });
    img.src = URL.createObjectURL(blob);
}

function rasterize(svg, W, H) {
    return new Promise((resolve, reject) => {
        const blob = new Blob([new XMLSerializer().serializeToString(svg)], { type: 'image/svg+xml' });
        const url = URL.createObjectURL(blob);
        const probe = new Image();
        probe.onload = () => {
            try {
                const canvas = document.createElement('canvas');
                canvas.width = W;
                canvas.height = H;
                const ctx = canvas.getContext('2d', { willReadFrequently: true });
                ctx.drawImage(probe, 0, 0, W, H);
                resolve(ctx.getImageData(0, 0, W, H).data);
            } catch (err) {
                reject(err);
            } finally {
                URL.revokeObjectURL(url);
            }
        };
        probe.onerror = () => { URL.revokeObjectURL(url); reject(new Error('SVG render failed')); };
        probe.src = url;
    });
}

// Bounding box of the non-transparent pixels, or null if the image is empty
function opaqueBounds(data, W, H) {
    let x0 = W, y0 = H, x1 = -1, y1 = -1;
    for (let y = 0; y < H; y++) {
        for (let x = 0; x < W; x++) {
            if (data[(y * W + x) * 4 + 3] > 8) {
                if (x < x0) x0 = x;
                if (x > x1) x1 = x;
                if (y < y0) y0 = y;
                if (y > y1) y1 = y;
            }
        }
    }
    return x1 < 0 ? null : { x0, y0, x1: x1 + 1, y1: y1 + 1 };
}

// ---------------------------------------------------------------------------
// Previous / next round: show that the next analysis is loading
// ---------------------------------------------------------------------------
document.addEventListener('click', event => {
    const link = event.target.closest('a[data-race-nav]');
    if (!link) return;
    link.classList.add('is-loading');
    const label = link.querySelector('.race-nav-label');
    if (label) label.textContent = 'Loading…';
});

// Coming back with the browser's Back button: undo the loading state
window.addEventListener('pageshow', () => {
    document.querySelectorAll('a[data-race-nav].is-loading').forEach(link => {
        link.classList.remove('is-loading');
        const label = link.querySelector('.race-nav-label');
        if (label) label.textContent = link.classList.contains('race-nav-prev') ? 'Previous round' : 'Next round';
    });
});
