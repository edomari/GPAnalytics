// Races: position-by-lap chart ("lap chart") for the whole field.
//
// Positions come from cumulative lap times: lap 1 of the analysis is timed from
// the start, so the sum of a rider's laps is their race time (checked against the
// official times, 2006–2025). At the end of lap N a rider's position is their rank
// among the riders who completed lap N, by time. A lapped rider completes lap N
// after everyone ahead of them, so they rank correctly too.
//
// Every rider is a thin grey line; riders A and B of the comparison are drawn in
// their colours, and hovering a line brings it forward. Positions don't depend on
// which laps are ticked.

import { chartColors, chartsAvailable, lapAxis, tooltipStyle } from './charts.js';
import { allRiders, initialName } from './laps.js';

const ROW_HEIGHT = 22; // px per position
const state = { chart: null, field: [], laps: 0, hovered: null };

export function initPositions() {
    const canvas = document.getElementById('positions-chart');
    if (!canvas || !chartsAvailable()) return;
    state.field = computePositions();
    state.laps = Math.max(0, ...state.field.map(rider => rider.positions.length));
    if (state.field.length < 2 || !state.laps) return;

    canvas.parentElement.style.height = `${state.field.length * ROW_HEIGHT + 60}px`;
    flagMismatch();
    draw();
    ['compare-a', 'compare-b'].forEach(id => document.getElementById(id)?.addEventListener('change', restyle));
    document.addEventListener('themechange', draw);
}

// [{ pilotIndex, name, label, sharesSurname, cumulative, positions: [P at the end of each lap],
//    classified, official }]
function computePositions() {
    const field = allRiders().map(([pilotIndex, rider]) => {
        let total = 0;
        const card = rider.card.dataset;
        return {
            pilotIndex,
            name: rider.name,
            label: initialName(rider.name),
            cumulative: rider.seconds.map(seconds => (total += seconds)),
            positions: [],
            // Official result: position (null = not classified), from the classification
            classified: card.classified !== 'false',
            official: card.position ? Number(card.position) : null,
        };
    });
    const surname = rider => rider.label.replace(/^\S+\s/, '');
    field.forEach(rider => {
        rider.sharesSurname = field.some(other => other !== rider && surname(other) === surname(rider));
    });
    const laps = Math.max(0, ...field.map(rider => rider.cumulative.length));
    for (let lap = 0; lap < laps; lap++) {
        field
            .filter(rider => Number.isFinite(rider.cumulative[lap]))
            .sort((a, b) => a.cumulative[lap] - b.cumulative[lap])
            .forEach((rider, rank) => { rider.positions[lap] = rank + 1; });
    }
    return field;
}

// Final order: most laps first, then by race time (the classification order)
function finalOrder() {
    const last = rider => rider.cumulative[rider.cumulative.length - 1];
    return [...state.field].sort((a, b) => b.cumulative.length - a.cumulative.length || last(a) - last(b));
}

// Red flags (a race restarted or shortened) or a missing lap would break the
// lap-time arithmetic: say so when the computed order disagrees with the official one
function flagMismatch() {
    const note = document.getElementById('positions-mismatch');
    if (!note) return;
    const mismatch = finalOrder().some((rider, index) => rider.official != null && rider.official !== index + 1);
    note.hidden = !mismatch;
}

function highlighted() {
    const pick = id => {
        const select = document.getElementById(id);
        return select ? Number(select.value) : null;
    };
    return { a: pick('compare-a'), b: pick('compare-b') };
}

// Colour and width of each line, from the comparison pair and the hovered line
function styleFor(rider, colors, pair) {
    const isA = rider.pilotIndex === pair.a, isB = rider.pilotIndex === pair.b;
    const isHovered = rider.pilotIndex === state.hovered;
    const color = isA ? colors.red : isB ? colors.ink : isHovered ? colors.hover : colors.muted;
    return {
        borderColor: color,
        backgroundColor: color,
        pointBorderColor: color,
        borderWidth: isA || isB || isHovered ? 3 : 1.25,
        // Drawn last = on top
        order: isHovered ? 0 : isA ? 1 : isB ? 2 : 3,
        borderDash: isB ? [5, 4] : [],
    };
}

