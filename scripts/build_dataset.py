from __future__ import annotations

import csv
import json
import math
import shutil
import sqlite3
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


HOME = Path("/Users/brandongalang")
SOURCE_ROOT = HOME / "Library/Application Support/SlayTheSpire2/steam/76561197982029181"
WORKSPACE = HOME / "Documents/StS"
RAW_ROOT = WORKSPACE / "raw" / "steam_76561197982029181"
PROCESSED_DB = WORKSPACE / "processed" / "sts2.db"
EXPORTS_DIR = WORKSPACE / "exports"
MANIFEST_PATH = WORKSPACE / "raw" / "manifest.json"


@dataclass
class RunRow:
    run_id: str
    source_file: str
    start_time_unix: int | None
    start_time_iso: str | None
    build_id: str | None
    game_mode: str | None
    ascension: int | None
    win: int
    was_abandoned: int
    run_time_seconds: int | None
    seed: str | None
    schema_version: int | None
    killed_by_encounter: str | None
    killed_by_event: str | None
    primary_character: str | None
    player_count: int
    deck_size: int | None
    relic_count: int | None
    floor_count: int


def main() -> None:
    ensure_workspace()
    copied_files = copy_source_snapshot()
    build_database(copied_files)
    print(f"Built dataset at {PROCESSED_DB}")
    print(f"Exports written to {EXPORTS_DIR}")


def ensure_workspace() -> None:
    for path in (WORKSPACE, WORKSPACE / "raw", WORKSPACE / "processed", EXPORTS_DIR, WORKSPACE / "scripts", WORKSPACE / "notes"):
        path.mkdir(parents=True, exist_ok=True)


def copy_source_snapshot() -> list[Path]:
    if not SOURCE_ROOT.exists():
        raise FileNotFoundError(f"Source save folder not found: {SOURCE_ROOT}")

    copied: list[Path] = []
    manifest: list[dict[str, Any]] = []

    for source_path in sorted(SOURCE_ROOT.rglob("*")):
        if not source_path.is_file():
            continue
        relative_path = source_path.relative_to(SOURCE_ROOT)
        dest_path = RAW_ROOT / relative_path
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_path, dest_path)
        copied.append(dest_path)
        stat = dest_path.stat()
        manifest.append(
            {
                "relative_path": str(relative_path),
                "size_bytes": stat.st_size,
                "modified_time_iso": datetime.fromtimestamp(stat.st_mtime, tz=UTC).isoformat(),
            }
        )

    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return copied


def build_database(copied_files: list[Path]) -> None:
    if PROCESSED_DB.exists():
        PROCESSED_DB.unlink()

    conn = sqlite3.connect(PROCESSED_DB)
    conn.row_factory = sqlite3.Row
    try:
        create_schema(conn)
        run_rows = load_runs(conn)
        create_views(conn)
        export_tables(conn)
        write_build_metadata(conn, copied_files, run_rows)
        conn.commit()
    finally:
        conn.close()


