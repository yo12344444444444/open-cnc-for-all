# 6104 at 2026isios: event statistics report

_Generated 2026-12-10 11:02 by `python -m analyzer stats`. Sources: match CSV (scores), saved TBA event page (COPR, rankings, alliances), Statbotics v3 API (2026 EPA). Ratings below use qualification matches only unless noted._

## Key findings
1. **Robot better than its record.** OPR 85.0 ranks 15/36 (percentile 60), but 6104 finished 28/36 in the rankings at 3-6-0. OPR expected 3.8 wins.
2. **Very weak partners.** Partners averaged 57.9 OPR against an event mean of 87.6 (-29.7). Opponents averaged 88.7 (+1.1). That is schedule difficulty 6/36 (1 = hardest). 6104's alliances scored -20.8 points per match against the OPR prediction.
3. **Winnable losses:** qm13 (lost by 9; needed 100 pts from 6104, 1.17x its OPR), qm5 (lost by 23; needed 8 pts from 6104, 0.09x its OPR). The other losses were out of reach for 6104 even with a very good match.
4. **Scoring profile (TBA COPR).** Weakest area: Hub Auto Fuel Count 10.7 (rank 23, event median 13.4, best 63). Strongest area: Hub Endgame Fuel Count 28.9 (rank 9, percentile 77).
5. **Alliance selection:** 9 of 16 picked teams had a lower qual OPR than 6104 (5928, 4661, 6740, 10935, 2679, 11905, 1942, 7845, 8175), and 6104 was not picked. Rank and visibility mattered more than scoring output. Scouting outreach could have changed this.
6. **No TOWER points at this event.** Every tower COPR and every 'Avg Tower' ranking value is 0. At this off-season the whole game was FUEL, so the endgame climb did not count here.

## 6104 summary
| Metric | Value |
|---|---|
| Qual record (from CSV scores) | 3-6-0 |
| Qual record (TBA rankings) | 3-6-0 |
| TBA rank | 28/36 (RS 1.44, avg match 196.33) |
| OPR | 84.98 (rank 15/36, percentile 60) |
| DPR (lower is better) | 97.26 (rank by lowest 19/36) |
| CCWM | -12.28 (rank 20/36) |
| OPR incl. playoffs | 80.39 |
| Statbotics 2026 EPA | 44.68 (world rank 1535, percentile 58.8, Israel rank 39) **pre-season prior, no 2026 matches counted** |
| Event mean OPR | 87.56 |
| OPR fit residual std (per alliance score) | 91.0 pts |

Statbotics EPA breakdown: auto_points 9.74, teleop_points 23.86, endgame_points 11.07, auto_fuel 9.40, transition_fuel 1.60, first_shift_fuel 11.36, second_shift_fuel 10.89, endgame_fuel 10.46, teleop_fuel 34.31, total_fuel 43.71, total_tower 0.96

## 6104 match by match (qualifications)
Predicted margins use the sum of each alliance's OPR, either in-sample or re-fitted without that match (LOO). The EPA margin is the Statbotics EPA sum scaled to this event (k = 1.13). Luck = actual margin minus the in-sample OPR prediction. Contribution = alliance score minus the partners' OPR, which is the most 6104 could have added. Decisive = the team whose OPR distance from the event mean helped the winner most; 'flip' means taking that away flips the predicted result.

