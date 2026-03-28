-- Card catalog lives in processed/card_catalog.sqlite (community JSON import).
-- Run history lives in processed/sts2.db. Attach and join on card_id.

ATTACH 'card_catalog.sqlite' AS cat;

-- Offered cards with English name and type
SELECT
    co.offered_card_id,
    c.name_eng,
    c.card_type,
    c.rarity,
    c.cost,
    c.text_raw_eng,
    co.was_picked,
    r.win
FROM card_offers co
JOIN runs r USING (run_id)
LEFT JOIN cat.cards c ON c.card_id = co.offered_card_id
WHERE co.offered_card_id = 'CARD.BLADE_DANCE'
LIMIT 20;

-- Cards that appear in your saves but are missing from the catalog (should be 0 until a patch adds new cards)
SELECT DISTINCT co.offered_card_id
FROM card_offers co
LEFT JOIN cat.cards c ON c.card_id = co.offered_card_id
WHERE c.card_id IS NULL;

-- Cost model summary (Regent star *play* costs are usually NULL—see cost_model_notes)
SELECT cost_model, COUNT(*) AS n
FROM cat.card_cost_model
GROUP BY cost_model
ORDER BY n DESC;

-- Regent cards with star-related effects vs JSON-energy-only rows
SELECT card_key, modeled_energy_cost, star_cost, cost_model, cost_model_notes, model_uses_stars
FROM cat.cards_normalized
WHERE category = 'Regent'
ORDER BY cost_model, card_key
LIMIT 40;

-- Join offers to human text + cost interpretation
SELECT
    co.offered_card_id,
    n.name_eng,
    n.modeled_energy_cost,
    n.star_cost,
    n.cost_model,
    n.model_uses_stars,
    co.was_picked
FROM card_offers co
LEFT JOIN cat.cards_normalized n ON n.card_id = co.offered_card_id
WHERE co.offered_card_id IN ('CARD.PARTICLE_WALL', 'CARD.VENERATE', 'CARD.CRESCENT_SPEAR')
LIMIT 20;
