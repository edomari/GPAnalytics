// Home page: the season → event → class → session → document pipeline.
// (Loaded as an ES module: deferred, so the form is already in the DOM.)

import { showLoading } from './loading.js';

const lights = document.querySelectorAll('.light');
const submitBtn = document.getElementById('submitBtn');
const yearSelect = document.getElementById('year');
const gpSelect = document.getElementById('granPrix');
const categorySelect = document.getElementById('category');
const sessionSelect = document.getElementById('sessionType');
const pdfSelect = document.getElementById('pdfUrl');
const form = document.getElementById('raceForm');

let currentSessionsData = [];

function setLight(index, on) {
    if (lights[index]) lights[index].classList.toggle('on', on);
}

function updateLights() {
    const hasYear = !!yearSelect.value;
    const hasGp = !!gpSelect.value;
    const hasCategory = !!categorySelect.value;
    const hasSession = !!sessionSelect.value;
    const hasPdf = !!pdfSelect.value;

    setLight(0, hasYear);
    setLight(1, hasGp);
    setLight(2, hasCategory);
    setLight(3, hasSession);
    setLight(4, hasPdf);

    submitBtn.disabled = !hasPdf;
}

function resetSelects(selectsToReset) {
    selectsToReset.forEach(sel => {
        sel.innerHTML = '<option value="">Waiting for the previous field...</option>';
        sel.disabled = true;
    });
    updateLights();
}

// 1. LOAD YEARS
async function loadSeasons() {
    try {
        const response = await fetch('/api/seasons');
        if (!response.ok) throw new Error("API Error");
        const data = await response.json();

        yearSelect.innerHTML = '<option value="" disabled selected>-- Select Year --</option>';
        data.forEach(season => {
            const option = document.createElement('option');
            option.value = season.id;
            option.textContent = season.year;
            yearSelect.appendChild(option);
        });
    } catch (error) {
        console.error("Error:", error);
        yearSelect.innerHTML = '<option value="" disabled selected>Server error</option>';
    }
}
loadSeasons();

// 2. LOAD CIRCUITS
yearSelect.addEventListener('change', async function() {
    resetSelects([gpSelect, categorySelect, sessionSelect, pdfSelect]);
    gpSelect.innerHTML = '<option value="">Loading...</option>';
    try {
        const response = await fetch(`/api/tracks/${this.value}`);
        const tracks = await response.json();

        if (!response.ok) throw new Error(tracks.error || "API Error");

        gpSelect.innerHTML = '<option value="" disabled selected>-- Select Circuit --</option>';
        // Grands Prix first, then the season's tests (e.g. the Valencia test), each in calendar order
        [['Grands Prix', false], ['Tests', true]].forEach(([label, isTest]) => {
            const group = tracks.filter(track => Boolean(track.test) === isTest);
            if (!group.length) return;
            const optgroup = document.createElement('optgroup');
            optgroup.label = label;
            group.forEach(track => {
                const option = document.createElement('option');
                option.value = track.id;
                option.textContent = track.name;
                optgroup.appendChild(option);
            });
            gpSelect.appendChild(optgroup);
        });
        gpSelect.disabled = false;
    } catch (error) {
        console.error(error);
        gpSelect.innerHTML = '<option value="">Loading error</option>';
    }
    updateLights();
});

// 3. LOAD CATEGORIES
gpSelect.addEventListener('change', async function() {
    resetSelects([categorySelect, sessionSelect, pdfSelect]);
    categorySelect.innerHTML = '<option value="">Loading...</option>';
    try {
        const response = await fetch(`/api/categories/${this.value}`);
        const categories = await response.json();

        if (!response.ok) throw new Error(categories.error || "API Error");

        categorySelect.innerHTML = '<option value="" disabled selected>-- Select Category --</option>';
        categories.forEach(cat => {
            const option = document.createElement('option');
            option.value = cat.id;
            option.textContent = cat.name;
            categorySelect.appendChild(option);
        });
        categorySelect.disabled = false;
    } catch (error) {
        console.error(error);
        categorySelect.innerHTML = '<option value="">Loading error</option>';
    }
    updateLights();
});

// 4. LOAD SESSIONS
categorySelect.addEventListener('change', async function() {
    resetSelects([sessionSelect, pdfSelect]);
    document.getElementById('sessionIdHidden').value = '';
    sessionSelect.innerHTML = '<option value="">Loading...</option>';
    try {
        const eventId = gpSelect.value;
        const response = await fetch(`/api/sessions/${eventId}/${this.value}`);
        const data = await response.json();

        if (!response.ok) throw new Error(data.error || "API Error");

        currentSessionsData = data;

        sessionSelect.innerHTML = '<option value="" disabled selected>-- Select Session --</option>';
        currentSessionsData.forEach(session => {
            const option = document.createElement('option');
            option.value = session.type;
            option.dataset.id = session.id;   // Session UUID → for classification fallback
            option.textContent = session.type;
            sessionSelect.appendChild(option);
        });
        sessionSelect.disabled = false;
    } catch (error) {
        console.error(error);
        sessionSelect.innerHTML = '<option value="">Loading error</option>';
    }
    updateLights();
});

// Update sessionIdHidden when the user chooses the session
sessionSelect.addEventListener('change', function() {
    const selected = sessionSelect.options[sessionSelect.selectedIndex];
    document.getElementById('sessionIdHidden').value = selected?.dataset?.id || '';
});

// 5. LOAD PDF
sessionSelect.addEventListener('change', function() {
    resetSelects([pdfSelect]);
    const sessionData = currentSessionsData.find(s => s.type === this.value);
    pdfSelect.innerHTML = '<option value="" disabled selected>-- Select PDF --</option>';

    if (sessionData?.files?.length > 0) {
        sessionData.files.forEach(fileObj => {
            if (!fileObj.url) return;
            const option = document.createElement('option');
            option.value = fileObj.url;
            option.textContent = fileObj.name;
            pdfSelect.appendChild(option);
        });
        pdfSelect.disabled = false;
    } else {
        pdfSelect.innerHTML = '<option value="">No documents available</option>';
    }
    updateLights();
});

pdfSelect.addEventListener('change', updateLights);

// SUBMIT: lights out, then the loading screen while the server parses the PDF
form.addEventListener('submit', function(event) {
    event.preventDefault();
    if (submitBtn.disabled) return;

    lights.forEach(l => { l.classList.remove('on'); l.classList.add('out'); });
    submitBtn.disabled = true;
    submitBtn.firstElementChild.textContent = 'Loading timing…';
    // e.g. "Valencia Test · MotoGP™ · FP1"
    const label = [gpSelect, categorySelect, sessionSelect]
        .map(select => select.options[select.selectedIndex]?.textContent.trim())
        .filter(Boolean)
        .join(' · ');
    setTimeout(() => {
        showLoading(label);
        form.submit();
    }, 350);
});

// Coming back with the browser's Back button: restore the button and lights
window.addEventListener('pageshow', function() {
    submitBtn.firstElementChild.textContent = 'Analyse session';
    lights.forEach(l => l.classList.remove('out'));
    updateLights();
});
