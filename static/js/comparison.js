// Lap-by-lap comparison between two riders: table, lap-time chart and (races) gap chart.

import { chartColors, chartsAvailable, lapAxis, lineDataset, timeAxis, tooltipStyle } from './charts.js';
import { getRider, onRiderChange } from './laps.js';
import { formatTime, sectorToSeconds } from './time.js';

// Indexes of riders A and B, and their chart instances
const state = { a: null, b: null, lapsChart: null, gapChart: null };

export function initComparison() {
    const section = document.querySelector('.compare');
    if (!section) return;
    const selects = { a: document.getElementById('compare-a'), b: document.getElementById('compare-b') };
    const update = () => {
        state.a = Number(selects.a.value);
        state.b = Number(selects.b.value);
        render();
    };
    selects.a.addEventListener('change', update);
    selects.b.addEventListener('change', update);
    // Re-render when the laps ticked for A or B change
    onRiderChange(pilotIndex => {
        if (pilotIndex === state.a || pilotIndex === state.b) render();
    });
    document.addEventListener('themechange', render);
    update();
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

function sectorsCell(A, B, lap, names) {
    const cell = document.createElement('td');
    cell.className = 'col-sectors';
    cell.dataset.label = 'T1–T4 Δ';
    const secA = A.sectors[lap] || [], secB = B.sectors[lap] || [];
    const wrap = document.createElement('span');
    wrap.className = 'compare-sectors';
    for (let n = 0; n < Math.max(secA.length, secB.length); n++) {
        const diff = secA[n] && secB[n] ? sectorToSeconds(secB[n]) - sectorToSeconds(secA[n]) : null;
        const span = deltaCell(diff, names, 'span');
        span.title = `T${n + 1}${span.title ? ': ' + span.title : ''}`;
        wrap.appendChild(span);
    }
    cell.appendChild(wrap);
    return cell;
}

// Cumulative gap (race): only while both riders are still on track
function gapCell(gap, sA, sB, [nameA, nameB]) {
    const cell = document.createElement('td');
    cell.className = 'col-gap';
    cell.dataset.label = 'Gap';
    if (gap == null) {
        cell.textContent = sA != null ? `${nameB} out` : sB != null ? `${nameA} out` : '–';
        cell.classList.add('is-out');
    } else if (Math.abs(gap) < 0.0005) {
        cell.textContent = 'Level';
    } else {
        cell.textContent = `+${Math.abs(gap).toFixed(3)}`;
        cell.title = `${gap > 0 ? nameA : nameB} ahead by ${Math.abs(gap).toFixed(3)}s`;
        cell.classList.add(gap > 0 ? 'faster-a' : 'faster-b');
    }
    return cell;
}

function render() {
    const section = document.querySelector('.compare');
    const A = getRider(state.a), B = getRider(state.b);
    if (!section || !A || !B) return;
    const isRace = section.dataset.isRace === 'true';

    const names = [shortName(A.name), shortName(B.name)];
    section.querySelectorAll('.compare-name-a').forEach(el => { el.textContent = names[0]; });
    section.querySelectorAll('.compare-name-b').forEach(el => { el.textContent = names[1]; });

    // Table: one row per lap, up to the longest of the two
    const tbody = document.getElementById('compare-rows');
    tbody.replaceChildren();
    const lapCount = Math.max(A.times.length, B.times.length);
    let cumA = 0, cumB = 0;
    const gapSeries = [];

    for (let lap = 0; lap < lapCount; lap++) {
        const sA = A.seconds[lap] ?? null, sB = B.seconds[lap] ?? null;
        const row = document.createElement('tr');
        if ((sA != null && !A.included[lap]) || (sB != null && !B.included[lap])) row.classList.add('is-excluded');

        const lapCell = document.createElement('th');
        lapCell.scope = 'row';
        lapCell.textContent = lap + 1;
        row.appendChild(lapCell);

        [[A.times[lap], sA, sB, 'col-a', names[0]], [B.times[lap], sB, sA, 'col-b', names[1]]].forEach(([time, own, other, cls, name]) => {
            const cell = document.createElement('td');
            cell.className = cls;
            cell.dataset.label = name;
            cell.textContent = time || '–';
            if (own != null && other != null && own < other) cell.classList.add('is-faster');
            row.appendChild(cell);
        });

        // data-label: the column name, shown inline by the stacked mobile layout
        const delta = deltaCell(sA != null && sB != null ? sB - sA : null, names);
        delta.classList.add('col-delta');
        delta.dataset.label = 'Lap Δ';
        row.appendChild(delta);
        row.appendChild(sectorsCell(A, B, lap, names));

        if (isRace) {
            let gap = null;
            if (sA != null && sB != null) {
                cumA += sA;
                cumB += sB;
                gap = cumB - cumA; // > 0: A ahead
                gapSeries.push({ lap: lap + 1, gap });
            }
            row.appendChild(gapCell(gap, sA, sB, names));
        }
        tbody.appendChild(row);
    }

    drawCharts(A, B, names, gapSeries, lapCount);
}

function drawCharts(A, B, [nameA, nameB], gapSeries, lapCount) {
    if (!chartsAvailable()) return;
    // Rider A in red, rider B in the text colour (black, or white in the dark theme)
    const { red, ink, grid } = chartColors();
    const COLORS = { a: red, b: ink };

    // Lap times: lap 1 and unticked laps are left out (same rule as the riders' charts)
    const labels = Array.from({ length: lapCount }, (_, i) => `L${i + 1}`).slice(1);
    const lapData = rider => labels.map((_, i) => {
        const lap = i + 1;
        return rider.seconds[lap] != null && rider.included[lap] ? rider.seconds[lap] : null;
    });

    state.lapsChart?.destroy();
    const lapsCanvas = document.getElementById('compare-laps-chart');
    if (lapsCanvas) {
        state.lapsChart = new window.Chart(lapsCanvas.getContext('2d'), {
            type: 'line',
            data: {
                labels,
                datasets: [
                    lineDataset(nameA, lapData(A), COLORS.a),
                    { ...lineDataset(nameB, lapData(B), COLORS.b), borderDash: [5, 4] },
                ],
            },
            options: {
                animation: false,
                maintainAspectRatio: false,
                interaction: { mode: 'index', intersect: false },
                plugins: {
                    legend: { labels: { color: ink, boxWidth: 14 } },
                    tooltip: { ...tooltipStyle, callbacks: { ...tooltipStyle.callbacks,
                        label: item => `${item.dataset.label}: ${formatTime(item.raw)}` } },
                },
                scales: { x: lapAxis(), y: timeAxis() },
            },
        });
    }

    state.gapChart?.destroy();
    const gapCanvas = document.getElementById('compare-gap-chart');
    if (gapCanvas) {
        state.gapChart = new window.Chart(gapCanvas.getContext('2d'), {
            type: 'bar',
            data: {
                labels: gapSeries.map(p => `L${p.lap}`),
                datasets: [{
                    label: 'Gap',
                    data: gapSeries.map(p => p.gap),
                    backgroundColor: gapSeries.map(p => (p.gap >= 0 ? COLORS.a : COLORS.b)),
                    borderWidth: 0,
                    barPercentage: 0.9,
                    categoryPercentage: 0.9,
                }],
            },
            options: {
                animation: false,
                maintainAspectRatio: false,
                plugins: {
                    legend: { display: false },
                    tooltip: { ...tooltipStyle, displayColors: false, callbacks: { ...tooltipStyle.callbacks,
                        label: item => (Math.abs(item.raw) < 0.0005
                            ? 'Level'
                            : `${item.raw > 0 ? nameA : nameB} ahead by ${Math.abs(item.raw).toFixed(3)}s`) } },
                },
                scales: {
                    x: lapAxis(),
                    y: { grid: { color: grid }, border: { display: false },
                         ticks: { color: ink, callback: value => `${value > 0 ? '+' : ''}${Number(value).toFixed(1)}s` } },
                },
            },
        });
    }
}