def create_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        PRAGMA journal_mode = WAL;

        CREATE TABLE runs (
            run_id TEXT PRIMARY KEY,
            source_file TEXT NOT NULL,
            start_time_unix INTEGER,
            start_time_iso TEXT,
            build_id TEXT,
            game_mode TEXT,
            ascension INTEGER,
            win INTEGER NOT NULL,
            was_abandoned INTEGER NOT NULL,
            run_time_seconds INTEGER,
            seed TEXT,
            schema_version INTEGER,
            killed_by_encounter TEXT,
            killed_by_event TEXT,
            primary_character TEXT,
            player_count INTEGER NOT NULL,
            deck_size INTEGER,
            relic_count INTEGER,
            floor_count INTEGER NOT NULL
        );

        CREATE TABLE floors (
            run_id TEXT NOT NULL,
            floor_num INTEGER NOT NULL,
            act_num INTEGER NOT NULL,
            act_floor_num INTEGER NOT NULL,
            map_point_type TEXT,
            room_type TEXT,
            encounter_id TEXT,
            turns_taken INTEGER,
            current_gold INTEGER,
            current_hp INTEGER,
            max_hp INTEGER,
            damage_taken INTEGER,
            gold_gained INTEGER,
            gold_lost INTEGER,
            gold_spent INTEGER,
            gold_stolen INTEGER,
            hp_healed INTEGER,
            max_hp_gained INTEGER,
            max_hp_lost INTEGER,
            PRIMARY KEY (run_id, floor_num)
        );

        CREATE TABLE card_offers (
            run_id TEXT NOT NULL,
            floor_num INTEGER NOT NULL,
            act_num INTEGER NOT NULL,
            act_floor_num INTEGER NOT NULL,
            primary_character TEXT,
            ascension INTEGER,
            win INTEGER NOT NULL,
            room_type TEXT,
            map_point_type TEXT,
            encounter_id TEXT,
            offer_kind TEXT NOT NULL,
            offer_group TEXT NOT NULL,
            offered_index INTEGER NOT NULL,
            offered_card_id TEXT NOT NULL,
            was_picked INTEGER NOT NULL
        );

        CREATE TABLE card_gains (
            run_id TEXT NOT NULL,
            floor_num INTEGER NOT NULL,
            act_num INTEGER NOT NULL,
            act_floor_num INTEGER NOT NULL,
            room_type TEXT,
            map_point_type TEXT,
            encounter_id TEXT,
            card_id TEXT NOT NULL
        );

        CREATE TABLE card_removals (
            run_id TEXT NOT NULL,
            floor_num INTEGER NOT NULL,
            act_num INTEGER NOT NULL,
            act_floor_num INTEGER NOT NULL,
            room_type TEXT,
            map_point_type TEXT,
            encounter_id TEXT,
            card_id TEXT NOT NULL
        );

        CREATE TABLE card_upgrades (
            run_id TEXT NOT NULL,
            floor_num INTEGER NOT NULL,
            act_num INTEGER NOT NULL,
            act_floor_num INTEGER NOT NULL,
            room_type TEXT,
            map_point_type TEXT,
            encounter_id TEXT,
            card_id TEXT NOT NULL
        );

        CREATE TABLE card_transforms (
            run_id TEXT NOT NULL,
            floor_num INTEGER NOT NULL,
            act_num INTEGER NOT NULL,
            act_floor_num INTEGER NOT NULL,
            room_type TEXT,
            map_point_type TEXT,
            encounter_id TEXT,
            original_card_id TEXT,
            final_card_id TEXT
        );

        CREATE TABLE card_enchants (
            run_id TEXT NOT NULL,
            floor_num INTEGER NOT NULL,
            act_num INTEGER NOT NULL,
            act_floor_num INTEGER NOT NULL,
            room_type TEXT,
            map_point_type TEXT,
            encounter_id TEXT,
            card_id TEXT,
            enchantment_id TEXT,
            enchantment_amount INTEGER
        );

        CREATE TABLE relic_choices (
            run_id TEXT NOT NULL,
            floor_num INTEGER NOT NULL,
            act_num INTEGER NOT NULL,
            act_floor_num INTEGER NOT NULL,
            room_type TEXT,
            map_point_type TEXT,
            encounter_id TEXT,
            relic_id TEXT NOT NULL,
            was_picked INTEGER NOT NULL
        );

        CREATE TABLE potion_choices (
            run_id TEXT NOT NULL,
            floor_num INTEGER NOT NULL,
            act_num INTEGER NOT NULL,
            act_floor_num INTEGER NOT NULL,
            room_type TEXT,
            map_point_type TEXT,
            encounter_id TEXT,
            potion_id TEXT NOT NULL,
            was_picked INTEGER NOT NULL
        );

        CREATE TABLE event_choices (
            run_id TEXT NOT NULL,
            floor_num INTEGER NOT NULL,
            act_num INTEGER NOT NULL,
            act_floor_num INTEGER NOT NULL,
            room_type TEXT,
            map_point_type TEXT,
            encounter_id TEXT,
            choice_key TEXT NOT NULL
        );

        CREATE TABLE rest_choices (
            run_id TEXT NOT NULL,
            floor_num INTEGER NOT NULL,
            act_num INTEGER NOT NULL,
            act_floor_num INTEGER NOT NULL,
            room_type TEXT,
            map_point_type TEXT,
            encounter_id TEXT,
            rest_choice TEXT NOT NULL
        );

        CREATE TABLE final_deck_cards (
            run_id TEXT NOT NULL,
            player_id INTEGER NOT NULL,
            card_index INTEGER NOT NULL,
            card_id TEXT NOT NULL,
            floor_added_to_deck INTEGER,
            current_upgrade_level INTEGER,
            enchantment_id TEXT,
            enchantment_amount INTEGER
        );

        CREATE TABLE final_relics (
            run_id TEXT NOT NULL,
            player_id INTEGER NOT NULL,
            relic_index INTEGER NOT NULL,
            relic_id TEXT NOT NULL,
            floor_added_to_deck INTEGER
        );

        CREATE TABLE card_pair_results (
            run_id TEXT NOT NULL,
            floor_num INTEGER NOT NULL,
            act_num INTEGER NOT NULL,
            act_floor_num INTEGER NOT NULL,
            primary_character TEXT,
            ascension INTEGER,
            win INTEGER NOT NULL,
            encounter_id TEXT,
            picked_card_id TEXT NOT NULL,
            skipped_card_id TEXT NOT NULL
        );

        CREATE TABLE card_elo (
            card_id TEXT PRIMARY KEY,
            elo_rating REAL NOT NULL,
            pairwise_wins INTEGER NOT NULL,
            pairwise_losses INTEGER NOT NULL,
            appearances INTEGER NOT NULL
        );

        CREATE TABLE build_metadata (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );

        CREATE INDEX idx_runs_character ON runs(primary_character);
        CREATE INDEX idx_card_offers_card ON card_offers(offered_card_id);
        CREATE INDEX idx_card_offers_kind ON card_offers(offer_kind);
        CREATE INDEX idx_card_pair_results_card ON card_pair_results(picked_card_id, skipped_card_id);
        CREATE INDEX idx_card_gains_card ON card_gains(card_id);
        CREATE INDEX idx_final_deck_card ON final_deck_cards(card_id);
        """
    )


def load_runs(conn: sqlite3.Connection) -> list[RunRow]:
    run_rows: list[RunRow] = []
    history_dir = RAW_ROOT / "profile1" / "saves" / "history"

    for run_path in sorted(history_dir.glob("*.run")):
        run_id = run_path.stem
        payload = json.loads(run_path.read_text(encoding="utf-8"))
        players = payload.get("players", [])
        primary_player = players[0] if players else {}
        flat_floor_count = sum(len(act) for act in payload.get("map_point_history", []) if isinstance(act, list))

        run_row = RunRow(
            run_id=run_id,
            source_file=str(run_path.relative_to(WORKSPACE)),
            start_time_unix=payload.get("start_time"),
            start_time_iso=unix_to_iso(payload.get("start_time")),
            build_id=payload.get("build_id"),
            game_mode=payload.get("game_mode"),
            ascension=payload.get("ascension"),
            win=as_int(payload.get("win")),
            was_abandoned=as_int(payload.get("was_abandoned")),
            run_time_seconds=payload.get("run_time"),
            seed=payload.get("seed"),
            schema_version=payload.get("schema_version"),
            killed_by_encounter=payload.get("killed_by_encounter"),
            killed_by_event=payload.get("killed_by_event"),
            primary_character=clean_id(primary_player.get("character")),
            player_count=len(players),
            deck_size=len(primary_player.get("deck", [])) if players else None,
            relic_count=len(primary_player.get("relics", [])) if players else None,
            floor_count=flat_floor_count,
        )
        run_rows.append(run_row)

        conn.execute(
            """
            INSERT INTO runs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_row.run_id,
                run_row.source_file,
                run_row.start_time_unix,
                run_row.start_time_iso,
                run_row.build_id,
                run_row.game_mode,
                run_row.ascension,
                run_row.win,
                run_row.was_abandoned,
                run_row.run_time_seconds,
                run_row.seed,
                run_row.schema_version,
                run_row.killed_by_encounter,
                run_row.killed_by_event,
                run_row.primary_character,
                run_row.player_count,
                run_row.deck_size,
                run_row.relic_count,
                run_row.floor_count,
            ),
        )

        load_floor_history(conn, run_row, payload)
        load_final_state(conn, run_id, players)

    return run_rows


