# Playstyle analysis — Slay the Spire 2 (local run history)

This note turns your saved run history in `processed/sts2.db` into a readable story. **It is descriptive, not proof of optimal play:** win-rate differences mix skill, variance, patch balance, and deck context.

**Grounding:** 70 runs ingested from your Steam snapshot (see `scripts/build_dataset.py`). Figures below were recomputed from that database unless noted.

**Card wording:** See [`notes/card_reference_sts2.md`](notes/card_reference_sts2.md) for costs, effects, and upgrades (sourced from community card DBs + EA disclaimers).

---

## Snapshot stats

| Metric | Value |
|--------|------:|
| Runs | 70 |
| Wins | 22 |
| Overall win rate | **31.4%** |

### Win rate by character

| Character | Win % | Runs |
|-----------|------:|-----:|
| Ironclad | 38.5% | 13 |
| Silent | 35.7% | 14 |
| Defect | 33.3% | 12 |
| Necrobinder | 33.3% | 12 |
| Regent | 21.1% | 19 |

### Build version (game client) in this sample

| Build | Runs | Wins | Win % |
|-------|-----:|-----:|------:|
| v0.98.1 | 7 | 1 | 14.3% |
| v0.98.2 | 8 | 4 | 50.0% |
| v0.98.3 | 45 | 11 | 24.4% |
| **v0.99.1** | **10** | **6** | **60.0%** |

Recent builds, especially **v0.99.1**, look much stronger in this slice—small **n**, but consistent with “systems clicking” as you acclimate to EA iterations.

### Deck hygiene: wins vs losses

Aggregated from `card_upgrades` / `card_removals`:

| Outcome | Avg upgrades / run | Avg removals / run |
|---------|-------------------:|--------------------:|
| Loss | 3.28 | 2.65 |
| **Win** | **7.82** | **4.59** |

**Rest sites** (`rest_choices` with `SMITH` / `HEAL`):

| Outcome | SMITH | HEAL |
|---------|------:|-----:|
| Loss | 83 | 69 |
| Win | 115 | 60 |

You **smith more than you heal overall**, and winning runs skew even more toward **SMITH** (and carry more upgrades/removals in total). That matches a story of **pruning and improving** the deck rather than only padding it.

### Reward screens (coarse)

Among `offer_kind = 'reward'` rows, share of offers **not** picked (includes the two unpicked cards on each screen):

| Outcome | % of reward-offer rows unpicked |
|---------|--------------------------------:|
| Loss | 73.5% |
| Win | 77.4% |

Wins show a **slightly** higher skip share—enough to support “taking fewer filler rewards,” but the signal is soft because each screen creates multiple unpicked rows.

---

## Playstyle read

**Exploration first, optimization second.**  
You spread reps across **all five** characters instead of one-tricking. That usually **depresses short-term win rate** while you learn packages—but it builds a wider mental map of the EA card pool.

**When a line feels real, you commit.**  
Silent is the clearest example in this sample: shiv volume, dexterity scaling, and defensive control tools show up as a coherent shell (see cards below).

**Deck quality over raw accumulation.**  
Winners in your data **upgrade and remove** far more than losers, and they rest **smith-heavy**. That is classic “make fewer cards matter more,” especially important while the game and balance are still moving.

**Greed when the run is working.**  
Higher smith count, more upgrades, and stronger late-build results on **v0.99.1** fit a pattern: once the deck has direction, you invest harder instead of hoarding gold or taking marginal rewards.

---

## Character notes (with card text summaries)

Full mechanical text: [`notes/card_reference_sts2.md`](notes/card_reference_sts2.md).

### Silent — comfort / solved shell

**What the data suggests:** Highest cohesion in your history—shiv engines, dexterity, and efficient mitigation.

**Backbone cards (from your earlier run reads + typical Silent control):**

- **Blade Dance** — 1-cost, adds 3→4 Shivs, **Exhaust** (burst attacks, relic triggers, finite uses per combat).
- **Footwork** — 1-cost Power: **+2 → +3 Dexterity** (scales all block).
- **Blur** — 1-cost: **5→8 Block** that **carries** to the next turn (smooths enemy tempo).
- **Piercing Wail** — 1-cost: enemies lose **6→8 Strength** this turn, **Exhaust** (spikes effective block vs multi-hit / groups).

Together: **damage density** (Shivs), **block scaling** (Dex), **tempo fixing** (Blur), **emergency mitigation** (Piercing Wail).

### Ironclad — draw and scaling

**Pattern:** Strong when you **compress turns** and **see more of the deck**.

- **Battle Trance** — **0-cost**: draw **3→4**, then **no further draws** this turn (play it last among draws).
- **Demon Form** — **3-cost** Power: **+2→+3 Strength** each turn start (slow engine; pairs with any consistent damage outlet).

### Defect — clean energy / control

**Pattern:** Better when the deck has a **clear plan** (focus/frost/energy spikes) than when it is a pile of half-synergies.

- **Double Energy** — **1→0 cost**: **double current Energy**, **Exhaust** (explosive setup turns).
- **Glacier** — **2-cost**: **6→9 Block** + **Channel 2 Frost** (defense + orb setup).
- **Hologram** — **1-cost**: small block + **retrieve** from discard; base **Exhaust**, upgrade removes Exhaust (recursion / second chances).

### Necrobinder — promising but less settled

You have strong individual tools, but fewer “always this lane” signals than Silent/Ironclad in this sample.

- **Friendship** — trade **Strength** for **+1 Necrobinder Energy** every turn start (great when you do not rely on Strength scaling).
- **Debilitate** — cheap attack that makes **Weak/Vulnerable count double** for several turns (setup for burst windows).

### Regent — experimentation sink

**Most runs, lowest win rate** here likely mixes **learning cost** with **trying many packages** (stars, forge, defense-to-damage, etc.) instead of forcing one proven lane every time.

- **Reflect** — large **Block** turn with **reflect** of blocked damage; **Star** cost on top of energy (see reference for inferred cost).
- **Void Form** — **3-cost** rare: **end turn now**, then **2→3 free** cards per future turn (setup / burst sequencing).
- **Particle Wall** — cheap **loopable Block** that returns to hand (star-fueled engines).
- **Knockout Blow** — heavy **single-target** damage; **Stars on kill** (exact gain not captured on scraped pages).

---

## “State of the game” — two different things

### 1) State *in your sample*

- Win rate **climbs sharply** on **v0.99.1** (small n).
- Wins correlate with **more upgrades, more removals, more smiths**.

### 2) State *officially* (outside your saves)

Slay the Spire 2 shipped in **Steam Early Access** (launch communicated March 2026 on [Steam news for the title](https://store.steampowered.com/news/app/2868840)). Expect **ongoing balance**, new content, and UI/VFX passes for a long EA window. Third-party patch summaries (e.g. gaming press) describe large post-launch tuning—treat any single article as **time-stamped**, and prefer **Steam patch notes** for what changed on *your* build id.

**Takeaway:** stats tied to `build_id` in `runs.csv` are always “for that patch,” not eternal truths.

---

## Reproducibility

```bash
python3 scripts/build_dataset.py
```

Optional local dashboard: `dashboard/` + `streamlit run app.py` (see `README.md`).

---

## Next enrichments (optional)

- Join **final deck** tables for “winning deck staples” per character.
- Add **ascension** filters (your pipeline already stores `ascension` on runs).
- Replace wiki text with **in-game strings** exported from data files if you want zero third-party drift.
