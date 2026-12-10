# Team 6104: 2026 FIRST Israel Off Season (`2026isios`) toolkit

Two tools:

1. **`compilation/make_compilation.py`** downloads the two FIRST Israel livestreams (Day 1 `3KCvXGgTzYk`,
   Day 2 `Dv9GUuERYiA`), finds every 6104 match by reading the on-screen scoreboard with OCR, and writes
   **one MP4** with a title card and a chapter per match.
2. **`analyzer/`** compares 6104 with every other team on speed, FUEL (balls) scored, BPS, cycle time, OPR,
   FUEL component OPRs and EPA, and writes coach-style feedback (Driving / Programming / Robot / Strategy).

6104's matches: qm5, qm10, qm13, qm19, qm27, qm32 (Dec 7) and qm42, qm46, qm49 (Dec 8). Record 3-6, rank 28/36.

## Setup (Windows / macOS / Linux)

```
pip install -r requirements.txt
```
Install **ffmpeg** and **tesseract** too (Windows: `winget install Gyan.FFmpeg` and `winget install UB-Mannheim.TesseractOCR`,
then reopen the terminal. macOS: `brew install ffmpeg tesseract`).

## 1. Build the match compilation (run on your own computer)

```
cd frc6104
python compilation/make_compilation.py
```
* It downloads a small 360p copy of each day for scanning (~1-2 GB/day), OCRs one frame every 4 s (a few
  minutes), then downloads **only** the 9 match sections in 1080p. Output: `6104_2026isios_all_matches.mp4`
  plus `6104_2026isios_all_matches.segments.json` (the analyzer needs it).
* `--detect-only` only prints each match's YouTube link and timestamp.
* If OCR misses a match, the tool places it from the schedule drift of the matches it did find and marks it
  "(approx. time)". You can fix a match by hand with `--manual fix.json` → `{"2026isios_qm5": [start_s, end_s]}`.
* If YouTube says "Sign in to confirm you're not a bot", add
  `--yt-dlp-arg=--cookies-from-browser --yt-dlp-arg=chrome` (uses your own browser's login).
* Run it again after an interruption and it resumes: work files are kept in `work_2026isios/`.

## 2. Analyse

Stats only (official data, no video needed, ~10 s):
```
python -m analyzer event
```
With video (every match in parallel, then the full report):
```
python -m analyzer compilation 6104_2026isios_all_matches.mp4 --segments 6104_2026isios_all_matches.segments.json --skip-title 6
```
One clip: `python -m analyzer video clip.mp4 --match qm5`. Real metres instead of pixels: run
`python -m analyzer calibrate clip.mp4 --t 30 --out cam.json` once per camera angle, click the field landmarks, and pass `--homography cam.json`.

Outputs in `analyzer_output/`: `team_comparison.md/.csv` (every team), per-match six-robot tables,
`event_report.md` (OPR/DPR/CCWM, schedule luck, winnable losses, alliance selection), `charts/*.png` and `summary.json`.

### What each number means
| column | source | meaning |
|---|---|---|
| fuel/match **[est]** | official alliance FUEL per match, split by FUEL component OPR | balls scored per match |
| scored BPS **[est]** | fuel/match ÷ 110 s of active-HUB time | match-average scoring rate |
| shooting BPS **[video]** | balls ÷ seconds inside shooting bursts | how fast the shooter empties |
| shots/match **[video]** | balls seen leaving the robot | shots, not makes |
| median cycle **[video]** | start of one burst → start of the next | collect + drive + shoot |
| avg / p90 / max speed **[video]** | tracked bumper position, smoothed | px/s, or m/s with a homography |

Video numbers are estimates: balls hidden behind robots or the HUB are missed, and pixel speeds are distorted
by perspective. Compare robots inside the same footage. Tune the FUEL colour (`shots.hsv_ranges`) and the
field zones in `analyzer/config/default.yaml` to your footage.

Tests: `python -m pytest -q analyzer/tests` (synthetic match with known speeds/shots/cycles).