def load_floor_history(conn: sqlite3.Connection, run_row: RunRow, payload: dict[str, Any]) -> None:
    floor_num = 0

    for act_num, act in enumerate(payload.get("map_point_history", []), start=1):
        if not isinstance(act, list):
            continue
        for act_floor_num, point in enumerate(act, start=1):
            floor_num += 1
            room = first(point.get("rooms", [])) or {}
            stats = first(point.get("player_stats", [])) or {}
            encounter_id = room.get("model_id")

            conn.execute(
                """
                INSERT INTO floors VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_row.run_id,
                    floor_num,
                    act_num,
                    act_floor_num,
                    point.get("map_point_type"),
                    room.get("room_type"),
                    encounter_id,
                    room.get("turns_taken"),
                    stats.get("current_gold"),
                    stats.get("current_hp"),
                    stats.get("max_hp"),
                    stats.get("damage_taken"),
                    stats.get("gold_gained"),
                    stats.get("gold_lost"),
                    stats.get("gold_spent"),
                    stats.get("gold_stolen"),
                    stats.get("hp_healed"),
                    stats.get("max_hp_gained"),
                    stats.get("max_hp_lost"),
                ),
            )

            offer_kind = "shop_inventory" if room.get("room_type") == "shop" else "reward"
            offer_group = f"{run_row.run_id}:{floor_num}:card_choices"
            card_choices = stats.get("card_choices", [])
            picked_cards = [clean_id(entry.get("card", {}).get("id")) for entry in card_choices if entry.get("was_picked")]
            skipped_cards = [clean_id(entry.get("card", {}).get("id")) for entry in card_choices if not entry.get("was_picked")]

            for offered_index, entry in enumerate(card_choices, start=1):
                offered_card_id = clean_id(entry.get("card", {}).get("id"))
                if not offered_card_id:
                    continue
                conn.execute(
                    """
                    INSERT INTO card_offers VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run_row.run_id,
                        floor_num,
                        act_num,
                        act_floor_num,
                        run_row.primary_character,
                        run_row.ascension,
                        run_row.win,
                        room.get("room_type"),
                        point.get("map_point_type"),
                        encounter_id,
                        offer_kind,
                        offer_group,
                        offered_index,
                        offered_card_id,
                        as_int(entry.get("was_picked")),
                    ),
                )

            if offer_kind == "reward" and len(picked_cards) == 1 and skipped_cards:
                picked_card_id = picked_cards[0]
                for skipped_card_id in skipped_cards:
                    if not skipped_card_id:
                        continue
                    conn.execute(
                        """
                        INSERT INTO card_pair_results VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            run_row.run_id,
                            floor_num,
                            act_num,
                            act_floor_num,
                            run_row.primary_character,
                            run_row.ascension,
                            run_row.win,
                            encounter_id,
                            picked_card_id,
                            skipped_card_id,
                        ),
                    )

            for entry in stats.get("cards_gained", []):
                card_id = clean_id(entry.get("id"))
                if card_id:
                    conn.execute(
                        """
                        INSERT INTO card_gains VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            run_row.run_id,
                            floor_num,
                            act_num,
                            act_floor_num,
                            room.get("room_type"),
                            point.get("map_point_type"),
                            encounter_id,
                            card_id,
                        ),
                    )

            for entry in stats.get("cards_removed", []):
                card_id = clean_id(entry.get("id") if isinstance(entry, dict) else entry)
                if card_id:
                    conn.execute(
                        """
                        INSERT INTO card_removals VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            run_row.run_id,
                            floor_num,
                            act_num,
                            act_floor_num,
                            room.get("room_type"),
                            point.get("map_point_type"),
                            encounter_id,
                            card_id,
                        ),
                    )

            for entry in stats.get("upgraded_cards", []):
                card_id = clean_id(entry.get("id") if isinstance(entry, dict) else entry)
                if card_id:
                    conn.execute(
                        """
                        INSERT INTO card_upgrades VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            run_row.run_id,
                            floor_num,
                            act_num,
                            act_floor_num,
                            room.get("room_type"),
                            point.get("map_point_type"),
                            encounter_id,
                            card_id,
                        ),
                    )

            for entry in stats.get("cards_transformed", []):
                conn.execute(
                    """
                    INSERT INTO card_transforms VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run_row.run_id,
                        floor_num,
                        act_num,
                        act_floor_num,
                        room.get("room_type"),
                        point.get("map_point_type"),
                        encounter_id,
                        clean_id((entry.get("original_card") or {}).get("id")),
                        clean_id((entry.get("final_card") or {}).get("id")),
                    ),
                )

            for entry in stats.get("cards_enchanted", []):
                card = entry.get("card", {}) if isinstance(entry, dict) else {}
                enchantment = card.get("enchantment") or entry.get("enchantment") or {}
                conn.execute(
                    """
                    INSERT INTO card_enchants VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run_row.run_id,
                        floor_num,
                        act_num,
                        act_floor_num,
                        room.get("room_type"),
                        point.get("map_point_type"),
                        encounter_id,
                        clean_id(card.get("id")),
                        clean_id(enchantment.get("id")),
                        enchantment.get("amount"),
                    ),
                )

            for entry in stats.get("relic_choices", []):
                relic_id = clean_id(entry.get("choice"))
                if relic_id:
                    conn.execute(
                        """
                        INSERT INTO relic_choices VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            run_row.run_id,
                            floor_num,
                            act_num,
                            act_floor_num,
                            room.get("room_type"),
                            point.get("map_point_type"),
                            encounter_id,
                            relic_id,
                            as_int(entry.get("was_picked")),
                        ),
                    )

            for entry in stats.get("potion_choices", []):
                potion_id = clean_id(entry.get("choice"))
                if potion_id:
                    conn.execute(
                        """
                        INSERT INTO potion_choices VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            run_row.run_id,
                            floor_num,
                            act_num,
                            act_floor_num,
                            room.get("room_type"),
                            point.get("map_point_type"),
                            encounter_id,
                            potion_id,
                            as_int(entry.get("was_picked")),
                        ),
                    )

            for entry in stats.get("event_choices", []):
                choice_key = extract_choice_key(entry)
                if choice_key:
                    conn.execute(
                        """
                        INSERT INTO event_choices VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            run_row.run_id,
                            floor_num,
                            act_num,
                            act_floor_num,
                            room.get("room_type"),
                            point.get("map_point_type"),
                            encounter_id,
                            choice_key,
                        ),
                    )

            for rest_choice in stats.get("rest_site_choices", []):
                if rest_choice:
                    conn.execute(
                        """
                        INSERT INTO rest_choices VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            run_row.run_id,
                            floor_num,
                            act_num,
                            act_floor_num,
                            room.get("room_type"),
                            point.get("map_point_type"),
                            encounter_id,
                            str(rest_choice),
                        ),
                    )


