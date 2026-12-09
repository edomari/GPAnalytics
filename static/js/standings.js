// Compact view standings: one row per rider with their best sectors, best lap,
// pace and (outside races) the gap to the fastest lap of the session, all from
// the ticked laps. The session's best sectors and lap are highlighted.
// Re-computed whenever a lap is ticked or unticked.
//
// A click on a row opens the rider's card (stats, laps, chart) below it.

import { allRiders, onRiderChange } from './laps.js';
import { formatTime, sectorToSeconds } from './time.js';

const SECTORS = 4;
let pending = false;

export function initStandings() {
    if (!document.querySelector('.pilot-row')) return;
    // Batched: ticking "exclude lap 1" refreshes every rider in one go
    onRiderChange(() => {
        if (pending) return;
        pending = true;
        queueMicrotask(() => {
            pending = false;
            render();
        });
    });
}

export function toggleRider(button) {
    const open = button.closest('.pilot').classList.toggle('is-open');
    button.setAttribute('aria-expanded', String(open));
}

// Best lap, average and best sector times (seconds, null if none) of the ticked laps
function summary(rider) {
    const laps = rider.seconds.filter((s, lap) => rider.included[lap] && Number.isFinite(s));
    const sectors = Array.from({ length: SECTORS }, (_, n) => {
        const values = rider.sectors
            .filter((_, lap) => rider.included[lap])
            .map(lapSectors => lapSectors[n])
            .filter(Boolean)
            .map(sectorToSeconds);
        return values.length ? Math.min(...values) : null;
    });
    return {
        best: laps.length ? Math.min(...laps) : null,
        pace: laps.length ? laps.reduce((sum, s) => sum + s, 0) / laps.length : null,
        sectors,
    };
}

const minOf = values => {
    const known = values.filter(v => v != null);
    return known.length ? Math.min(...known) : null;
};

function render() {
    const rows = allRiders().map(([, rider]) => [rider.card.querySelector('.pilot-row'), summary(rider)]);
    const sessionBest = minOf(rows.map(([, s]) => s.best));
    const sectorBest = Array.from({ length: SECTORS }, (_, n) => minOf(rows.map(([, s]) => s.sectors[n])));

    rows.forEach(([row, { best, pace, sectors }]) => {
        if (!row) return;
        row.querySelectorAll('[data-row-sector]').forEach(cell => {
            const n = Number(cell.dataset.rowSector);
            const value = sectors[n];
            cell.textContent = value == null ? '–' : value.toFixed(3);
            cell.classList.toggle('is-session-best', value != null && value === sectorBest[n]);
        });

        const bestCell = row.querySelector('[data-row="best"]');
        bestCell.textContent = best == null ? '–' : formatTime(best);
        bestCell.classList.toggle('is-session-best', best != null && best === sessionBest);

        row.querySelector('[data-row="pace"]').textContent = pace == null ? '–' : formatTime(pace);

        const gap = row.querySelector('[data-row="gap"]');
        if (gap) gap.textContent = best == null || best === sessionBest ? '–' : `+${(best - sessionBest).toFixed(3)}`;
    });
}
