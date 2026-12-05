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

// Outside races (practice, qualifying, tests), laps slower than this factor of the
// rider's best lap start unticked: garage, out, in and cool-down laps would
// otherwise wreck the average pace
const SLOW_LAP_FACTOR = 1.05;

const CHART_RED = '#c80502';
const CHART_INK = '#111111';
const CHART_GRID = '#e4e4e4';

// Lap-by-lap comparison: indexes of riders A and B, and their chart instances
const compareState = { a: null, b: null, lapsChart: null, gapChart: null };

document.addEventListener('DOMContentLoaded', () => {
    const excludeSlowLaps = document.body.dataset.excludeSlowLaps === 'true';
    document.querySelectorAll('.pilot[data-laps]').forEach(card => {
        const pilotIndex = Number(card.dataset.pilotIndex);
        initializeSelectedTimes(pilotIndex, JSON.parse(card.dataset.laps), excludeSlowLaps ? card : null);
    });
    // After the laps: the comparison reads which ones are ticked
    initComparison();
});

// `card` is given when slow laps should start unticked (see SLOW_LAP_FACTOR)
function initializeSelectedTimes(pilotIndex, lapTimes, card = null) {
    selectedLapTimes[pilotIndex] = [...lapTimes];
    firstLapTimes[pilotIndex] = lapTimes.length > 0 ? lapTimes[0] : null;

    if (card && lapTimes.length > 0) {
        const limit = Math.min(...lapTimes.map(timeToSeconds)) * SLOW_LAP_FACTOR;
        selectedLapTimes[pilotIndex] = lapTimes.filter(time => timeToSeconds(time) <= limit);
        card.querySelectorAll('.lap-time').forEach(row => {
            const button = row.querySelector('button');
            if (button && timeToSeconds(row.dataset.time) > limit) setLapButton(button, false);
        });
    }
    refreshPilot(pilotIndex);
}

