"""
Local Streamlit dashboard for Slay the Spire 2 analytics (reads processed/sts2.db).

Run from repo root:
  cd dashboard && pip install -r requirements.txt && streamlit run app.py
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "processed" / "sts2.db"


def connect() -> sqlite3.Connection:
    if not DB_PATH.is_file():
        st.error(f"Database not found: `{DB_PATH}`. Run `python3 scripts/build_dataset.py` first.")
        st.stop()
    return sqlite3.connect(DB_PATH, check_same_thread=False)


@st.cache_data(ttl=None)
def load_character_summary() -> pd.DataFrame:
    with connect() as conn:
        return pd.read_sql_query("SELECT * FROM character_summary", conn)


@st.cache_data(ttl=None)
def load_card_pick_stats() -> pd.DataFrame:
    with connect() as conn:
        return pd.read_sql_query("SELECT * FROM card_pick_stats", conn)


@st.cache_data(ttl=None)
def load_card_elo() -> pd.DataFrame:
    with connect() as conn:
        return pd.read_sql_query("SELECT * FROM card_elo", conn)


@st.cache_data(ttl=None)
def load_character_card_pick_stats() -> pd.DataFrame:
    with connect() as conn:
        return pd.read_sql_query("SELECT * FROM character_card_pick_stats", conn)


@st.cache_data(ttl=None)
def load_runs() -> pd.DataFrame:
    with connect() as conn:
        return pd.read_sql_query(
            """
            SELECT run_id, start_time_iso, primary_character, ascension, win,
                   was_abandoned, floor_count, killed_by_encounter, game_mode
            FROM runs
            ORDER BY start_time_unix DESC NULLS LAST
            """,
            conn,
        )


@st.cache_data(ttl=None)
def load_pairwise_picked_over(card_id: str) -> pd.DataFrame:
    with connect() as conn:
        return pd.read_sql_query(
            """
            SELECT skipped_card_id AS other_card_id, COUNT(*) AS times
            FROM card_pair_results
            WHERE picked_card_id = ?
            GROUP BY skipped_card_id
            ORDER BY times DESC, other_card_id ASC
            """,
            conn,
            params=(card_id,),
        )


@st.cache_data(ttl=None)
def load_pairwise_skipped_for(card_id: str) -> pd.DataFrame:
    with connect() as conn:
        return pd.read_sql_query(
            """
            SELECT picked_card_id AS other_card_id, COUNT(*) AS times
            FROM card_pair_results
            WHERE skipped_card_id = ?
            GROUP BY picked_card_id
            ORDER BY times DESC, other_card_id ASC
            """,
            conn,
            params=(card_id,),
        )


@st.cache_data(ttl=None)
def load_runs_where_card_picked(card_id: str) -> pd.DataFrame:
    with connect() as conn:
        return pd.read_sql_query(
            """
            SELECT r.run_id, r.start_time_iso, r.primary_character, r.ascension, r.win,
                   co.floor_num, co.encounter_id
            FROM card_offers co
            JOIN runs r USING (run_id)
            WHERE co.offered_card_id = ? AND co.was_picked = 1 AND co.offer_kind = 'reward'
            ORDER BY r.start_time_unix DESC NULLS LAST, co.floor_num ASC
            """,
            conn,
            params=(card_id,),
        )


def merged_cards_table() -> pd.DataFrame:
    picks = load_card_pick_stats()
    elo = load_card_elo()
    out = picks.merge(elo, on="card_id", how="outer")
    return out


def page_overview() -> None:
    st.header("Overview")
    st.markdown(
        """
        Stats come from your local `processed/sts2.db` (reward screens, runs, pairwise picks).
        **Elo and “win rate when picked” are descriptive, not proof a card is stronger** —
        they mix preference, deck context, and survivorship. Use sample-size filters on the Cards page.
        """
    )
    runs = load_runs()
    total = len(runs)
    wins = int(runs["win"].sum()) if total else 0
    c1, c2, c3 = st.columns(3)
    c1.metric("Runs in DB", total)
    c2.metric("Wins", wins)
    c3.metric("Overall win %", f"{100.0 * wins / total:.1f}%" if total else "—")

    st.subheader("By character")
    cs = load_character_summary()
    st.dataframe(cs, use_container_width=True, hide_index=True)


def page_cards() -> None:
    st.header("Cards")
    df = merged_cards_table()
    df = df.rename(
        columns={
            "elo_rating": "elo",
            "reward_times_offered": "offered",
            "reward_times_picked": "picked",
            "reward_pick_rate_pct": "pick_rate_pct",
            "reward_win_rate_when_picked_pct": "win_pct_if_picked",
            "reward_win_rate_when_offered_pct": "win_pct_if_offered",
        }
    )

    c1, c2, c3 = st.columns(3)
    min_offered = c1.slider("Min reward offers", min_value=0, max_value=50, value=5, step=1)
    search = c2.text_input("Filter card id contains", value="", placeholder="e.g. BLADE")
    sort_by = c3.selectbox(
        "Sort by",
        options=[
            "elo",
            "pick_rate_pct",
            "win_pct_if_picked",
            "offered",
            "picked",
            "card_id",
        ],
    )

    filtered = df.copy()
    if min_offered > 0:
        filtered = filtered[filtered["offered"].fillna(0) >= min_offered]
    if search.strip():
        q = search.strip().upper()
        filtered = filtered[filtered["card_id"].str.upper().str.contains(q, na=False)]
    ascending = sort_by == "card_id"
    filtered = filtered.sort_values(
        by=sort_by,
        ascending=ascending,
        na_position="last",
    )

    st.dataframe(
        filtered,
        use_container_width=True,
        hide_index=True,
        column_config={
            "elo": st.column_config.NumberColumn(format="%.1f"),
            "pick_rate_pct": st.column_config.NumberColumn(format="%.2f"),
            "win_pct_if_picked": st.column_config.NumberColumn(format="%.2f"),
            "win_pct_if_offered": st.column_config.NumberColumn(format="%.2f"),
        },
    )

    plot_df = filtered.dropna(subset=["pick_rate_pct", "win_pct_if_picked", "offered"])
    if len(plot_df) >= 3:
        st.subheader("Pick rate vs win rate (if picked)")
        fig = px.scatter(
            plot_df,
            x="pick_rate_pct",
            y="win_pct_if_picked",
            size="offered",
            hover_name="card_id",
            size_max=40,
            labels={
                "pick_rate_pct": "Pick rate % (reward screens)",
                "win_pct_if_picked": "Win % when picked",
                "offered": "Times offered",
            },
        )
        fig.update_layout(height=520, margin=dict(l=0, r=0, t=40, b=0))
        st.plotly_chart(fig, use_container_width=True)


def page_by_character() -> None:
    st.header("Cards by character")
    df = load_character_card_pick_stats()
    chars = sorted(df["character"].dropna().unique().tolist())
    if not chars:
        st.warning("No character data.")
        return
    char = st.selectbox("Character", options=chars)
    min_offered = st.slider("Min reward offers", 0, 50, 3, key="char_min_off")
    sub = df[df["character"] == char]
    if min_offered > 0:
        sub = sub[sub["reward_times_offered"] >= min_offered]
    sub = sub.sort_values(
        by=["reward_win_rate_when_picked_pct", "reward_times_picked"],
        ascending=[False, False],
        na_position="last",
    )
    st.dataframe(sub, use_container_width=True, hide_index=True)


def page_card_detail() -> None:
    st.header("Card detail")
    df = merged_cards_table()
    ids = sorted(df["card_id"].dropna().astype(str).unique().tolist())
    if not ids:
        st.warning("No cards in database.")
        return
    card_id = st.selectbox("Card", options=ids)

    sub = df[df["card_id"] == card_id]
    row = sub.iloc[0] if len(sub) else None
    if row is not None:
        c1, c2, c3, c4 = st.columns(4)
        elo = row.get("elo_rating")
        c1.metric("Elo", f"{float(elo):.1f}" if pd.notna(elo) else "—")
        offers = row.get("reward_times_offered")
        c2.metric("Reward offers", int(offers) if pd.notna(offers) else "—")
        pr = row.get("reward_pick_rate_pct")
        c3.metric("Pick rate %", f"{float(pr):.1f}" if pd.notna(pr) else "—")
        wr = row.get("reward_win_rate_when_picked_pct")
        c4.metric("Win % if picked", f"{float(wr):.1f}" if pd.notna(wr) else "—")

    st.subheader("Picked this over… (pairwise on reward screens)")
    over = load_pairwise_picked_over(card_id)
    st.dataframe(over, use_container_width=True, hide_index=True)

    st.subheader("Skipped this for… (you took the other card)")
    skipped = load_pairwise_skipped_for(card_id)
    st.dataframe(skipped, use_container_width=True, hide_index=True)

    st.subheader("Runs where this card was picked (reward)")
    runs_pick = load_runs_where_card_picked(card_id)
    st.dataframe(runs_pick, use_container_width=True, hide_index=True)


def page_runs() -> None:
    st.header("Runs")
    runs = load_runs()
    c1, c2, c3 = st.columns(3)
    char_opts = ["(all)"] + sorted(runs["primary_character"].dropna().unique().tolist())
    char_f = c1.selectbox("Character", char_opts)
    win_f = c2.selectbox("Outcome", ["(all)", "Wins only", "Losses only"])
    asc_max = int(runs["ascension"].max()) if len(runs) else 20
    asc = c3.slider("Max ascension", 0, max(asc_max, 20), value=max(asc_max, 20))

    sub = runs.copy()
    if char_f != "(all)":
        sub = sub[sub["primary_character"] == char_f]
    if win_f == "Wins only":
        sub = sub[sub["win"] == 1]
    elif win_f == "Losses only":
        sub = sub[sub["win"] == 0]
    sub = sub[sub["ascension"] <= asc]
    st.dataframe(sub, use_container_width=True, hide_index=True)


def main() -> None:
    st.set_page_config(page_title="STS2 Analytics", layout="wide")
    st.sidebar.title("STS2 dashboard")
    st.sidebar.caption(str(DB_PATH))

    if st.sidebar.button("Reload data (clear cache)"):
        st.cache_data.clear()
        st.rerun()

    page = st.sidebar.radio(
        "Page",
        options=["Overview", "Cards", "By character", "Card detail", "Runs"],
        index=0,
    )

    if page == "Overview":
        page_overview()
    elif page == "Cards":
        page_cards()
    elif page == "By character":
        page_by_character()
    elif page == "Card detail":
        page_card_detail()
    else:
        page_runs()


if __name__ == "__main__":
    main()
