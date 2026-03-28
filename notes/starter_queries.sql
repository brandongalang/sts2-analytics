-- Win rate by character
SELECT *
FROM character_summary;

-- Reward-screen card pick stats across all characters
SELECT *
FROM card_pick_stats
WHERE reward_times_offered >= 5
ORDER BY reward_win_rate_when_picked_pct DESC, reward_times_picked DESC, card_id ASC;

-- Reward-screen card pick stats within each character
SELECT *
FROM character_card_pick_stats
WHERE reward_times_offered >= 3
ORDER BY character ASC, reward_win_rate_when_picked_pct DESC, reward_times_picked DESC, card_id ASC;

-- Elo-style ranking based on pairwise reward-screen choices
SELECT *
FROM card_elo
ORDER BY elo_rating DESC, appearances DESC, card_id ASC;

-- Which cards were offered beside Blade Dance?
SELECT
    skipped_card_id,
    COUNT(*) AS losses_to_blade_dance
FROM card_pair_results
WHERE picked_card_id = 'CARD.BLADE_DANCE'
GROUP BY skipped_card_id
ORDER BY losses_to_blade_dance DESC, skipped_card_id ASC;

-- Runs where a given card was picked
SELECT
    r.run_id,
    r.start_time_iso,
    r.primary_character,
    r.ascension,
    r.win,
    co.floor_num,
    co.encounter_id
FROM card_offers co
JOIN runs r USING (run_id)
WHERE co.offered_card_id = 'CARD.BLADE_DANCE'
  AND co.was_picked = 1
ORDER BY r.start_time_unix, co.floor_num;
