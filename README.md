# GPAnalytics

![logo](images/GPAnalytics_logo.png)

**GPAnalytics** breaks down the official MotoGP timing documents lap by lap: race pace, sector times, top speeds, tyre runs and a head-to-head comparison for every rider of a session, with seasons going back to 2006.

> **Note:** It works for every class (MotoGP, Moto2, Moto3...) and session (practice, qualifying, sprint, race, tests), and reads the **Analysis** PDF of the session.
>
> GPAnalytics is an unofficial fan project, not affiliated with Dorna Sports or MotoGP™. See [License and disclaimer](#-license-and-disclaimer).

![Unticking a lap, opening a chart, switching to the dark theme and comparing two riders](images/screenshots/demo.gif)

---

## 🚀 Features

**Lap analysis**
- **PDF data extraction:** downloads and parses the official "Analysis" PDF of a session with `pypdf`, across the layouts used since 2006, including most older test documents.
- **Interactive pace:** tick or untick any lap to include or exclude it from a rider's average pace, best and worst lap. One button excludes lap 1 for everyone. Outside races, garage, out and in laps (more than 5% slower than the rider's best) start unticked.
- **Sector times and ideal lap:** T1–T4 for every lap, the rider's best sector times highlighted, and the ideal lap (the sum of the best sectors).
- **Top speed:** speed-trap speed for every lap, each rider's top speed, and the fastest of the session.
- **Consistency and degradation:** standard deviation of each rider's clean laps, with a ranking of the whole field, and the lap time trend per lap (e.g. "+0.08 s/lap") from a linear regression, each run on track fitted on its own.
- **Tyres (MotoGP, 2018 onwards):** front and rear compound of each run, slick or wet, and whether each tyre was new or already had laps on it.
- **Charts:** lap-time chart for each rider with `Chart.js`.

**Head-to-head**
- **Lap-by-lap comparison** of any two riders: lap and sector deltas coloured like the faster rider, a lap-time chart and, in races, the gap on track lap after lap.
- **Position by lap** (races and sprints): every rider's position at the end of each lap, worked out from the lap times, with the compared pair highlighted, the finishing order on the right and retirements marked.

**Session context**
- **Official classification:** real finishing position, DNFs, gap to the leader and to the rider ahead, lapped riders (races and sprints).
- **Conditions:** track (dry/wet), weather, air and asphalt temperature, humidity.
- **Event visuals:** event photo behind the header (with fallbacks to older photos of the circuit), circuit layout, country flag.
- **Rider cards:** portrait, number, and the team the rider was entered for at that event, with its colours.
- **Tests:** Valencia, Sepang, Jerez and the other test sessions are listed with the Grands Prix.
- **Navigation:** previous / next round (or test) with the same class, session and document; every results page has a shareable URL.

**Interface**
- **Dark and light theme**, following the system setting until you pick one.
- **Loading screen** while the timing document is analysed.
- **Responsive:** on phones the comparison table turns into a stacked view.
- **Fast:** analyses are cached, rider profiles are fetched in parallel, and the official images are served as small WebP thumbnails.

---

## 📸 Screenshots

| Pick a session | Results: header, conditions and head-to-head |
|---|---|
| ![Session picker](images/screenshots/home.webp) | ![Results page](images/screenshots/results.webp) |

**Rider cards (dark theme):** pace, ideal lap, top speed, tyre runs, sector times and speed for every lap.

![Rider cards in the dark theme](images/screenshots/cards-dark.webp)

**On a phone:** stacked comparison table and rider card.

<img src="images/screenshots/mobile.webp" alt="Mobile views" width="520">

---

## 🛠️ Tech Stack

**Backend:**
- Python 3 and Flask
- Requests & urllib3 (connection pooling, retries with backoff)
- pypdf (PDF parsing and text extraction)
- Pillow (downscales the official rider, team and event images to WebP thumbnails)
- Data: the official MotoGP results API (PulseLive) and timing documents

**Frontend:**
- HTML5 / CSS3 (CSS variables for the light and dark themes, Grid/Flexbox)
- Vanilla JavaScript ES modules, no build step
- Chart.js (charts)

**Development:**
- pytest, ruff, mypy and pre-commit

---

## ⚙️ Installation & Setup

1. **Clone the repository:**
   ```bash
   git clone https://github.com/edomari/GPAnalytics.git
   cd GPAnalytics
   ```

2. **Create and activate a virtual environment:**
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows use: venv\Scripts\activate
   ```

3. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Run the application:**
   ```bash
   python app.py
   ```

5. **Open the app:** go to `http://127.0.0.1:5000` in your browser.

### Development

```bash
pip install -r requirements-dev.txt
pre-commit install   # runs ruff, mypy and the tests before each commit

pytest               # unit tests (offline)
ruff check .         # lint
mypy                 # type check
```

---

## 📖 Usage

1. **Select the session:** on the homepage, pick the championship year, the event (Grand Prix or test), the class and the session.
2. **Select the document:** choose the "Analysis" PDF, then click **Analyse session**.
3. **Analyse the pace:**
   - Tick or untick laps to include or exclude them from each rider's pace; use "Exclude lap 1 for all riders" for a quick baseline.
   - Click "Show chart" under a rider to see their lap times.
   - Pick two riders in the lap-by-lap comparison to see where one gains on the other.
   - Use the arrows under the header to open the same session at the previous or next round.
   - Switch between the light and dark theme with the button in the top bar.

---

## 📝 To-do list

- [x] Free practice, qualifying and test support
- [x] Head-to-head support
- [x] Track images in results
- [x] Slow loading fix (caching, parallel requests, image thumbnails, loading screen)
- [ ] No-portrait handling (fallback silhouette or initials)
- [ ] Moto2/Moto3 2018 Valencia test format (MyLaps/Orbits PDF)
- [ ] Export (CSV/JSON of the laps, PNG of the charts)

---

## 📜 License and disclaimer

The source code of GPAnalytics is released under the [MIT License](LICENSE).

GPAnalytics is an **unofficial** project for personal and educational use. It is **not affiliated with, endorsed by or sponsored by** Dorna Sports S.L., MotoGP™, the teams or the riders.

- **MotoGP™**, the class names, team names and logos are trademarks of their respective owners.
- The timing data, results, rider and team pictures, event photos and circuit layouts are fetched at run time from the official MotoGP websites and remain the property of Dorna Sports S.L. and their respective owners. They are **not covered by the MIT License**.
- The figures shown (pace, ideal lap, gaps, top speed, tyre data) are computed from the official documents and may contain errors: refer to the official MotoGP results for anything that matters.