| Match | Stn | Partners (OPR) | Opponents (OPR) | Score | W/L | Margin | Pred OPR | Pred LOO | Pred EPA | P(win) | Luck | 6104 contrib | vs OPR | Decisive |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| qm5 | R2 | 3211 (36), 11905 (30) | 5715 (92), 8223 (32), 2679 (3) | 50-73 | L | -23 | +24 | +49 | n/a | 57% | -47 | -16 | -101 | 11905 (flip) |
| qm10 | R1 | 5715 (92), 9740 (-9) | 3388 (11), 8175 (31), 10695 (35) | 57-39 | W | +18 | +91 | +125 | +65 | 76% | -73 | -26 | -111 | 3388 |
| qm13 | R3 | 11329 (-30), 5928 (22) | 5990 (103), 9740 (-9), 3065 (5) | 82-91 | L | -9 | -22 | -30 | -166 | 43% | +12 | 90 | +5 | 11329 (flip) |
| qm19 | R1 | 5990 (103), 7845 (57) | 1690 (276), 4590 (234), 11905 (30) | 102-500 | L | -398 | -295 | -249 | n/a | 1% | -103 | -58 | -143 | 1690 |
| qm27 | B3 | 8175 (31), 11070 (1) | 1574 (228), 2230 (115), 4586 (-18) | 240-327 | L | -87 | -208 | -268 | -168 | 5% | +121 | 208 | +123 | 1574 |
| qm32 | B2 | 3316 (159), 2230 (115) | 2231 (302), 1942 (-21), 3211 (36) | 650-397 | W | +253 | +42 | -53 | -149 | 63% | +211 | 376 | +292 | 1942 (flip) |
| qm42 | B1 | 11390 (74), 4586 (-18) | 7039 (87), 9739 (44), 10935 (-8) | 69-259 | L | -190 | +19 | +126 | -118 | 56% | -209 | 13 | -72 | 4586 (flip) |
| qm46 | B3 | 7039 (87), 4320 (77) | 5614 (165), 5951 (208), 4744 (219) | 295-638 | L | -343 | -344 | -346 | -102 | 0% | +1 | 132 | +46 | 4744 |
| qm49 | B3 | 6740 (-4), 4744 (219) | 2679 (3), 2096 (116), 4320 (77) | 262-258 | W | +4 | +105 | +154 | +47 | 79% | -101 | 46 | -39 | 4744 (flip) |

<details><summary>Partner/opponent Statbotics EPA per match</summary>

| Match | Partners EPA | Opponents EPA | Raw EPA margin |
|---|---|---|---|
| qm5 | 3211: 55.4, 11905: n/a | 5715: 70.1, 8223: 53.8, 2679: 42.5 | n/a |
| qm10 | 5715: 70.1, 9740: 50.1 | 3388: 41.8, 8175: 50.3, 10695: 15.3 | 57.4 |
| qm13 | 11329: 23.7, 5928: 41.0 | 5990: 134.9, 9740: 50.1, 3065: 71.2 | -146.8 |
| qm19 | 5990: 134.9, 7845: 67.9 | 1690: 302.6, 4590: 128.6, 11905: n/a | n/a |
| qm27 | 8175: 50.3, 11070: 23.7 | 1574: 93.4, 2230: 118.2, 4586: 56.2 | -149.0 |
| qm32 | 3316: 63.7, 2230: 118.2 | 2231: 204.4, 1942: 98.3, 3211: 55.4 | -131.6 |
| qm42 | 11390: 23.7, 4586: 56.2 | 7039: 133.0, 9739: 27.5, 10935: 68.5 | -104.4 |
| qm46 | 7039: 133.0, 4320: 75.6 | 5614: 120.4, 5951: 144.2, 4744: 79.5 | -90.7 |
| qm49 | 6740: 76.3, 4744: 79.5 | 2679: 42.5, 2096: 40.9, 4320: 75.6 | 41.4 |

</details>

## What 6104 needed to win each loss
Needed contribution = 6104's estimated contribution + points gap + 1. Ratio = needed / 6104's OPR (85.0). FUEL is 1 point per ball in an active HUB, so the gap is also the number of extra balls needed.

| Match | Lost by | Est. contribution | Needed | Needed / OPR | Verdict |
|---|---|---|---|---|---|
| qm5 | 23 | -16.0 | 8.0 | 0.1 | winnable at 6104's normal level: partners/opponents under- or over-performed |
| qm13 | 9 | 89.8 | 99.8 | 1.2 | needed an above-average but realistic 6104 performance |
| qm19 | 398 | -58.1 | 340.9 | 4.0 | out of reach for 6104 alone: alliance was outclassed |
| qm27 | 87 | 208.1 | 296.1 | 3.5 | out of reach for 6104 alone: alliance was outclassed |
| qm42 | 190 | 12.7 | 203.7 | 2.4 | needed a career-best performance |
| qm46 | 343 | 131.5 | 475.5 | 5.6 | out of reach for 6104 alone: alliance was outclassed |

## Schedule strength
| Metric | 6104 | Event |
|---|---|---|
| Avg partner OPR | 57.9 | 87.6 |
| Avg opponent OPR | 88.7 | 87.6 |
| SOS index (3*opp avg - 2*partner avg) | 150.2 | 87.6 |
| SOS rank (1 = hardest) | 6/36 |  |
| Expected wins (OPR win probability) | 3.8 |  |
| Actual wins | 3 |  |
| Mean luck (pts/match) | -20.8 |  |

## 6104 component OPR profile (from TBA)
Percentile is relative to all teams at the event. Components that are 0 for every team were not scored at this event.

