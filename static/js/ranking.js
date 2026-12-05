// Consistency ranking: every rider sorted by the standard deviation of their
// clean laps (smallest spread first), with their degradation per lap.
// Re-sorted whenever a lap is ticked or unticked; also writes each rider's rank
// on their card.
//
// Riders with fewer than half the clean laps of the busiest rider (a crash on
// lap 8 of a race, a short practice) are listed after the others, unranked:
// a spread over a handful of laps isn't comparable with one over a full race.

import { allRiders, onRiderChange } from './laps.js';
import { formatSlope, formatSpread } from './stats.js';

// Share of the highest clean-lap count a rider needs to be ranked
const MIN_SHARE = 0.5;

let pending = false;

export function initRanking() {
    if (!document.getElementById('ranking-rows')) return;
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

function cell(text, className) {
    const td = document.createElement('td');
    td.textContent = text;
    if (className) td.className = className;
    return td;
}

function render() {
    const tbody = document.getElementById('ranking-rows');
    const riders = allRiders();
    const most = Math.max(0, ...riders.map(([, rider]) => rider.stats.clean));
    const rankable = ({ stats }) => stats.sigma != null && stats.clean >= most * MIN_SHARE;
    const bySigma = ([, a], [, b]) => (a.stats.sigma ?? Infinity) - (b.stats.sigma ?? Infinity);
    const ranked = riders.filter(([, rider]) => rankable(rider)).sort(bySigma);
    const unranked = riders.filter(([, rider]) => !rankable(rider)).sort(bySigma);
    const widest = Math.max(0, ...riders.map(([, rider]) => rider.stats.sigma ?? 0));

    tbody.replaceChildren();
    [...ranked, ...unranked].forEach(([pilotIndex, rider], position) => {
        const { sigma, slope, clean } = rider.stats;
        const rank = position < ranked.length ? position + 1 : null;
        const row = document.createElement('tr');
        if (!rank) {
            row.classList.add('is-unranked');
            row.title = sigma == null ? 'Fewer than 3 clean laps' : 'Too few clean laps to be ranked';
        }

        row.appendChild(cell(rank ?? '–', 'rank-pos'));

        const name = document.createElement('th');
        name.scope = 'row';
        const link = document.createElement('a');
        link.href = `#pilot-${pilotIndex}`;
        link.textContent = rider.name;
        name.appendChild(link);
        row.appendChild(name);

        // Spread, with a bar scaled to the least consistent rider
        const spread = cell('', 'rank-sigma');
        spread.dataset.label = 'Consistency σ';
        const wrap = document.createElement('div');
        wrap.className = 'rank-sigma-wrap';
        spread.appendChild(wrap);
        const value = document.createElement('span');
        value.textContent = formatSpread(sigma);
        wrap.appendChild(value);
        if (sigma != null && widest > 0) {
            const bar = document.createElement('span');
            bar.className = 'rank-bar';
            bar.style.setProperty('--w', `${Math.max(4, (sigma / widest) * 100).toFixed(1)}%`);
            bar.setAttribute('aria-hidden', 'true');
            wrap.appendChild(bar);
        }
        row.appendChild(spread);

        const trend = cell(formatSlope(slope), 'rank-slope');
        trend.dataset.label = 'Degradation';
        if (slope != null && Math.abs(slope) >= 0.005) trend.classList.add(slope > 0 ? 'is-slower' : 'is-faster');
        row.appendChild(trend);

        const laps = cell(clean, 'rank-laps');
        laps.dataset.label = 'Clean laps';
        row.appendChild(laps);

        tbody.appendChild(row);

        const badge = document.getElementById(`consistency-rank-${pilotIndex}`);
        if (badge) badge.textContent = rank ? `#${rank} of ${ranked.length}` : '';
    });
}
