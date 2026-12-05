// Lap and sector time conversions.

// "1:30.452" or, for laps of an hour or more (garage time in tests), "3:42:46.250"
export function timeToSeconds(time) {
    return time.split(':').reduce((total, part) => total * 60 + parseFloat(part), 0);
}

export function formatTime(seconds) {
    const hours = Math.floor(seconds / 3600);
    const minutes = Math.floor((seconds % 3600) / 60);
    const secs = (seconds % 60).toFixed(3).padStart(6, '0');
    return hours > 0
        ? `${hours}:${String(minutes).padStart(2, '0')}:${secs}`
        : `${minutes}:${secs}`;
}

// Sector time ("28.615" or, after a long pit stop, "2:34.760") in seconds
export function sectorToSeconds(value) {
    return value.includes(':') ? timeToSeconds(value) : parseFloat(value);
}
