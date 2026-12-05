// Track layout: trim the empty margins of the SVG so the track fills its box.
// The official layouts are square SVGs with the circuit drawn somewhere inside,
// so a fixed CSS crop would cut some of them. Instead we draw the SVG on a
// canvas, find the bounding box of what is actually drawn, and tighten the
// SVG's viewBox to it. The result stays a vector and is never cut.
// If anything fails, the original (whole) image is simply left in place.

export function initSvgTrim() {
    document.querySelectorAll('img[data-autocrop]').forEach(img => {
        if (img.src.includes('/svg?')) trimSvgMargins(img).catch(() => {});
    });
}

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
