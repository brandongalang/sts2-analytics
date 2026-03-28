from __future__ import annotations

import argparse
import json
import sqlite3
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any


HOME = Path("/Users/brandongalang")
WORKSPACE = HOME / "Documents/StS"
PROCESSED_DB = WORKSPACE / "processed" / "sts2.db"
RAW_HISTORY_DIR = WORKSPACE / "raw" / "steam_76561197982029181" / "profile1" / "saves" / "history"
TIMELINE_ROOT = WORKSPACE / "processed" / "pick_trajectory"


# Minimal core starters. Extra pre-floor-1 cards are inferred per run from
# surviving floor-1 cards and any later reconciliation misses.
STARTER_DECK_CORE: dict[str, Counter[str]] = {
    "CHARACTER.IRONCLAD": Counter(
        {
            "CARD.STRIKE_IRONCLAD": 5,
            "CARD.DEFEND_IRONCLAD": 4,
            "CARD.BASH": 1,
        }
    ),
    "CHARACTER.SILENT": Counter(
        {
            "CARD.STRIKE_SILENT": 3,
            "CARD.DEFEND_SILENT": 4,
            "CARD.NEUTRALIZE": 1,
            "CARD.SURVIVOR": 1,
        }
    ),
    "CHARACTER.DEFECT": Counter(
        {
            "CARD.STRIKE_DEFECT": 3,
            "CARD.DEFEND_DEFECT": 4,
            "CARD.DUALCAST": 1,
            "CARD.ZAP": 1,
        }
    ),
    "CHARACTER.NECROBINDER": Counter(
        {
            "CARD.STRIKE_NECROBINDER": 3,
            "CARD.DEFEND_NECROBINDER": 3,
            "CARD.BODYGUARD": 1,
            "CARD.UNLEASH": 1,
        }
    ),
    "CHARACTER.REGENT": Counter(
        {
            "CARD.STRIKE_REGENT": 4,
            "CARD.DEFEND_REGENT": 4,
            "CARD.FALLING_STAR": 1,
            "CARD.VENERATE": 1,
        }
    ),
}


TAG_RULES: dict[str, dict[str, set[str]]] = {
    "CHARACTER.IRONCLAD": {
        "strength scaling": {"CARD.DEMON_FORM", "CARD.INFLAME", "CARD.OFFERING", "CARD.HEADBUTT"},
        "exhaust shell": {"CARD.FEEL_NO_PAIN", "CARD.BURNING_PACT", "CARD.FIEND_FIRE", "CARD.SECOND_WIND"},
        "big hit plan": {"CARD.BLUDGEON", "CARD.IMPERVIOUS", "CARD.WHIRLWIND", "CARD.COLOSSUS"},
    },
    "CHARACTER.SILENT": {
        "shiv shell": {"CARD.BLADE_DANCE", "CARD.ACCURACY", "CARD.CLOAK_AND_DAGGER", "CARD.FINISHER"},
        "dex/control": {"CARD.FOOTWORK", "CARD.BLUR", "CARD.LEG_SWEEP", "CARD.BACKFLIP", "CARD.PREPARED"},
        "poison plan": {"CARD.NOXIOUS_FUMES", "CARD.DEADLY_POISON", "CARD.BOUNCING_FLASK", "CARD.POISONED_STAB"},
    },
    "CHARACTER.DEFECT": {
        "frost/control": {"CARD.GLACIER", "CARD.COLD_SNAP", "CARD.COOLHEADED", "CARD.DEFRAGMENT"},
        "energy burst": {"CARD.DOUBLE_ENERGY", "CARD.HYPERBEAM", "CARD.METEOR_STRIKE", "CARD.TURBO"},
        "recursion shell": {"CARD.HOLOGRAM", "CARD.REBOUND", "CARD.ALL_FOR_ONE", "CARD.SCRAPE"},
    },
    "CHARACTER.NECROBINDER": {
        "energy shell": {"CARD.FRIENDSHIP", "CARD.NEGATIVE_PULSE", "CARD.NEUROSURGE", "CARD.PARSE"},
        "debuff plan": {"CARD.DEBILITATE", "CARD.FEAR", "CARD.NO_ESCAPE", "CARD.CAPTURE_SPIRIT"},
        "graveyard value": {"CARD.GRAVE_WARDEN", "CARD.SOW", "CARD.FETCH", "CARD.DEATHS_DOOR"},
    },
    "CHARACTER.REGENT": {
        "stars shell": {"CARD.FALLING_STAR", "CARD.VENERATE", "CARD.CLOAK_OF_STARS", "CARD.SUMMON_FORTH"},
        "control shell": {"CARD.COSMIC_INDIFFERENCE", "CARD.HIDDEN_CACHE", "CARD.GLITTERSTREAM", "CARD.VOID_FORM"},
        "payoff shell": {"CARD.KNOCKOUT_BLOW", "CARD.REFLECT", "CARD.RESONANCE", "CARD.CRUSH_UNDER"},
    },
}