def load_final_state(conn: sqlite3.Connection, run_id: str, players: list[dict[str, Any]]) -> None:
    for player in players:
        player_id = player.get("id")
        for card_index, card in enumerate(player.get("deck", []), start=1):
            enchantment = card.get("enchantment") or {}
            conn.execute(
                """
                INSERT INTO final_deck_cards VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    player_id,
                    card_index,
                    clean_id(card.get("id")),
                    card.get("floor_added_to_deck"),
                    card.get("current_upgrade_level"),
                    clean_id(enchantment.get("id")),
                    enchantment.get("amount"),
                ),
            )

        for relic_index, relic in enumerate(player.get("relics", []), start=1):
            conn.execute(
                """
                INSERT INTO final_relics VALUES (?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    player_id,
                    relic_index,
                    clean_id(relic.get("id")),
                    relic.get("floor_added_to_deck"),
                ),
            )


def create_views(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE VIEW character_summary AS
        SELECT
            primary_character AS character,
            COUNT(*) AS runs,
            SUM(win) AS wins,
            COUNT(*) - SUM(win) AS losses,
            ROUND(100.0 * SUM(win) / COUNT(*), 2) AS win_rate_pct,
            ROUND(AVG(ascension), 2) AS avg_ascension,
            ROUND(AVG(floor_count), 2) AS avg_floors
        FROM runs
        WHERE primary_character IS NOT NULL
        GROUP BY primary_character
        ORDER BY win_rate_pct DESC, runs DESC, character ASC;

        CREATE VIEW card_pick_stats AS
        SELECT
            offered_card_id AS card_id,
            COUNT(*) FILTER (WHERE offer_kind = 'reward') AS reward_times_offered,
            SUM(was_picked) FILTER (WHERE offer_kind = 'reward') AS reward_times_picked,
            ROUND(
                100.0 * SUM(was_picked) FILTER (WHERE offer_kind = 'reward')
                / NULLIF(COUNT(*) FILTER (WHERE offer_kind = 'reward'), 0),
                2
            ) AS reward_pick_rate_pct,
            SUM(CASE WHEN offer_kind = 'reward' AND was_picked = 1 AND win = 1 THEN 1 ELSE 0 END) AS reward_wins_when_picked,
            SUM(CASE WHEN offer_kind = 'reward' AND was_picked = 1 AND win = 0 THEN 1 ELSE 0 END) AS reward_losses_when_picked,
            ROUND(
                100.0 * SUM(CASE WHEN offer_kind = 'reward' AND was_picked = 1 AND win = 1 THEN 1 ELSE 0 END)
                / NULLIF(SUM(CASE WHEN offer_kind = 'reward' AND was_picked = 1 THEN 1 ELSE 0 END), 0),
                2
            ) AS reward_win_rate_when_picked_pct,
            SUM(CASE WHEN offer_kind = 'reward' AND win = 1 THEN 1 ELSE 0 END) AS reward_winning_runs_when_offered,
            ROUND(
                100.0 * SUM(CASE WHEN offer_kind = 'reward' AND win = 1 THEN 1 ELSE 0 END)
                / NULLIF(COUNT(*) FILTER (WHERE offer_kind = 'reward'), 0),
                2
            ) AS reward_win_rate_when_offered_pct
        FROM card_offers
        GROUP BY offered_card_id
        ORDER BY reward_times_offered DESC, card_id ASC;

        CREATE VIEW character_card_pick_stats AS
        SELECT
            primary_character AS character,
            offered_card_id AS card_id,
            COUNT(*) FILTER (WHERE offer_kind = 'reward') AS reward_times_offered,
            SUM(was_picked) FILTER (WHERE offer_kind = 'reward') AS reward_times_picked,
            ROUND(
                100.0 * SUM(was_picked) FILTER (WHERE offer_kind = 'reward')
                / NULLIF(COUNT(*) FILTER (WHERE offer_kind = 'reward'), 0),
                2
            ) AS reward_pick_rate_pct,
            SUM(CASE WHEN offer_kind = 'reward' AND was_picked = 1 AND win = 1 THEN 1 ELSE 0 END) AS reward_wins_when_picked,
            SUM(CASE WHEN offer_kind = 'reward' AND was_picked = 1 AND win = 0 THEN 1 ELSE 0 END) AS reward_losses_when_picked,
            ROUND(
                100.0 * SUM(CASE WHEN offer_kind = 'reward' AND was_picked = 1 AND win = 1 THEN 1 ELSE 0 END)
                / NULLIF(SUM(CASE WHEN offer_kind = 'reward' AND was_picked = 1 THEN 1 ELSE 0 END), 0),
                2
            ) AS reward_win_rate_when_picked_pct,
            SUM(CASE WHEN offer_kind = 'reward' AND win = 1 THEN 1 ELSE 0 END) AS reward_winning_runs_when_offered,
            ROUND(
                100.0 * SUM(CASE WHEN offer_kind = 'reward' AND win = 1 THEN 1 ELSE 0 END)
                / NULLIF(COUNT(*) FILTER (WHERE offer_kind = 'reward'), 0),
                2
            ) AS reward_win_rate_when_offered_pct
        FROM card_offers
        GROUP BY primary_character, offered_card_id
        ORDER BY character ASC, reward_times_offered DESC, card_id ASC;
        """
    )


def export_tables(conn: sqlite3.Connection) -> None:
    export_query_to_csv(conn, "SELECT * FROM runs ORDER BY start_time_unix", EXPORTS_DIR / "runs.csv")
    export_query_to_csv(conn, "SELECT * FROM floors ORDER BY run_id, floor_num", EXPORTS_DIR / "floors.csv")
    export_query_to_csv(conn, "SELECT * FROM card_offers ORDER BY run_id, floor_num, offered_index", EXPORTS_DIR / "card_offers.csv")
    export_query_to_csv(conn, "SELECT * FROM card_pair_results ORDER BY run_id, floor_num, picked_card_id, skipped_card_id", EXPORTS_DIR / "card_pair_results.csv")
    export_query_to_csv(conn, "SELECT * FROM character_summary", EXPORTS_DIR / "character_summary.csv")
    export_query_to_csv(conn, "SELECT * FROM card_pick_stats", EXPORTS_DIR / "card_pick_stats.csv")
    export_query_to_csv(conn, "SELECT * FROM character_card_pick_stats", EXPORTS_DIR / "character_card_pick_stats.csv")
    export_card_elo(conn, EXPORTS_DIR / "card_elo.csv")


def export_query_to_csv(conn: sqlite3.Connection, query: str, dest_path: Path) -> None:
    rows = conn.execute(query).fetchall()
    fieldnames = [column[0] for column in conn.execute(query).description]
    with dest_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(fieldnames)
        for row in rows:
            writer.writerow([row[field] for field in fieldnames])


def export_card_elo(conn: sqlite3.Connection, dest_path: Path) -> None:
    pair_rows = conn.execute(
        """
        SELECT
            r.start_time_unix,
            cpr.run_id,
            cpr.floor_num,
            cpr.picked_card_id,
            cpr.skipped_card_id
        FROM card_pair_results cpr
        JOIN runs r USING (run_id)
        ORDER BY r.start_time_unix, cpr.run_id, cpr.floor_num, cpr.picked_card_id, cpr.skipped_card_id
        """
    ).fetchall()

    ratings: dict[str, float] = defaultdict(lambda: 1500.0)
    appearances: dict[str, int] = defaultdict(int)
    wins: dict[str, int] = defaultdict(int)
    losses: dict[str, int] = defaultdict(int)
    k_factor = 20.0

    for row in pair_rows:
        winner = row["picked_card_id"]
        loser = row["skipped_card_id"]
        appearances[winner] += 1
        appearances[loser] += 1
        wins[winner] += 1
        losses[loser] += 1

        winner_rating = ratings[winner]
        loser_rating = ratings[loser]
        expected_winner = 1.0 / (1.0 + 10 ** ((loser_rating - winner_rating) / 400.0))
        expected_loser = 1.0 - expected_winner

        ratings[winner] = winner_rating + k_factor * (1.0 - expected_winner)
        ratings[loser] = loser_rating + k_factor * (0.0 - expected_loser)

    rows = sorted(
        (
            {
                "card_id": card_id,
                "elo_rating": round(rating, 2),
                "pairwise_wins": wins[card_id],
                "pairwise_losses": losses[card_id],
                "appearances": appearances[card_id],
            }
            for card_id, rating in ratings.items()
        ),
        key=lambda row: (-row["elo_rating"], -row["appearances"], row["card_id"]),
    )

    conn.executemany(
        """
        INSERT INTO card_elo(card_id, elo_rating, pairwise_wins, pairwise_losses, appearances)
        VALUES (:card_id, :elo_rating, :pairwise_wins, :pairwise_losses, :appearances)
        """,
        rows,
    )

    with dest_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["card_id", "elo_rating", "pairwise_wins", "pairwise_losses", "appearances"])
        writer.writeheader()
        writer.writerows(rows)


def write_build_metadata(conn: sqlite3.Connection, copied_files: list[Path], run_rows: list[RunRow]) -> None:
    values = {
        "source_root": str(SOURCE_ROOT),
        "raw_snapshot_root": str(RAW_ROOT),
        "copied_file_count": str(len(copied_files)),
        "run_count": str(len(run_rows)),
        "built_at_utc": datetime.now(tz=UTC).isoformat(),
    }
    conn.executemany(
        "INSERT INTO build_metadata(key, value) VALUES (?, ?)",
        values.items(),
    )


def extract_choice_key(entry: dict[str, Any]) -> str | None:
    title = entry.get("title")
    if isinstance(title, dict):
        return title.get("key") or title.get("table")
    return None


def first(items: list[Any]) -> Any | None:
    return items[0] if items else None


def clean_id(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return value.get("id")
    return str(value)


def as_int(value: Any) -> int:
    return 1 if bool(value) else 0


def unix_to_iso(value: Any) -> str | None:
    if value in (None, ""):
        return None
    try:
        return datetime.fromtimestamp(int(value), tz=UTC).isoformat()
    except (TypeError, ValueError, OSError):
        return None


if __name__ == "__main__":
    main()
