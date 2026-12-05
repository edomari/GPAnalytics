// Pace statistics from a rider's clean laps: consistency (standard deviation)
// and degradation (slope of a linear regression of lap time on lap number).
//
// Pure functions, no DOM: laps.js feeds them the ticked laps.

// Laps slower than this factor of the rider's best clean lap are not "clean"
// (garage, out and in laps, crashes, long-lap penalties), even when ticked
export const CLEAN_LAP_FACTOR = 1.05;

// Fewer clean laps than this and the numbers say more about noise than pace
export const MIN_LAPS = 3;

// Clean laps of a rider: ticked, not lap 1 (standing or rolling start, out lap)
// and within CLEAN_LAP_FACTOR of the best ticked lap.
// seconds: [lap time | NaN], included: [bool], lapRuns: [tyre run index | null] (optional)
// -> [{ lap, seconds, stint }]
//
// A stint is a run of laps without a break: it ends at a slow lap (pit stop,
// garage, crash) or when the tyre run changes, so in practice each run on track
// is a stint of its own, and a race is usually a single stint.
export function cleanLaps(seconds, included, lapRuns = []) {
    const ticked = seconds.filter((s, lap) => lap > 0 && included[lap] && Number.isFinite(s));
    if (!ticked.length) return [];
    const limit = Math.min(...ticked) * CLEAN_LAP_FACTOR;

    const laps = [];
    let stint = 0;
    seconds.forEach((s, lap) => {
        const slow = !Number.isFinite(s) || s > limit;
        const newRun = lap > 0 && (lapRuns[lap] ?? null) !== (lapRuns[lap - 1] ?? null);
        if (slow || newRun) stint++;
        if (lap > 0 && included[lap] && !slow) laps.push({ lap, seconds: s, stint });
    });
    return laps;
}

// Standard deviation (population) of the lap times, in seconds, or null
export function consistency(laps) {
    if (laps.length < MIN_LAPS) return null;
    const mean = laps.reduce((sum, { seconds }) => sum + seconds, 0) / laps.length;
    const variance = laps.reduce((sum, { seconds }) => sum + (seconds - mean) ** 2, 0) / laps.length;
    return Math.sqrt(variance);
}

// Degradation in seconds per lap (> 0: getting slower), or null.
//
// Least-squares slope of lap time on lap number, with each stint free to have
// its own level ("within" regression): a fresh tyre run starts faster again, and
// pooling runs together would hide the drop-off inside each of them. Stints
// with fewer than MIN_LAPS laps are left out.
export function degradation(laps) {
    const stints = new Map();
    laps.forEach(lap => {
        if (!stints.has(lap.stint)) stints.set(lap.stint, []);
        stints.get(lap.stint).push(lap);
    });

    let sxy = 0, sxx = 0, used = 0;
    stints.forEach(stint => {
        if (stint.length < MIN_LAPS) return;
        const meanX = stint.reduce((sum, { lap }) => sum + lap, 0) / stint.length;
        const meanY = stint.reduce((sum, { seconds }) => sum + seconds, 0) / stint.length;
        stint.forEach(({ lap, seconds }) => {
            sxy += (lap - meanX) * (seconds - meanY);
            sxx += (lap - meanX) ** 2;
        });
        used += stint.length;
    });
    return used >= MIN_LAPS && sxx > 0 ? sxy / sxx : null;
}

// 0.0834 -> "+0.08 s/lap", -0.012 -> "−0.01 s/lap"
export function formatSlope(slope) {
    if (slope == null) return '–';
    const rounded = Math.abs(slope) < 0.005 ? 0 : slope;
    const sign = rounded > 0 ? '+' : rounded < 0 ? '−' : '±';
    return `${sign}${Math.abs(rounded).toFixed(2)} s/lap`;
}

// 0.2134 -> "0.213 s"
export function formatSpread(sigma) {
    return sigma == null ? '–' : `${sigma.toFixed(3)} s`;
}
