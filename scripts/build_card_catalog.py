#!/usr/bin/env python3
"""
Build processed/card_catalog.sqlite from community STS2 card JSON (vitechliu/sts2_database).

- Clones https://github.com/vitechliu/sts2_database into vendor/sts2_database on first run.
- Produces a queryable SQLite catalog aligned with save-file ids (CARD.BLADE_DANCE, etc.).
- Adds `card_cost_model`: normalized energy vs star *play* cost hints for Regent (star play
  costs are often missing from the community JSON; see `cost_model` / `cost_notes`).

The upstream data is unofficial and may lag your installed game version; re-run after
`git -C vendor/sts2_database pull` to refresh.
"""

from __future__ import annotations

import json
import re
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VENDOR = ROOT / "vendor" / "sts2_database"
CARDS_DIR = VENDOR / "cards"
OUT_DB = ROOT / "processed" / "card_catalog.sqlite"
REPO_URL = "https://github.com/vitechliu/sts2_database.git"
COST_SOURCE = "community_json+vitechliu/sts2_database+regent_star_heuristic_v1"

# If English template matches these, a `Stars` entry in variables is treated as an effect
# magnitude (gain, delayed gain, scaling), not a star *play* cost (which the JSON omits).
_STARS_EFFECT_ENG: list[re.Pattern[str]] = [
    re.compile(r"Gain \{Stars:starIcons\(\)\}", re.IGNORECASE),
    re.compile(r"Gain \{Stars:diff\(\)\}", re.IGNORECASE),
    re.compile(r"Gain \{Energy:energyIcons\(\)\} and \{Stars:starIcons\(\)\}", re.IGNORECASE),
    re.compile(r"If this kills an enemy, gain \{Stars", re.IGNORECASE),
    re.compile(r"for each \{Stars:starIcons\(\)\} gained", re.IGNORECASE),
    re.compile(r"gain \{StarsPerTurn:starIcons\(\)\}", re.IGNORECASE),
    re.compile(r"gain \{StarNextTurnPower:starIcons\(\)\}", re.IGNORECASE),
]

# Text references other cards that have a star component to their cost (not this card's cost).
_STAR_COST_REFERENCE_ENG = re.compile(
    r"have a \{singleStarIcon\} cost|singleStarIcon\} cost",
    re.IGNORECASE,
)

# Spending stars as part of triggers (not necessarily this card's play cost).
_STAR_SPEND_TRIGGER_ENG = re.compile(
    r"spend \{singleStarIcon\}|spend or gain \{singleStarIcon\}",
    re.IGNORECASE,
)


def camel_to_card_id(key: str) -> str:
    spaced = re.sub(r"(?!^)(?=[A-Z])", "_", key)
    return f"CARD.{spaced.upper()}"


def ensure_repo() -> None:
    if CARDS_DIR.is_dir() and any(CARDS_DIR.glob("*.json")):
        return
    VENDOR.parent.mkdir(parents=True, exist_ok=True)
    if VENDOR.is_dir() and not any(CARDS_DIR.glob("*.json")):
        subprocess.run(["rm", "-rf", str(VENDOR)], check=False)
    print(f"Cloning card database into {VENDOR} …")
    subprocess.run(
        ["git", "clone", "--depth", "1", REPO_URL, str(VENDOR)],
        check=True,
    )


