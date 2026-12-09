// Results page entry point (loaded as an ES module, i.e. deferred: the DOM is ready).
//
// Buttons declare what they do with data-action instead of inline onclick
// handlers, which would need global functions.

import { initRiderCharts, toggleRiderChart } from './charts.js';
import { initComparison } from './comparison.js';
import { initLaps, toggleFirstLaps, toggleLap } from './laps.js';
import { initPositions } from './positions.js';
import { initRaceNav } from './race-nav.js';
import { initRanking } from './ranking.js';
import { initStandings, toggleRider } from './standings.js';
import { initSvgTrim } from './svg-trim.js';
import { initView, toggleCompact } from './view.js';

const pilotIndexOf = element => Number(element.closest('.pilot').dataset.pilotIndex);

const actions = {
    'toggle-lap': button => toggleLap(pilotIndexOf(button), Number(button.closest('.lap-time').dataset.lapIndex)),
    'toggle-chart': button => toggleRiderChart(pilotIndexOf(button), button),
    'toggle-first-laps': button => toggleFirstLaps(button),
    'toggle-compact': () => toggleCompact(),
    'toggle-rider': button => toggleRider(button),
};

document.addEventListener('click', event => {
    const button = event.target.closest('[data-action]');
    actions[button?.dataset.action]?.(button);
});

// Listeners first, so the comparison and charts see the initial lap selection
initRiderCharts();
initComparison();
initRanking();
initStandings();
initLaps();
// Needs the riders' laps, and the comparison pickers for its highlighted pair
initPositions();
initSvgTrim();
initRaceNav();
initView();
