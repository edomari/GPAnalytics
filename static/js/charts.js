// Chart.js styling shared by every chart, and each rider's own lap-time chart.
// Chart.js is loaded as a classic script before the modules (window.Chart).

import { formatTime } from './time.js';
import { getRider, onRiderChange } from './laps.js';

export const CHART_RED = '#c80502';
export const CHART_INK = '#111111';
export const CHART_GRID = '#e4e4e4';

export const chartsAvailable = () => typeof window.Chart !== 'undefined';

// A lap-time line in the site's style
export function lineDataset(label, data, color) {
    return {
        label,
        data,
        borderColor: color,
        backgroundColor: color,
        pointBackgroundColor: '#ffffff',
        pointBorderColor: color,
        pointRadius: 3,
        pointHoverRadius: 5,
        borderWidth: 2,
        fill: false,
        spanGaps: true,
        tension: 0.15,
    };
}

// Black tooltip; titles "L12" become "Lap 12"
export const tooltipStyle = {
    backgroundColor: '#000000',
    titleColor: '#ffffff',
    bodyColor: '#ffffff',
    callbacks: { title: items => items[0].label.replace('L', 'Lap ') },
};

export const lapAxis = { grid: { display: false }, ticks: { color: CHART_INK, autoSkip: true, maxRotation: 0 } };

export const timeAxis = {
    grid: { color: CHART_GRID },
    border: { display: false },
    ticks: { color: CHART_INK, callback: value => formatTime(value) },
};

// ---------------------------------------------------------------------------
// Rider charts: drawn the first time they are opened, then kept in sync with
// the ticked laps. Lap 1 is always left out.
// ---------------------------------------------------------------------------
const opened = new Set();
const instances = new Map();

export function initRiderCharts() {
    onRiderChange(pilotIndex => {
        if (opened.has(pilotIndex)) drawRiderChart(pilotIndex);
    });
}

// Shows/hides a rider's chart
export function toggleRiderChart(pilotIndex, button) {
    const panel = document.getElementById(`chart-panel-${pilotIndex}`);
    if (!panel) return;

    const isVisible = panel.classList.toggle('visible');
    button.textContent = isVisible ? 'Hide chart' : 'Show chart';
    button.setAttribute('aria-expanded', String(isVisible));

    if (isVisible) {
        opened.add(pilotIndex);
        drawRiderChart(pilotIndex);
    }
}

function drawRiderChart(pilotIndex) {
    const rider = getRider(pilotIndex);
    const canvas = document.getElementById(`chart-${pilotIndex}`);
    if (!rider || !canvas || !chartsAvailable()) return;

    instances.get(pilotIndex)?.destroy();

    // Each point keeps its real lap number, so excluded laps leave a visible gap in the numbering
    const laps = rider.seconds
        .map((seconds, lap) => ({ lap, seconds }))
        .filter(({ lap }) => lap > 0 && rider.included[lap]);

    instances.set(pilotIndex, new window.Chart(canvas.getContext('2d'), {
        type: 'line',
        data: {
            labels: laps.map(({ lap }) => `L${lap + 1}`),
            datasets: [{ ...lineDataset('Lap time', laps.map(({ seconds }) => seconds), CHART_RED), spanGaps: false }],
        },
        options: {
            animation: false,
            plugins: {
                legend: { display: false },
                tooltip: {
                    ...tooltipStyle,
                    displayColors: false,
                    callbacks: { ...tooltipStyle.callbacks, label: item => formatTime(item.raw) },
                },
            },
            scales: { x: lapAxis, y: timeAxis },
        },
    }));
}