def load_card(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def extract_keywords(variables: object) -> list[str]:
    if not isinstance(variables, dict):
        return []
    kw = variables.get("keywords")
    if isinstance(kw, list):
        return [str(x) for x in kw]
    return []


def upgraded_cost(cost: int, upgrades: object) -> int | None:
    if not isinstance(upgrades, dict):
        return None
    delta = upgrades.get("costChange")
    if delta is None:
        return cost
    try:
        return int(cost) + int(delta)
    except (TypeError, ValueError):
        return None


def _variable_energy_cost_marker(cost: object) -> bool:
    try:
        return int(cost) < 0  # exporter uses -1 / -2 style for X-like costs
    except (TypeError, ValueError):
        return True


def _regent_star_text_tokens(text_eng: str) -> bool:
    if not text_eng:
        return False
    return "starIcons" in text_eng or "singleStarIcon" in text_eng


def _stars_variable_is_effect_only(text_eng: str) -> bool:
    if not text_eng:
        return False
    return any(p.search(text_eng) for p in _STARS_EFFECT_ENG)


def compute_cost_model_row(
    c: dict,
    card_key: str,
    card_id: str,
    energy_cost: int | None,
    energy_cost_upgraded: int | None,
) -> tuple:
    category = c.get("category") or ""
    text_eng = c.get("text_raw_eng")
    text_eng = text_eng if isinstance(text_eng, str) else ""
    variables = c.get("variables") if isinstance(c.get("variables"), dict) else {}

    is_variable_cost = 1 if _variable_energy_cost_marker(c.get("cost")) else 0
    uses_energy = 1 if energy_cost is not None else 0

    if category != "Regent":
        return (
            card_id,
            card_key,
            category,
            energy_cost,
            energy_cost_upgraded,
            None,
            None,
            "energy_only",
            None,
            COST_SOURCE,
            uses_energy,
            0,
            is_variable_cost,
        )

    has_stars_key = "Stars" in variables
    star_ref = bool(_STAR_COST_REFERENCE_ENG.search(text_eng))
    spend_trig = bool(_STAR_SPEND_TRIGGER_ENG.search(text_eng))

    if has_stars_key:
        if _stars_variable_is_effect_only(text_eng):
            return (
                card_id,
                card_key,
                category,
                energy_cost,
                energy_cost_upgraded,
                None,
                None,
                "regent_star_effect",
                "Stars in JSON variables aligns with gain/effect wording in text_raw_eng; "
                "not treated as star play cost (not separately exported).",
                COST_SOURCE,
                uses_energy,
                1,
                is_variable_cost,
            )
        return (
            card_id,
            card_key,
            category,
            energy_cost,
            energy_cost_upgraded,
            None,
            None,
            "regent_ambiguous",
            "Stars in variables but text did not match known safe effect templates; "
            "star play cost left NULL.",
            COST_SOURCE,
            uses_energy,
            1,
            is_variable_cost,
        )

    uses_stars = 1 if (_regent_star_text_tokens(text_eng) or star_ref or spend_trig) else 0
    cost_model = "regent_json_energy"
    notes: str | None = None
    if star_ref:
        cost_model = "regent_star_cost_reference"
        notes = (
            "Effect references cards that have a star cost; does not assert this card's own "
            "star play cost (omitted from JSON)."
        )
    elif spend_trig:
        notes = (
            "Effect references spending stars; star play cost for this card is not in JSON "
            "(Regent UI may add star costs)."
        )

    return (
        card_id,
        card_key,
        category,
        energy_cost,
        energy_cost_upgraded,
        None,
        None,
        cost_model,
        notes,
        COST_SOURCE,
        uses_energy,
        uses_stars,
        is_variable_cost,
    )


def create_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        PRAGMA journal_mode = WAL;

        CREATE TABLE catalog_meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );

        CREATE TABLE cards (
            card_key TEXT PRIMARY KEY,
            card_id TEXT NOT NULL UNIQUE,
            name_eng TEXT,
            name_chs TEXT,
            category TEXT,
            rarity TEXT,
            card_type TEXT,
            target_type TEXT,
            cost INTEGER,
            cost_upgraded INTEGER,
            game_version TEXT,
            database_version INTEGER,
            text_raw_eng TEXT,
            text_raw_chs TEXT,
            text_default_chs TEXT,
            text_upgraded_chs TEXT,
            keywords_json TEXT NOT NULL,
            variables_json TEXT NOT NULL,
            upgrades_json TEXT NOT NULL
        );

        CREATE INDEX idx_cards_category ON cards(category);
        CREATE INDEX idx_cards_card_type ON cards(card_type);
        CREATE INDEX idx_cards_rarity ON cards(rarity);
        CREATE INDEX idx_cards_name_eng ON cards(name_eng);

        CREATE TABLE card_cost_model (
            card_id TEXT PRIMARY KEY,
            card_key TEXT NOT NULL,
            category TEXT,
            energy_cost INTEGER,
            energy_cost_upgraded INTEGER,
            star_cost INTEGER,
            star_cost_upgraded INTEGER,
            cost_model TEXT NOT NULL,
            cost_notes TEXT,
            cost_source TEXT NOT NULL,
            uses_energy INTEGER,
            uses_stars INTEGER,
            is_variable_cost INTEGER NOT NULL DEFAULT 0
        );

        CREATE INDEX idx_cost_model_category ON card_cost_model(category);
        CREATE INDEX idx_cost_model_model ON card_cost_model(cost_model);

        CREATE VIEW cards_normalized AS
        SELECT
            c.*,
            m.energy_cost AS modeled_energy_cost,
            m.energy_cost_upgraded AS modeled_energy_cost_upgraded,
            m.star_cost,
            m.star_cost_upgraded,
            m.cost_model,
            m.cost_notes AS cost_model_notes,
            m.cost_source AS cost_model_source,
            m.uses_energy AS model_uses_energy,
            m.uses_stars AS model_uses_stars,
            m.is_variable_cost AS model_is_variable_cost
        FROM cards c
        LEFT JOIN card_cost_model m USING (card_id);
        """
    )


def main() -> int:
    ensure_repo()
    json_paths = sorted(CARDS_DIR.glob("*.json"))
    if not json_paths:
        print(f"No JSON files under {CARDS_DIR}", file=sys.stderr)
        return 1

    OUT_DB.parent.mkdir(parents=True, exist_ok=True)
    if OUT_DB.exists():
        OUT_DB.unlink()

    conn = sqlite3.connect(OUT_DB)
    try:
        create_schema(conn)
        rows: list[tuple] = []
        cost_rows: list[tuple] = []
        versions: set[str] = set()

        for path in json_paths:
            try:
                blob = load_card(path)
            except (json.JSONDecodeError, OSError) as exc:
                print(f"Skip {path.name}: {exc}", file=sys.stderr)
                continue
            c = blob.get("card")
            if not isinstance(c, dict):
                continue
            key = c.get("key")
            if not key:
                continue
            card_id = camel_to_card_id(str(key))
            variables = c.get("variables") if isinstance(c.get("variables"), dict) else {}
            upgrades = c.get("upgrades") if isinstance(c.get("upgrades"), dict) else {}
            kw = extract_keywords(variables)
            cost = c.get("cost")
            try:
                cost_i = int(cost) if cost is not None else None
            except (TypeError, ValueError):
                cost_i = None
            cost_u = upgraded_cost(cost_i if cost_i is not None else 0, upgrades)
            if cost_i is None:
                cost_u = None

            gv = blob.get("game_version")
            if isinstance(gv, str):
                versions.add(gv)
            dv = blob.get("database_version")
            try:
                dv_i = int(dv) if dv is not None else None
            except (TypeError, ValueError):
                dv_i = None

            rows.append(
                (
                    str(key),
                    card_id,
                    c.get("name_eng"),
                    c.get("name_chs"),
                    c.get("category"),
                    c.get("rarity"),
                    c.get("type"),
                    c.get("targetType"),
                    cost_i,
                    cost_u,
                    gv if isinstance(gv, str) else None,
                    dv_i,
                    c.get("text_raw_eng"),
                    c.get("text_raw_chs"),
                    c.get("text_default_chs"),
                    c.get("text_upgraded_chs"),
                    json.dumps(kw, ensure_ascii=False),
                    json.dumps(variables, ensure_ascii=False),
                    json.dumps(upgrades, ensure_ascii=False),
                )
            )
            cost_rows.append(compute_cost_model_row(c, str(key), card_id, cost_i, cost_u))

        conn.executemany(
            """
            INSERT INTO cards (
                card_key, card_id, name_eng, name_chs, category, rarity, card_type,
                target_type, cost, cost_upgraded, game_version, database_version,
                text_raw_eng, text_raw_chs, text_default_chs, text_upgraded_chs,
                keywords_json, variables_json, upgrades_json
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            rows,
        )

        conn.executemany(
            """
            INSERT INTO card_cost_model (
                card_id, card_key, category, energy_cost, energy_cost_upgraded,
                star_cost, star_cost_upgraded, cost_model, cost_notes, cost_source,
                uses_energy, uses_stars, is_variable_cost
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            cost_rows,
        )

        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        meta = [
            ("source_repo", REPO_URL),
            ("import_time_utc", now),
            ("json_file_count", str(len(rows))),
            ("game_versions_seen", ",".join(sorted(versions))),
            ("cost_model_heuristic", "regent_star_heuristic_v1"),
        ]
        conn.executemany(
            "INSERT INTO catalog_meta(key, value) VALUES (?, ?)",
            meta,
        )
        conn.commit()
    finally:
        conn.close()

    print(f"Wrote {len(rows)} cards (+ {len(cost_rows)} cost-model rows) to {OUT_DB}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