| Component | 6104 | Rank | Percentile | Event median | Event max |
|---|---|---|---|---|---|
| OPR | 85.0 | 15 | 60.0 | 65.5 | 322.1 |
| Hub Auto Fuel Count | 10.7 | 23 | 37.1 | 13.4 | 63.0 |
| Hub Teleop Fuel Count | 67.2 | 14 | 62.9 | 46.9 | 231.9 |
| Hub Endgame Fuel Count | 28.9 | 9 | 77.1 | 12.4 | 73.9 |
| Hub Total Fuel Count | 77.9 | 16 | 57.1 | 64.0 | 289.4 |
| Hub Transition Fuel Count | 7.4 | 14 | 62.9 | 4.4 | 30.0 |
| Hub Shift 1 Fuel Count | 3.8 | 19 | 48.6 | 4.4 | 27.4 |
| Hub Shift 2 Fuel Count | 12.8 | 19 | 48.6 | 13.2 | 76.4 |
| Hub Shift 3 Fuel Count | 1.6 | 22 | 40.0 | 4.7 | 32.6 |
| Hub Shift 4 Fuel Count | 12.7 | 13 | 65.7 | 8.6 | 73.3 |
| Hub First Active Shift Count | 16.6 | 17 | 54.3 | 15.8 | 95.6 |
| Hub Second Active Shift Count | 14.3 | 19 | 48.6 | 14.5 | 76.4 |
| Hub Uncounted | 0.0 | - | all 0 | 0.0 | 0.0 |
| autoTowerPoints | 0.0 | - | all 0 | 0.0 | 0.0 |
| endGameTowerPoints | 0.0 | - | all 0 | 0.0 | 0.0 |
| energizedAchieved | 0.1 | 21 | 42.9 | 0.2 | 0.7 |
| foulPoints | 0.9 | 22 | 40.0 | 2.1 | 10.7 |
| g206Penalty | 0.0 | - | all 0 | 0.0 | 0.0 |
| majorFoulCount | 0.4 | 8 | 80.0 | 0.1 | 0.8 |
| minorFoulCount | 0.2 | 10 | 74.3 | 0.1 | 0.6 |
| rp | 0.4 | 22 | 40.0 | 0.7 | 2.6 |
| superchargedAchieved | 0.1 | 12 | 68.6 | 0.0 | 0.6 |
| totalAutoPoints | 10.7 | 23 | 37.1 | 13.4 | 63.0 |
| totalPoints | 78.8 | 15 | 60.0 | 67.0 | 293.6 |
| totalTeleopPoints | 67.2 | 14 | 62.9 | 46.9 | 231.9 |
| totalTowerPoints | 0.0 | - | all 0 | 0.0 | 0.0 |
| traversalAchieved | 0.0 | - | all 0 | 0.0 | 0.0 |

## Stats-based feedback (rule engine)
These rules use statistics only. Run the video module for driving and mechanism feedback based on movement.

### Driving
- **P2**: Major-foul COPR is 0.44 per match (rank 8 of the event). Each MAJOR FOUL gives the opponent 15 points. TBA's per-alliance foul counts are not tied to one robot, and we have not checked who the count is charged to.
  - What to do: Watch the match video for G-rule contacts (pinning, contact in protected areas, too many game pieces). Use the video module's contact metric to find each one.
  - Why this fired: `copr.majorfoulcount.rank` = 8 <= 8 (rule `fouls_major`)

### Programming/Autonomous
- **P1**: Auto FUEL is 10.7 per match (event rank 23, median 13.4). AUTO also decides which HUB goes inactive first, so it is worth more than the raw points.
  - What to do: Make a reliable preload-plus-pickup auto (score the preload, then collect from the neutral zone or depot and score again) the top software priority. Check odometry drift and shooter spin-up time in auto logs.
  - Why this fired: `copr.hub_auto_fuel_count.percentile` = 37.1 < 40 (rule `auto_fuel_low`)

### Robot design/mechanism
_No rule fired for this section with the data available._

### Strategy
- **P2**: Alliances with 6104 scored on average -21 points below the OPR prediction (expected wins 3.8 vs actual 3).
  - What to do: Do pre-match strategy with partners: who collects where, who shoots in which shift, and what to do if a partner robot dies. Weak or broken partners cost more than opponents did.
  - Why this fired: `stats.mean_luck` = -20.8 < -15 (rule `alliance_underperformed`)
- **P2**: OPR rank 15/36 (percentile 60) is much better than the record (3-6).
  - What to do: This robot is pick-list material. A one-page "why pick us" sheet (cycle count, auto paths, reliability) helps captains notice it.
  - Why this fired: `stats.opr_percentile` = 60 >= 50 (rule `opr_vs_rank_gap`)
