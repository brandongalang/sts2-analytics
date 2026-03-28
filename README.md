# StS2 Analytics — Game Data Pipeline

A Python data pipeline that transforms Slay the Spire 2 save files into a normalized SQLite database, CSV exports, and an interactive Streamlit dashboard.

## What It Does

- Copies raw JSON save files from Steam's local save directory
- Normalizes nested game data into relational tables (runs, floors, card offers, deck snapshots, relics, events)
- Computes card ELO ratings, pick rates, and win-rate-when-picked statistics
- Generates CSV exports for use in spreadsheets, DuckDB, or Python notebooks
- Serves an interactive Streamlit dashboard for visual exploration

## Pipeline Architecture

```
Steam saves (JSON) → build_dataset.py → SQLite (sts2.db) + CSVs
Community card repo → build_card_catalog.py → card_catalog.sqlite
Both DBs → Streamlit dashboard
```

## Key Tables

| Table | Description |
|-------|-------------|
| `runs` | One row per run with character, outcome, score, seed |
| `floors` | Per-floor history (map choices, combats, events) |
| `card_offers` | Every card offered, picked or skipped |
| `card_pair_results` | Pairwise "picked beat skipped" for ELO ratings |
| `card_catalog` | Full card database with costs, types, text, upgrades |

## Tech Stack

Python · SQLite · Streamlit · DuckDB-compatible CSV exports

## Getting Started

```bash
python3 scripts/build_dataset.py          # build run history
python3 scripts/build_card_catalog.py     # build card database
cd dashboard && source .venv/bin/activate && streamlit run app.py
```

> **Note:** Requires Slay the Spire 2 save files in the Steam save directory. The `raw/`, `processed/`, and `exports/` directories are gitignored since they contain personal game data.