// Recomputes stats, best-lap marker and (if open) chart for one rider
function refreshPilot(pilotIndex) {
    calculateAverageTime(pilotIndex);
    displayFastestAndSlowestLap(pilotIndex, selectedLapTimes[pilotIndex]);
    highlightBestSectors(pilotIndex);
    renderChartForPilot(pilotIndex);
    if (pilotIndex === compareState.a || pilotIndex === compareState.b) renderComparison();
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

// "1:30.452" or, for laps of an hour or more (garage time in tests), "3:42:46.250"
function timeToSeconds(time) {
    return time.split(':').reduce((total, part) => total * 60 + parseFloat(part), 0);
}

function formatTime(seconds) {
    const hours = Math.floor(seconds / 3600);
    const minutes = Math.floor((seconds % 3600) / 60);
    const secs = (seconds % 60).toFixed(3).padStart(6, '0');
    return hours > 0
        ? `${hours}:${String(minutes).padStart(2, '0')}:${secs}`
        : `${minutes}:${secs}`;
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

// ---------------------------------------------------------------------------
// Lap-by-lap comparison between two riders
// ---------------------------------------------------------------------------
const COMPARE_COLORS = { a: CHART_RED, b: CHART_INK };

function initComparison() {
    const section = document.querySelector('.compare');
    if (!section) return;
    const selects = { a: document.getElementById('compare-a'), b: document.getElementById('compare-b') };
    const update = () => {
        compareState.a = Number(selects.a.value);
        compareState.b = Number(selects.b.value);
        renderComparison();
    };
    selects.a.addEventListener('change', update);
    selects.b.addEventListener('change', update);
    update();
}

// Lap times, sectors and lap selection of one rider, read from their card
function comparisonRider(pilotIndex) {
    const card = document.querySelector(`.pilot[data-pilot-index="${pilotIndex}"]`);
    if (!card) return null;
    const times = JSON.parse(card.dataset.laps || '[]');
    const sectors = JSON.parse(card.dataset.sectors || '[]');
    const included = times.map((_, lap) =>
        !card.querySelector(`.lap-time[data-lap-index="${lap}"] button.unselected`)
    );
    return { name: card.dataset.name || `Rider ${pilotIndex + 1}`, times, sectors, included };
}

// "Marc Marquez" -> "MARQUEZ" (short label for table headers and gaps)
function shortName(name) {
    const parts = name.trim().split(/\s+/);
    return (parts.length > 1 ? parts.slice(1).join(' ') : parts[0]).toUpperCase();
}

// Cell for a difference B - A: shows how much faster the quicker rider was,
// coloured like that rider (A red, B black)
function deltaCell(diff, names, tag = 'td') {
    const cell = document.createElement(tag);
    if (diff == null || !Number.isFinite(diff)) {
        cell.textContent = '–';
        return cell;
    }
    const abs = Math.abs(diff);
    if (abs < 0.0005) {
        cell.textContent = '0.000';
        return cell;
    }
    cell.textContent = abs.toFixed(3);
    cell.className = diff > 0 ? 'faster-a' : 'faster-b';
    cell.title = `${diff > 0 ? names[0] : names[1]} faster by ${abs.toFixed(3)}s`;
    return cell;
}

function renderComparison() {
    const section = document.querySelector('.compare');
    if (!section || compareState.a == null) return;
    const A = comparisonRider(compareState.a);
    const B = comparisonRider(compareState.b);
    if (!A || !B) return;
    const isRace = section.dataset.isRace === 'true';

    const nameA = shortName(A.name), nameB = shortName(B.name);
    section.querySelectorAll('.compare-name-a').forEach(el => { el.textContent = nameA; });
    section.querySelectorAll('.compare-name-b').forEach(el => { el.textContent = nameB; });

    // Table: one row per lap, up to the longest of the two
    const tbody = document.getElementById('compare-rows');
    tbody.replaceChildren();
    const lapCount = Math.max(A.times.length, B.times.length);
    let cumA = 0, cumB = 0;
    const gapSeries = [];

    for (let lap = 0; lap < lapCount; lap++) {
        const tA = A.times[lap], tB = B.times[lap];
        const sA = tA ? timeToSeconds(tA) : null;
        const sB = tB ? timeToSeconds(tB) : null;
        const row = document.createElement('tr');
        if ((tA && !A.included[lap]) || (tB && !B.included[lap])) row.classList.add('is-excluded');

        const lapCell = document.createElement('th');
        lapCell.scope = 'row';
        lapCell.textContent = lap + 1;
        row.appendChild(lapCell);

        [[tA, sA, sB, 'col-a'], [tB, sB, sA, 'col-b']].forEach(([time, own, other, cls]) => {
            const cell = document.createElement('td');
            cell.className = cls;
            cell.textContent = time || '–';
            if (own != null && other != null && own < other) cell.classList.add('is-faster');
            row.appendChild(cell);
        });

        row.appendChild(deltaCell(sA != null && sB != null ? sB - sA : null, [nameA, nameB]));

        // Sector differences
        const sectorsCell = document.createElement('td');
        sectorsCell.className = 'col-sectors';
        const secA = A.sectors[lap] || [], secB = B.sectors[lap] || [];
        const sectorCount = Math.max(secA.length, secB.length);
        const sectorWrap = document.createElement('span');
        sectorWrap.className = 'compare-sectors';
        for (let n = 0; n < sectorCount; n++) {
            const diff = secA[n] && secB[n] ? sectorToSeconds(secB[n]) - sectorToSeconds(secA[n]) : null;
            const span = deltaCell(diff, [nameA, nameB], 'span');
            span.title = `T${n + 1}${span.title ? ': ' + span.title : ''}`;
            sectorWrap.appendChild(span);
        }
        sectorsCell.appendChild(sectorWrap);
        row.appendChild(sectorsCell);

        // Cumulative gap (race): only while both riders are still on track
        if (isRace) {
            const gapCell = document.createElement('td');
            gapCell.className = 'col-gap';
            if (sA != null && sB != null) {
                cumA += sA;
                cumB += sB;
                const gap = cumB - cumA; // > 0: A ahead
                gapSeries.push({ lap: lap + 1, gap });
                if (Math.abs(gap) < 0.0005) {
                    gapCell.textContent = 'Level';
                } else {
                    gapCell.textContent = `+${Math.abs(gap).toFixed(3)}`;
                    gapCell.title = `${gap > 0 ? nameA : nameB} ahead by ${Math.abs(gap).toFixed(3)}s`;
                    gapCell.classList.add(gap > 0 ? 'faster-a' : 'faster-b');
                }
            } else {
                gapCell.textContent = sA != null ? `${nameB} out` : sB != null ? `${nameA} out` : '–';
                gapCell.classList.add('is-out');
            }
            row.appendChild(gapCell);
        }
        tbody.appendChild(row);
    }

    drawComparisonCharts(A, B, nameA, nameB, gapSeries, lapCount);
}

function drawComparisonCharts(A, B, nameA, nameB, gapSeries, lapCount) {
    if (typeof Chart === 'undefined') return;

    // Lap times: lap 1 and unticked laps are left out (same rule as the riders' charts)
    const labels = Array.from({ length: lapCount }, (_, i) => `L${i + 1}`);
    const lapData = rider => labels.map((_, lap) =>
        lap > 0 && rider.times[lap] && rider.included[lap] ? timeToSeconds(rider.times[lap]) : null
    );
    const lineDataset = (label, data, color) => ({
        label, data,
        borderColor: color,
        backgroundColor: color,
        pointBackgroundColor: '#ffffff',
        pointBorderColor: color,
        pointRadius: 3,
        pointHoverRadius: 5,
        borderWidth: 2,
        spanGaps: true,
        tension: 0.15
    });
    const tooltip = {
        backgroundColor: '#000000',
        titleColor: '#ffffff',
        bodyColor: '#ffffff',
        callbacks: { title: items => items[0].label.replace('L', 'Lap ') }
    };
    const xAxis = { grid: { display: false }, ticks: { color: CHART_INK, autoSkip: true, maxRotation: 0 } };

    compareState.lapsChart?.destroy();
    const lapsCanvas = document.getElementById('compare-laps-chart');
    if (lapsCanvas) {
        compareState.lapsChart = new Chart(lapsCanvas.getContext('2d'), {
            type: 'line',
            data: {
                labels: labels.slice(1),
                datasets: [
                    lineDataset(nameA, lapData(A).slice(1), COMPARE_COLORS.a),
                    { ...lineDataset(nameB, lapData(B).slice(1), COMPARE_COLORS.b), borderDash: [5, 4] }
                ]
            },
            options: {
                animation: false,
                maintainAspectRatio: false,
                interaction: { mode: 'index', intersect: false },
                plugins: {
                    legend: { labels: { color: CHART_INK, boxWidth: 14 } },
                    tooltip: { ...tooltip, callbacks: { ...tooltip.callbacks,
                        label: item => `${item.dataset.label}: ${formatTime(item.raw)}` } }
                },
                scales: {
                    x: xAxis,
                    y: { grid: { color: CHART_GRID }, border: { display: false },
                         ticks: { color: CHART_INK, callback: value => formatTime(value) } }
                }
            }
        });
    }

    compareState.gapChart?.destroy();
    const gapCanvas = document.getElementById('compare-gap-chart');
    if (gapCanvas) {
        compareState.gapChart = new Chart(gapCanvas.getContext('2d'), {
            type: 'bar',
            data: {
                labels: gapSeries.map(p => `L${p.lap}`),
                datasets: [{
                    label: 'Gap',
                    data: gapSeries.map(p => p.gap),
                    backgroundColor: gapSeries.map(p => p.gap >= 0 ? COMPARE_COLORS.a : COMPARE_COLORS.b),
                    borderWidth: 0,
                    barPercentage: 0.9,
                    categoryPercentage: 0.9
                }]
            },
            options: {
                animation: false,
                maintainAspectRatio: false,
                plugins: {
                    legend: { display: false },
                    tooltip: { ...tooltip, displayColors: false, callbacks: { ...tooltip.callbacks,
                        label: item => Math.abs(item.raw) < 0.0005
                            ? 'Level'
                            : `${item.raw > 0 ? nameA : nameB} ahead by ${Math.abs(item.raw).toFixed(3)}s` } }
                },
                scales: {
                    x: xAxis,
                    y: { grid: { color: CHART_GRID }, border: { display: false },
                         ticks: { color: CHART_INK, callback: value => `${value > 0 ? '+' : ''}${Number(value).toFixed(1)}s` } }
                }
            }
        });
    }
}