- **P3**: END GAME FUEL (28.9, percentile 77) is a relative strength, since both HUBs are active in the last 30 s.
  - What to do: Arrive at END GAME with a full hopper. Plan the last alliance shift so that the robot collects while its HUB is inactive.
  - Why this fired: `copr.hub_endgame_fuel_count.percentile` = 77.1 >= 60 (rule `endgame_fuel_relative_strength`)
- **P3**: The qualification schedule was among the hardest at the event (rank 6 of 36: weak partners and average-or-better opponents).
  - What to do: The ranking undersells the robot. Bring OPR/COPR numbers to alliance selection and talk to the scouts of top captains.
  - Why this fired: `stats.sos_rank` = 6 <= 9 (rule `tough_schedule`)

## Event team table (ranked by qual OPR)
| # | Team | Name | OPR | DPR | CCWM | OPR all | EPA | EPA # | TBA # | W-L-T | Auto fuel | Teleop fuel |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 2630 | Thunderbolts | 322.2 | 109.1 | 213.1 | 312.4 | 166.1 | 3 | 2 | 8-1-0 | 57.5 | 231.9 |
| 2 | 2231 | OnyxTronix | 301.6 | 149.6 | 152.0 | 336.4 | 204.4 | 2 | 5 | 6-3-0 | 63.0 | 207.0 |
| 3 | 1690 | Orbit | 276.3 | 77.0 | 199.4 | 309.9 | 302.6 | 1 | 1 | 9-0-0 | 29.1 | 229.2 |
| 4 | 4590 | GreenBlitz | 234.1 | -23.1 | 257.2 | 225.0 | 128.6 | 7 | 3 | 8-1-0 | 34.3 | 178.3 |
| 5 | 1574 | MisCar | 227.7 | 41.1 | 186.6 | 216.6 | 93.4 | 11 | 4 | 8-1-0 | 11.6 | 198.3 |
| 6 | 4744 | Da Vinci | 219.4 | 71.2 | 148.1 | 204.7 | 79.5 | 12 | 6 | 7-2-0 | 48.8 | 159.0 |
| 7 | 5951 | Makers Assemble | 208.4 | 121.4 | 87.1 | 209.2 | 144.2 | 4 | 7 | 6-3-0 | 33.1 | 156.5 |
| 8 | 5614 | Team Sycamore | 164.7 | 119.6 | 45.2 | 174.1 | 120.4 | 8 | 12 | 4-5-0 | 28.5 | 121.5 |
| 9 | 3316 | D-Bug | 158.9 | 140.8 | 18.1 | 154.3 | 63.7 | 19 | 18 | 4-5-0 | 50.4 | 101.4 |
| 10 | 2096 | RoboActive | 115.9 | 79.4 | 36.6 | 116.7 | 40.9 | 29 | 13 | 5-4-0 | 13.9 | 98.2 |
| 11 | 2230 | General Angels | 114.6 | 113.6 | 1.1 | 112.5 | 118.2 | 9 | 9 | 5-4-0 | 38.2 | 68.0 |
| 12 | 5990 | TRIGON | 103.0 | 81.4 | 21.6 | 105.1 | 134.9 | 5 | 10 | 6-3-0 | 25.5 | 73.3 |
| 13 | 5715 | DRC | 91.9 | 104.4 | -12.6 | 90.1 | 70.1 | 16 | 16 | 5-4-0 | 2.4 | 79.1 |
| 14 | 7039 | ❌⭕ | 86.7 | 20.9 | 65.8 | 101.8 | 133.0 | 6 | 8 | 6-3-0 | 21.8 | 64.3 |
| 15 | **6104** | Desert Eagles in memory of Y | 85.0 | 97.3 | -12.3 | 80.4 | 44.7 | 25 | 28 | 3-6-0 | 10.7 | 67.2 |
| 16 | 4320 | The Joker | 76.8 | 143.3 | -66.5 | 77.0 | 75.6 | 14 | 32 | 2-7-0 | 9.5 | 63.3 |
| 17 | 4661 | Cypher | 74.0 | 203.0 | -129.0 | 48.7 | 34.2 | 30 | 22 | 3-6-0 | 15.9 | 62.9 |
| 18 | 11390 | Habsor | 73.9 | 135.6 | -61.7 | 65.6 | 23.7 | 34 | 26 | 3-6-0 | 16.1 | 52.1 |
| 19 | 7845 | 8BIT | 57.2 | 33.9 | 23.2 | 73.5 | 67.9 | 18 | 14 | 6-3-0 | 18.1 | 41.6 |
| 20 | 9739 | Firefly | 43.9 | 104.3 | -60.4 | 36.2 | 27.5 | 31 | 31 | 3-6-0 | 15.1 | 17.3 |
| 21 | 3211 | The Y Team | 36.3 | 261.7 | -225.3 | 29.0 | 55.4 | 21 | 34 | 1-8-0 | 4.4 | 41.5 |
| 22 | 10695 | Galileo | 34.8 | 113.5 | -78.7 | 26.4 | 15.3 | 35 | 15 | 4-5-0 | 12.0 | 36.3 |
| 23 | 8223 | Mariners | 31.8 | 14.5 | 17.3 | 42.3 | 53.8 | 22 | 11 | 6-3-0 | 14.4 | 27.6 |
| 24 | 8175 | Piece of Mind | 31.0 | 77.9 | -46.9 | 45.2 | 50.3 | 23 | 19 | 4-5-0 | 13.0 | 26.0 |
| 25 | 11905 | Pulse | 29.7 | -8.2 | 37.9 | 38.8 | n/a | n/a | 20 | 5-4-0 | 1.2 | 31.2 |
| 26 | 5928 | MetalBoost | 22.4 | 16.0 | 6.4 | 57.5 | 41.0 | 28 | 29 | 3-6-0 | 13.8 | 13.6 |
| 27 | 3388 | Flash in memory of Margarita | 11.0 | 89.7 | -78.7 | 13.0 | 41.8 | 27 | 35 | 1-8-0 | -3.7 | 18.9 |
| 28 | 3065 | Jatt High School | 4.9 | 135.3 | -130.4 | 0.9 | 71.2 | 15 | 30 | 3-6-0 | -7.9 | 14.6 |
| 29 | 2679 | Atlantis | 3.2 | 14.7 | -11.5 | 7.9 | 42.5 | 26 | 24 | 3-6-0 | 11.3 | 1.4 |
| 30 | 11070 | RoboRex | 0.9 | 171.0 | -170.1 | -1.5 | 23.7 | 32 | 36 | 1-8-0 | 3.6 | 4.5 |
| 31 | 6740 | G3 - Glue Gun & Glitter | -3.5 | 106.5 | -110.0 | -8.4 | 76.3 | 13 | 27 | 3-6-0 | -1.4 | 4.0 |
| 32 | 10935 | Krono | -8.3 | -56.7 | 48.4 | -13.7 | 68.5 | 17 | 17 | 5-4-0 | 10.0 | -11.5 |
| 33 | 9740 | CANBus in memory of Roney Ta | -9.2 | 69.2 | -78.4 | -14.7 | 50.1 | 24 | 21 | 5-4-0 | 3.3 | 1.9 |
| 34 | 4586 | PRIMO | -17.7 | 53.4 | -71.1 | -15.4 | 56.2 | 20 | 23 | 4-5-0 | 5.4 | -10.2 |
| 35 | 1942 | Cinderella Tel-Nof | -21.5 | 56.0 | -77.5 | -16.2 | 98.3 | 10 | 33 | 3-6-0 | 1.8 | -11.1 |
| 36 | 11329 | G-Force | -30.1 | 114.1 | -144.2 | -31.6 | 23.7 | 33 | 25 | 4-5-0 | 4.4 | -19.4 |

6104 EPA percentile at this event: 29 (EPA rank 25/35).

## Data checks and caveats
- Our least-squares OPR matches TBA's published OPR for 36 teams: max |diff| 1.02e-12, correlation 1.000000, identical ranking: True.
- W/L from CSV scores matches the TBA rankings record (3-6-0).
- EPA-to-event scale fit: k = 1.130, correlation of alliance EPA sum vs actual score 0.70 over 99 alliances.
- Statbotics returned no EPA for 1 teams: [11905]
- Statbotics EPA for 27/36 teams has never been updated by a played 2026 match (record count 0, EPA == start value): it is a pre-season prior, not a measured rating. Treat EPA-based predictions as weak.
- With about 9 matches per team, a single OPR has a standard error of about 53 points. Treat small OPR differences as noise.
- Statbotics lists these 2026 season events for 6104: 2026isde1 (ISR District Event #1, status Upcoming, qual record 0-0), 2026isde4 (ISR District Event #4, status Upcoming, qual record 0-0).
