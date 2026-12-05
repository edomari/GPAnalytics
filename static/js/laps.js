// Rider cards: which laps are ticked, and the stats computed from them
// (pace, best/worst lap, best sectors, ideal lap, consistency, degradation).
//
// Laps are tracked by index, not by time: two laps can have the same time.

import { cleanLaps, consistency, degradation, formatSlope, formatSpread } from './stats.js';
import { formatTime, sectorToSeconds, timeToSeconds } from './time.js';

// Outside races (practice, qualifying, tests), laps slower than this factor of the
// rider's best lap start unticked: garage, out, in and cool-down laps would
// otherwise wreck the average pace
const SLOW_LAP_FACTOR = 1.05;

// pilotIndex -> { card, name, times, seconds, sectors, lapRuns, included, stats }
const riders = new Map();
const listeners = [];
let firstLapsExcluded = false;

// Called with the rider's index whenever their ticked laps change
export function onRiderChange(listener) {
    listeners.push(listener);
}

// A rider's data: { name, times: ["1:30.452"], seconds: [90.452], sectors: [[T1..T4]],
// lapRuns: [tyre run index | null], included: [true|false],
// stats: { sigma, slope, clean } (seconds, s/lap, number of clean laps) }, or null
export function getRider(pilotIndex) {
    return riders.get(pilotIndex) ?? null;
}

// "Marc Marquez" -> "M. MARQUEZ" (chart labels: tells brothers apart)
export function initialName(name) {
    const parts = name.trim().split(/\s+/);
    if (parts.length < 2) return parts[0].toUpperCase();
    return `${parts[0][0]}. ${parts.slice(1).join(' ').toUpperCase()}`;
}

// Every rider, as [pilotIndex, rider] pairs in card order
export function allRiders() {
    return [...riders.entries()];
}

export function initLaps() {
    const excludeSlowLaps = document.body.dataset.excludeSlowLaps === 'true';
    document.querySelectorAll('.pilot[data-laps]').forEach(card => {
        const pilotIndex = Number(card.dataset.pilotIndex);
        const times = JSON.parse(card.dataset.laps);
        const seconds = times.map(timeToSeconds);
        const limit = Math.min(...seconds) * SLOW_LAP_FACTOR;
        riders.set(pilotIndex, {
            card,
            name: card.dataset.name || `Rider ${pilotIndex + 1}`,
            times,
            seconds,
            sectors: JSON.parse(card.dataset.sectors || '[]'),
            lapRuns: JSON.parse(card.dataset.lapRuns || '[]'),
            stats: { sigma: null, slope: null, clean: 0 },
            included: seconds.map(s => !excludeSlowLaps || s <= limit),
        });
        syncButtons(pilotIndex);
        refresh(pilotIndex);
    });
}

export function toggleLap(pilotIndex, lapIndex) {
    const rider = riders.get(pilotIndex);
    if (!rider || !(lapIndex in rider.included)) return;
    rider.included[lapIndex] = !rider.included[lapIndex];
    syncButtons(pilotIndex);
    refresh(pilotIndex);
}

// Global toggle: excludes or re-includes lap 1 for every rider
export function toggleFirstLaps(button) {
    firstLapsExcluded = !firstLapsExcluded;
    riders.forEach((rider, pilotIndex) => {
        if (!rider.times.length) return;
        rider.included[0] = !firstLapsExcluded;
        syncButtons(pilotIndex);
        refresh(pilotIndex);
    });
    button.textContent = firstLapsExcluded ? 'Include lap 1 for all riders' : 'Exclude lap 1 for all riders';
    button.setAttribute('aria-pressed', String(firstLapsExcluded));
}

function lapRows(rider) {
    return [...rider.card.querySelectorAll('.lap-time[data-lap-index]')];
}

// Ticked state of every lap button, from rider.included
function syncButtons(pilotIndex) {
    const rider = riders.get(pilotIndex);
    lapRows(rider).forEach(row => {
        const button = row.querySelector('button');
        if (!button) return;
        const included = rider.included[Number(row.dataset.lapIndex)];
        button.classList.toggle('selected', included);
        button.classList.toggle('unselected', !included);
        button.setAttribute('aria-pressed', String(included));
    });
}

// Recomputes a rider's stats, then lets the charts and the comparison update
function refresh(pilotIndex) {
    const rider = riders.get(pilotIndex);
    const laps = rider.seconds.map((seconds, lap) => ({ lap, seconds })).filter(({ lap }) => rider.included[lap]);
    showPaceAndExtremes(pilotIndex, rider, laps);
    showBestSectors(pilotIndex, rider);
    showConsistency(pilotIndex, rider);
    listeners.forEach(listener => listener(pilotIndex));
}

function setText(id, text) {
    const element = document.getElementById(id);
    if (element) element.textContent = text;
}

function showPaceAndExtremes(pilotIndex, rider, laps) {
    const rows = lapRows(rider);
    rows.forEach(row => row.classList.remove('is-best'));
    if (!laps.length) {
        ['average-time', 'fastest-lap', 'slowest-lap'].forEach(id => setText(`${id}-${pilotIndex}`, '–'));
        return;
    }
    const values = laps.map(({ seconds }) => seconds);
    const fastest = Math.min(...values);
    setText(`average-time-${pilotIndex}`, formatTime(values.reduce((sum, s) => sum + s, 0) / values.length));
    setText(`fastest-lap-${pilotIndex}`, formatTime(fastest));
    setText(`slowest-lap-${pilotIndex}`, formatTime(Math.max(...values)));

    // Highlight the best lap among the included ones (the first, if tied)
    const best = laps.find(({ seconds }) => seconds === fastest);
    rows.find(row => Number(row.dataset.lapIndex) === best.lap)?.classList.add('is-best');
}

// Highlights the rider's best time in each sector (T1..T4) among the included laps,
// and shows the ideal lap: the sum of those best sectors
function showBestSectors(pilotIndex, rider) {
    const sectorCount = Math.max(0, ...rider.sectors.map(lap => lap.length));
    const best = Array(sectorCount).fill(Infinity);
    rider.sectors.forEach((lapSectors, lap) => {
        if (!rider.included[lap]) return;
        lapSectors.forEach((value, n) => {
            if (value) best[n] = Math.min(best[n], sectorToSeconds(value));
        });
    });

    lapRows(rider).forEach(row => {
        const lap = Number(row.dataset.lapIndex);
        row.querySelectorAll('.sector[data-value]').forEach(cell => {
            const n = Number(cell.dataset.sector);
            cell.classList.toggle('is-best-sector',
                rider.included[lap] && sectorToSeconds(cell.dataset.value) === best[n]);
        });
    });

    // Ideal lap: only when every sector has a time among the included laps
    const complete = sectorCount > 0 && best.every(Number.isFinite);
    setText(`ideal-lap-${pilotIndex}`, complete ? formatTime(best.reduce((sum, s) => sum + s, 0)) : '–');
}

// Consistency (spread of the clean laps) and degradation (lap time trend);
// the rank in consistency is filled in by ranking.js, which sees every rider
function showConsistency(pilotIndex, rider) {
    const clean = cleanLaps(rider.seconds, rider.included, rider.lapRuns);
    rider.stats = { sigma: consistency(clean), slope: degradation(clean), clean: clean.length };
    setText(`consistency-${pilotIndex}`, formatSpread(rider.stats.sigma));
    setText(`degradation-${pilotIndex}`, formatSlope(rider.stats.slope));
}