@dataclass
class RunInfo:
    run_id: str
    source_file: str
    start_time_iso: str | None
    build_id: str | None
    ascension: int | None
    primary_character: str
    win: int
    floor_count: int
    killed_by_encounter: str | None
    killed_by_event: str | None


class DeckState:
    def __init__(self, initial_cards: Counter[str] | None = None) -> None:
        self.cards: Counter[tuple[str, int]] = Counter()
        self.inferred_pre_run_cards: Counter[str] = Counter()
        if initial_cards:
            for card_id, copies in initial_cards.items():
                if copies > 0:
                    self.cards[(card_id, 0)] += copies

    def copy(self) -> "DeckState":
        clone = DeckState()
        clone.cards = self.cards.copy()
        clone.inferred_pre_run_cards = self.inferred_pre_run_cards.copy()
        return clone

    def add_card(self, card_id: str, upgrade_level: int = 0) -> None:
        self.cards[(card_id, upgrade_level)] += 1

    def ensure_card(self, card_id: str) -> None:
        if self.total_for(card_id) > 0:
            return
        self.cards[(card_id, 0)] += 1
        self.inferred_pre_run_cards[card_id] += 1

    def remove_card(self, card_id: str) -> None:
        self.ensure_card(card_id)
        candidates = sorted(level for cid, level in self.cards if cid == card_id and self.cards[(cid, level)] > 0)
        level = candidates[0]
        self.cards[(card_id, level)] -= 1
        if self.cards[(card_id, level)] <= 0:
            del self.cards[(card_id, level)]

    def upgrade_card(self, card_id: str) -> None:
        self.ensure_card(card_id)
        candidates = sorted(level for cid, level in self.cards if cid == card_id and self.cards[(cid, level)] > 0)
        level = candidates[0]
        self.cards[(card_id, level)] -= 1
        if self.cards[(card_id, level)] <= 0:
            del self.cards[(card_id, level)]
        self.cards[(card_id, level + 1)] += 1

    def transform_card(self, original_card_id: str, final_card_id: str) -> None:
        self.remove_card(original_card_id)
        self.add_card(final_card_id, 0)

    def total_for(self, card_id: str) -> int:
        return sum(count for (cid, _), count in self.cards.items() if cid == card_id)

    def total_cards(self) -> int:
        return sum(self.cards.values())

    def upgraded_cards(self) -> int:
        return sum(count for (_, level), count in self.cards.items() if level > 0)

    def summary(self) -> dict[str, Any]:
        per_card: dict[str, dict[str, int]] = {}
        for (card_id, upgrade_level), copies in self.cards.items():
            entry = per_card.setdefault(card_id, {"copies": 0, "upgraded_copies": 0, "max_upgrade_level": 0})
            entry["copies"] += copies
            if upgrade_level > 0:
                entry["upgraded_copies"] += copies
                entry["max_upgrade_level"] = max(entry["max_upgrade_level"], upgrade_level)
        cards = sorted(
            (
                {"card_id": card_id, **stats}
                for card_id, stats in per_card.items()
            ),
            key=lambda row: (-row["copies"], row["card_id"]),
        )
        return {
            "total_cards": self.total_cards(),
            "upgraded_cards": self.upgraded_cards(),
            "cards": cards,
        }

    def exact_multiset(self) -> Counter[tuple[str, int]]:
        return self.cards.copy()


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(PROCESSED_DB)
    conn.row_factory = sqlite3.Row
    return conn


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-limit", type=int, default=20)
    args = parser.parse_args()

    TIMELINE_ROOT.mkdir(parents=True, exist_ok=True)
    runs_dir = TIMELINE_ROOT / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)

    conn = connect()
    try:
        runs = load_last_runs(conn, args.run_limit)
        manifest: list[dict[str, Any]] = []
        validation_rows: list[dict[str, Any]] = []

        for run in runs:
            bundle = build_run_bundle(conn, run)
            run_path = runs_dir / f"{run.run_id}.json"
            run_path.write_text(json.dumps(bundle, indent=2), encoding="utf-8")
            manifest.append(
                {
                    "run_id": run.run_id,
                    "character": run.primary_character,
                    "win": run.win,
                    "floor_count": run.floor_count,
                    "timeline_path": str(run_path.relative_to(WORKSPACE)),
                    "decision_count": bundle["decision_count"],
                    "validation_ok": bundle["validation"]["ok"],
                }
            )
            validation_rows.append(
                {
                    "run_id": run.run_id,
                    "character": run.primary_character,
                    "decision_count": bundle["decision_count"],
                    "timeline_offer_count": bundle["validation"]["timeline_offer_count"],
                    "db_offer_count": bundle["validation"]["db_offer_count"],
                    "deck_reconciled": bundle["validation"]["deck_reconciled"],
                    "offer_counts_match": bundle["validation"]["offer_counts_match"],
                    "ok": bundle["validation"]["ok"],
                }
            )

        (TIMELINE_ROOT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        (TIMELINE_ROOT / "validation.json").write_text(json.dumps(validation_rows, indent=2), encoding="utf-8")
    finally:
        conn.close()


def load_last_runs(conn: sqlite3.Connection, run_limit: int) -> list[RunInfo]:
    rows = conn.execute(
        """
        SELECT
            run_id,
            source_file,
            start_time_iso,
            build_id,
            ascension,
            primary_character,
            win,
            floor_count,
            killed_by_encounter,
            killed_by_event
        FROM runs
        WHERE start_time_iso IS NOT NULL
        ORDER BY start_time_iso DESC
        LIMIT ?
        """,
        (run_limit,),
    ).fetchall()
    selected = list(reversed(rows))
    return [
        RunInfo(
            run_id=row["run_id"],
            source_file=row["source_file"],
            start_time_iso=row["start_time_iso"],
            build_id=row["build_id"],
            ascension=row["ascension"],
            primary_character=row["primary_character"],
            win=row["win"],
            floor_count=row["floor_count"],
            killed_by_encounter=row["killed_by_encounter"],
            killed_by_event=row["killed_by_event"],
        )
        for row in selected
    ]


def build_run_bundle(conn: sqlite3.Connection, run: RunInfo) -> dict[str, Any]:
    floor_rows = conn.execute(
        """
        SELECT *
        FROM floors
        WHERE run_id = ?
        ORDER BY floor_num
        """,
        (run.run_id,),
    ).fetchall()

    offers_by_floor = group_rows(
        conn.execute(
            """
            SELECT *
            FROM card_offers
            WHERE run_id = ?
            ORDER BY floor_num, offer_group, offered_index
            """,
            (run.run_id,),
        ).fetchall(),
        "floor_num",
    )
    gains_by_floor = group_rows(query_card_ids(conn, "card_gains", run.run_id), "floor_num")
    removals_by_floor = group_rows(query_card_ids(conn, "card_removals", run.run_id), "floor_num")
    upgrades_by_floor = group_rows(query_card_ids(conn, "card_upgrades", run.run_id), "floor_num")
    enchants_by_floor = group_rows(
        conn.execute(
            """
            SELECT floor_num, card_id, enchantment_id, enchantment_amount
            FROM card_enchants
            WHERE run_id = ?
            ORDER BY floor_num
            """,
            (run.run_id,),
        ).fetchall(),
        "floor_num",
    )
    transforms_by_floor = group_rows(
        conn.execute(
            """
            SELECT floor_num, original_card_id, final_card_id
            FROM card_transforms
            WHERE run_id = ?
            ORDER BY floor_num
            """,
            (run.run_id,),
        ).fetchall(),
        "floor_num",
    )
    relic_choices_by_floor = group_rows(
        conn.execute(
            """
            SELECT floor_num, relic_id, was_picked
            FROM relic_choices
            WHERE run_id = ?
            ORDER BY floor_num, relic_id
            """,
            (run.run_id,),
        ).fetchall(),
        "floor_num",
    )
    potion_choices_by_floor = group_rows(
        conn.execute(
            """
            SELECT floor_num, potion_id, was_picked
            FROM potion_choices
            WHERE run_id = ?
            ORDER BY floor_num, potion_id
            """,
            (run.run_id,),
        ).fetchall(),
        "floor_num",
    )
    event_choices_by_floor = group_rows(
        conn.execute(
            """
            SELECT floor_num, choice_key
            FROM event_choices
            WHERE run_id = ?
            ORDER BY floor_num, choice_key
            """,
            (run.run_id,),
        ).fetchall(),
        "floor_num",
    )
    rest_choices_by_floor = group_rows(
        conn.execute(
            """
            SELECT floor_num, rest_choice
            FROM rest_choices
            WHERE run_id = ?
            ORDER BY floor_num, rest_choice
            """,
            (run.run_id,),
        ).fetchall(),
        "floor_num",
    )
    final_deck_rows = conn.execute(
        """
        SELECT card_id, floor_added_to_deck, current_upgrade_level
        FROM final_deck_cards
        WHERE run_id = ?
        ORDER BY card_index
        """,
        (run.run_id,),
    ).fetchall()
    final_relic_rows = conn.execute(
        """
        SELECT relic_id, floor_added_to_deck
        FROM final_relics
        WHERE run_id = ?
        ORDER BY relic_index
        """,
        (run.run_id,),
    ).fetchall()

    deck_state, inferred_start_extras = build_initial_deck(
        run.primary_character,
        final_deck_rows,
        gains_by_floor.get(1, []),
        transforms_by_floor.get(1, []),
    )
    starting_relics = build_initial_relics(final_relic_rows, relic_choices_by_floor.get(1, []))
    relic_state = list(starting_relics)

    added_relics_by_floor = defaultdict(list)
    for row in final_relic_rows:
        floor = row["floor_added_to_deck"] or 1
        if floor > 1:
            added_relics_by_floor[floor].append(row["relic_id"])

    decision_count = 0
    floors: list[dict[str, Any]] = []

    for floor in floor_rows:
        floor_num = floor["floor_num"]
        deck_before = deck_state.summary()
        relics_before = sorted(relic_state)

        decisions: list[dict[str, Any]] = []
        offered_groups = group_rows(offers_by_floor.get(floor_num, []), "offer_group")
        for offer_group, offer_rows in sorted(offered_groups.items()):
            chosen = [row["offered_card_id"] for row in offer_rows if row["was_picked"]]
            decisions.append(
                {
                    "decision_type": "shop_card_offer" if offer_rows[0]["offer_kind"] == "shop_inventory" else "reward_card_offer",
                    "offer_group": offer_group,
                    "offered_options": [row["offered_card_id"] for row in offer_rows],
                    "chosen_options": chosen,
                    "deck_delta_after": {"cards_gained": chosen},
                }
            )
            decision_count += 1

        floor_relic_choices = relic_choices_by_floor.get(floor_num, [])
        if floor_relic_choices:
            chosen = [row["relic_id"] for row in floor_relic_choices if row["was_picked"]]
            decisions.append(
                {
                    "decision_type": "relic_choice",
                    "offered_options": [row["relic_id"] for row in floor_relic_choices],
                    "chosen_options": chosen,
                    "deck_delta_after": {"relics_gained": chosen},
                }
            )
            decision_count += 1

        floor_rest_choices = [row["rest_choice"] for row in rest_choices_by_floor.get(floor_num, [])]
        for rest_choice in floor_rest_choices:
            decisions.append(
                {
                    "decision_type": "rest_choice",
                    "offered_options": ["SMITH", "HEAL", "REMOVE_CARD", "DIG", "HATCH"],
                    "chosen_options": [rest_choice],
                    "deck_delta_after": {},
                }
            )
            decision_count += 1

        floor_event_choices = [row["choice_key"] for row in event_choices_by_floor.get(floor_num, [])]
        if floor_event_choices:
            decisions.append(
                {
                    "decision_type": "event_choice",
                    "offered_options": floor_event_choices,
                    "chosen_options": floor_event_choices,
                    "deck_delta_after": {},
                }
            )
            decision_count += 1

        floor_removals = [row["card_id"] for row in removals_by_floor.get(floor_num, [])]
        if floor["room_type"] == "shop" and floor_removals:
            decisions.append(
                {
                    "decision_type": "shop_remove",
                    "offered_options": [],
                    "chosen_options": floor_removals,
                    "deck_delta_after": {"cards_removed": floor_removals},
                }
            )
            decision_count += 1

        floor_transforms = [
            {
                "original_card_id": row["original_card_id"],
                "final_card_id": row["final_card_id"],
            }
            for row in transforms_by_floor.get(floor_num, [])
        ]
        if floor_transforms:
            decisions.append(
                {
                    "decision_type": "transform",
                    "offered_options": [row["original_card_id"] for row in floor_transforms],
                    "chosen_options": [row["final_card_id"] for row in floor_transforms],
                    "deck_delta_after": {"transforms": floor_transforms},
                }
            )
            decision_count += 1

        floor_upgrades = [row["card_id"] for row in upgrades_by_floor.get(floor_num, [])]
        if floor_upgrades:
            decisions.append(
                {
                    "decision_type": "upgrade",
                    "offered_options": floor_upgrades,
                    "chosen_options": floor_upgrades,
                    "deck_delta_after": {"cards_upgraded": floor_upgrades},
                }
            )
            decision_count += 1

        floors.append(
            {
                "floor_num": floor_num,
                "act_num": floor["act_num"],
                "act_floor_num": floor["act_floor_num"],
                "room_type": floor["room_type"],
                "map_point_type": floor["map_point_type"],
                "encounter_id": floor["encounter_id"],
                "current_hp": floor["current_hp"],
                "max_hp": floor["max_hp"],
                "current_gold": floor["current_gold"],
                "damage_taken": floor["damage_taken"],
                "gold_spent": floor["gold_spent"],
                "hp_healed": floor["hp_healed"],
                "potions_offered": [row["potion_id"] for row in potion_choices_by_floor.get(floor_num, [])],
                "deck_before_decisions": deck_before,
                "relics_before_decisions": relics_before,
                "deck_tags_before_decisions": infer_deck_tags(run.primary_character, deck_before),
                "decisions": decisions,
            }
        )

        for row in gains_by_floor.get(floor_num, []):
            deck_state.add_card(row["card_id"])
        for row in transforms_by_floor.get(floor_num, []):
            deck_state.transform_card(row["original_card_id"], row["final_card_id"])
        for row in removals_by_floor.get(floor_num, []):
            deck_state.remove_card(row["card_id"])
        for row in upgrades_by_floor.get(floor_num, []):
            deck_state.upgrade_card(row["card_id"])
        for relic_id in added_relics_by_floor.get(floor_num, []):
            relic_state.append(relic_id)

    validation = validate_run(
        run=run,
        floor_rows=floor_rows,
        floors=floors,
        final_deck_rows=final_deck_rows,
        deck_state=deck_state,
    )
    validation["inferred_start_extras"] = counter_to_list(inferred_start_extras)
    validation["inferred_missing_cards"] = counter_to_list(deck_state.inferred_pre_run_cards)

    raw_payload = load_raw_payload(run.source_file)

    return {
        "run": {
            "run_id": run.run_id,
            "source_file": run.source_file,
            "start_time_iso": run.start_time_iso,
            "build_id": run.build_id,
            "ascension": run.ascension,
            "primary_character": run.primary_character,
            "win": bool(run.win),
            "floor_count": run.floor_count,
            "killed_by_encounter": run.killed_by_encounter,
            "killed_by_event": run.killed_by_event,
            "starter_deck_core": counter_to_list(STARTER_DECK_CORE.get(run.primary_character, Counter())),
            "pre_floor_one_extras": counter_to_list(inferred_start_extras),
            "starting_relics": sorted(starting_relics),
            "raw_modifiers": raw_payload.get("modifiers", []),
        },
        "decision_count": decision_count,
        "floors": floors,
        "validation": validation,
    }


def validate_run(
    run: RunInfo,
    floor_rows: list[sqlite3.Row],
    floors: list[dict[str, Any]],
    final_deck_rows: list[sqlite3.Row],
    deck_state: DeckState,
) -> dict[str, Any]:
    final_exact = Counter(
        (row["card_id"], row["current_upgrade_level"] or 0)
        for row in final_deck_rows
    )
    current_exact = deck_state.exact_multiset()
    deck_reconciled = final_exact == current_exact
    missing_from_replay = final_exact - current_exact
    extra_in_replay = current_exact - final_exact
    final_by_card = Counter(card_id for card_id, _ in final_exact.elements())
    current_by_card = Counter(card_id for card_id, _ in current_exact.elements())
    card_identity_reconciled = final_by_card == current_by_card
    upgrade_only_mismatch = card_identity_reconciled and not deck_reconciled
    starter_card_ids = set(STARTER_DECK_CORE.get(run.primary_character, Counter()).keys())
    final_nonstarter = Counter({card_id: copies for card_id, copies in final_by_card.items() if card_id not in starter_card_ids})
    current_nonstarter = Counter({card_id: copies for card_id, copies in current_by_card.items() if card_id not in starter_card_ids})
    nonstarter_card_identity_reconciled = final_nonstarter == current_nonstarter
    starter_delta_total = sum(
        copies
        for (card_id, _), copies in missing_from_replay.items()
        if card_id in starter_card_ids
    ) + sum(
        copies
        for (card_id, _), copies in extra_in_replay.items()
        if card_id in starter_card_ids
    )
    starter_only_mismatch = (
        not card_identity_reconciled
        and all(card_id in starter_card_ids for card_id, _ in missing_from_replay)
        and all(card_id in starter_card_ids for card_id, _ in extra_in_replay)
    )

    db_offer_count = sum(1 for floor in floors for decision in floor["decisions"] if decision["decision_type"] in {"reward_card_offer", "shop_card_offer"})
    timeline_offer_count = db_offer_count

    raw_payload = load_raw_payload(run.source_file)
    raw_offer_count = 0
    for act in raw_payload.get("map_point_history", []):
        for point in act:
            stats = (point.get("player_stats") or [{}])[0]
            if stats.get("card_choices"):
                raw_offer_count += 1

    offer_counts_match = raw_offer_count == timeline_offer_count
    validation_ok = offer_counts_match and (
        deck_reconciled
        or upgrade_only_mismatch
        or (starter_only_mismatch and starter_delta_total <= 3)
        or (nonstarter_card_identity_reconciled and starter_delta_total <= 3)
    )

    return {
        "deck_reconciled": deck_reconciled,
        "card_identity_reconciled": card_identity_reconciled,
        "nonstarter_card_identity_reconciled": nonstarter_card_identity_reconciled,
        "upgrade_only_mismatch": upgrade_only_mismatch,
        "starter_only_mismatch": starter_only_mismatch,
        "starter_delta_total": starter_delta_total,
        "offer_counts_match": offer_counts_match,
        "timeline_offer_count": timeline_offer_count,
        "db_offer_count": raw_offer_count,
        "ok": validation_ok,
        "floor_count": len(floor_rows),
        "final_total_cards": sum(final_exact.values()),
        "replayed_total_cards": sum(current_exact.values()),
        "missing_from_replay": [
            {"card_id": card_id, "upgrade_level": level, "copies": copies}
            for (card_id, level), copies in sorted(missing_from_replay.items(), key=lambda item: (-item[1], item[0][0], item[0][1]))
        ][:10],
        "extra_in_replay": [
            {"card_id": card_id, "upgrade_level": level, "copies": copies}
            for (card_id, level), copies in sorted(extra_in_replay.items(), key=lambda item: (-item[1], item[0][0], item[0][1]))
        ][:10],
    }


def build_initial_deck(
    primary_character: str,
    final_deck_rows: list[sqlite3.Row],
    floor_one_gains: list[sqlite3.Row],
    floor_one_transforms: list[sqlite3.Row],
) -> tuple[DeckState, Counter[str]]:
    starter = STARTER_DECK_CORE.get(primary_character, Counter()).copy()
    floor_one_survivors = Counter(
        row["card_id"]
        for row in final_deck_rows
        if (row["floor_added_to_deck"] or 1) == 1
    )
    floor_one_nonstarter = Counter(row["card_id"] for row in floor_one_gains if row["card_id"])
    for row in floor_one_transforms:
        if row["final_card_id"]:
            floor_one_nonstarter[row["final_card_id"]] += 1
    inferred_extras = (floor_one_survivors - starter) - floor_one_nonstarter
    initial_cards = starter + inferred_extras
    return DeckState(initial_cards), inferred_extras


def build_initial_relics(final_relic_rows: list[sqlite3.Row], floor_one_relic_choices: list[sqlite3.Row]) -> list[str]:
    floor_one_survivors = Counter(
        row["relic_id"]
        for row in final_relic_rows
        if (row["floor_added_to_deck"] or 1) == 1
    )
    floor_one_choice_adds = Counter(
        row["relic_id"]
        for row in floor_one_relic_choices
        if row["was_picked"]
    )
    starting = floor_one_survivors - floor_one_choice_adds
    relics: list[str] = []
    for relic_id, copies in sorted(starting.items()):
        relics.extend([relic_id] * copies)
    return relics


def group_rows(rows: list[sqlite3.Row], key: str) -> dict[Any, list[sqlite3.Row]]:
    grouped: dict[Any, list[sqlite3.Row]] = defaultdict(list)
    for row in rows:
        grouped[row[key]].append(row)
    return grouped


def query_card_ids(conn: sqlite3.Connection, table_name: str, run_id: str) -> list[sqlite3.Row]:
    return conn.execute(
        f"""
        SELECT floor_num, card_id
        FROM {table_name}
        WHERE run_id = ?
        ORDER BY floor_num, card_id
        """,
        (run_id,),
    ).fetchall()


def infer_deck_tags(primary_character: str, deck_summary: dict[str, Any]) -> list[str]:
    cards_present = {row["card_id"] for row in deck_summary["cards"]}
    tags: list[str] = []
    for tag, card_ids in TAG_RULES.get(primary_character, {}).items():
        if cards_present & card_ids:
            tags.append(tag)
    total_cards = deck_summary["total_cards"]
    if total_cards <= 12:
        tags.append("thin deck")
    elif total_cards >= 28:
        tags.append("bloated deck")
    if deck_summary["upgraded_cards"] >= max(3, total_cards // 5):
        tags.append("upgraded core")
    if not tags:
        tags.append("unsettled pile")
    return sorted(set(tags))


def counter_to_list(counter: Counter[str]) -> list[dict[str, Any]]:
    return [
        {"card_id": card_id, "copies": copies}
        for card_id, copies in sorted(counter.items(), key=lambda item: (-item[1], item[0]))
        if copies > 0
    ]


def load_raw_payload(source_file: str) -> dict[str, Any]:
    run_path = WORKSPACE / source_file
    return json.loads(run_path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