function lineColors() {
    const css = getComputedStyle(document.documentElement);
    return {
        ...chartColors(),
        muted: css.getPropertyValue('--grey-300').trim() || '#c8c8c8',
        hover: css.getPropertyValue('--grey-700').trim() || '#444444',
    };
}

function datasets() {
    const colors = lineColors();
    const pair = highlighted();
    return state.field.map(rider => {
        const end = rider.positions.length - 1;
        return {
            label: rider.name,
            pilotIndex: rider.pilotIndex,
            data: rider.positions,
            fill: false,
            tension: 0,
            clip: false, // crosses on P1 / last place would be cut in half
            spanGaps: false,
            // Retired riders: a cross on their last lap
            pointRadius: rider.positions.map((_, lap) => (lap === end && !rider.classified ? 5 : 0)),
            pointStyle: 'crossRot',
            pointBorderWidth: 2,
            pointHoverRadius: 4,
            pointHitRadius: 6,
            ...styleFor(rider, colors, pair),
        };
    });
}

function restyle() {
    if (!state.chart) return;
    const colors = lineColors();
    const pair = highlighted();
    state.chart.data.datasets.forEach((dataset, i) => Object.assign(dataset, styleFor(state.field[i], colors, pair)));
    state.chart.update('none');
}

function draw() {
    const canvas = document.getElementById('positions-chart');
    const { ink, grid } = chartColors();
    const muted = lineColors().hover;
    const size = state.field.length;
    const finishers = finalOrder();

    state.chart?.destroy();
    state.chart = new window.Chart(canvas.getContext('2d'), {
        type: 'line',
        data: {
            labels: Array.from({ length: state.laps }, (_, i) => `L${i + 1}`),
            datasets: datasets(),
        },
        // The hovered line comes forward. A plugin rather than onHover, which
        // Chart.js skips once the pointer is outside the plot area
        plugins: [{
            id: 'hoverLine',
            afterEvent: (chart, { event }) => {
                const active = event.type === 'mouseout' ? [] : chart.getActiveElements();
                const index = active.length ? chart.data.datasets[active[0].datasetIndex].pilotIndex : null;
                if (index === state.hovered) return;
                state.hovered = index;
                restyle();
            },
        }],
        options: {
            animation: false,
            maintainAspectRatio: false,
            interaction: { mode: 'nearest', intersect: false, axis: 'xy' },
            plugins: {
                legend: { display: false },
                tooltip: {
                    ...tooltipStyle,
                    displayColors: false,
                    callbacks: {
                        ...tooltipStyle.callbacks,
                        label: item => {
                            const rider = state.field[item.datasetIndex];
                            const retired = !rider.classified && item.dataIndex === rider.positions.length - 1;
                            return `P${item.raw} · ${rider.name}${retired ? ' (retired)' : ''}`;
                        },
                    },
                },
            },
            scales: {
                x: { ...lapAxis(), offset: false, grid: { color: grid, drawTicks: false } },
                // Left: positions; right: who finished there (the finishing order)
                y: {
                    reverse: true, min: 1, max: size,
                    grid: { color: grid }, border: { display: false },
                    ticks: { color: ink, stepSize: 1, autoSkip: false, callback: value => `P${value}` },
                },
                y2: {
                    position: 'right', reverse: true, min: 1, max: size,
                    grid: { display: false }, border: { display: false },
                    afterBuildTicks: axis => { axis.ticks = finishers.map((_, i) => ({ value: i + 1 })); },
                    ticks: {
                        autoSkip: false,
                        font: { family: 'Oswald, sans-serif', size: 11 },
                        // Retired riders (listed after the finishers) in grey
                        color: context => (finishers[context.index]?.classified === false ? muted : ink),
                        // Phones: surname only ("M. MARQUEZ" when two riders share it), at most 11 characters
                        callback(value) {
                            const rider = finishers[value - 1];
                            if (!rider) return '';
                            if (this.chart.width >= 560) return rider.label;
                            const label = rider.sharesSurname ? rider.label : rider.label.replace(/^\S+\s/, '');
                            return label.length > 11 ? `${label.slice(0, 10)}.` : label;
                        },
                    },
                },
            },
        },
    });
}
