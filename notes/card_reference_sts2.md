# Slay the Spire 2 — card reference (analysis helpers)

**Purpose:** Stable text to paste into playstyle write-ups and future tooling.  
**Scope:** Cards called out in `playstyle_analysis.md` plus a few Regent extras.

**Important**

- The game is **Early Access**; numbers and wording can change in patches.
- Text below is synthesized from **community databases** (primarily [Untapped.gg STS2](https://sts2.untapped.gg/en/cards) and [slaythespire-2.com](https://slaythespire-2.com/cards)), with gaps filled from short explainers where card pages had broken copy.
- **Regent** cards often use **Stars** as a second cost. Where the scraper showed two numbers (e.g. `1 3`), the second value is treated as Stars based on tier-guide commentary; **confirm in-game** if something feels off.

**Your dataset IDs** (for joins to `sts2.db`) look like `CARD.BLADE_DANCE`, `CARD.FOOTWORK`, etc.

---

## Silent

### Blade Dance — `CARD.BLADE_DANCE`

| Field | Value |
|--------|--------|
| Type / Rarity | Skill · Common |
| Cost | **1 Energy** |
| Base | Add **3** Shivs to your hand. **Exhaust.** |
| Upgraded | Add **4** Shivs to your hand. **Exhaust.** |

### Footwork — `CARD.FOOTWORK`

| Field | Value |
|--------|--------|
| Type / Rarity | Power · Uncommon |
| Cost | **1 Energy** |
| Base | Gain **2** Dexterity. |
| Upgraded | Gain **3** Dexterity. |

### Blur — `CARD.BLUR`

| Field | Value |
|--------|--------|
| Type / Rarity | Skill · Uncommon |
| Cost | **1 Energy** |
| Base | Gain **5** Block. Block is **not** removed at the start of your next turn. |
| Upgraded | Gain **8** Block. Block is **not** removed at the start of your next turn. |

### Piercing Wail — `CARD.PIERCING_WAIL`

| Field | Value |
|--------|--------|
| Type / Rarity | Skill · Common |
| Cost | **1 Energy** |
| Base | **ALL** enemies lose **6** Strength this turn. **Exhaust.** |
| Upgraded | **ALL** enemies lose **8** Strength this turn. **Exhaust.** |

---

## Ironclad

### Battle Trance — `CARD.BATTLE_TRANCE`

| Field | Value |
|--------|--------|
| Type / Rarity | Skill · Uncommon |
| Cost | **0 Energy** |
| Base | Draw **3** cards. You **cannot draw additional cards** this turn. |
| Upgraded | Draw **4** cards. You **cannot draw additional cards** this turn. |

### Demon Form — `CARD.DEMON_FORM`

| Field | Value |
|--------|--------|
| Type / Rarity | Power · Rare |
| Cost | **3 Energy** |
| Base | At the start of your turn, gain **2** Strength. |
| Upgraded | At the start of your turn, gain **3** Strength. |

---

## Defect

### Double Energy — `CARD.DOUBLE_ENERGY`

| Field | Value |
|--------|--------|
| Type / Rarity | Skill · Uncommon |
| Cost | **1 Energy** (base); **0 Energy** (upgraded) |
| Base | **Double** your current Energy. **Exhaust.** |
| Upgraded | Same effect; **cost becomes 0**. |

### Glacier — `CARD.GLACIER`

| Field | Value |
|--------|--------|
| Type / Rarity | Skill · Uncommon |
| Cost | **2 Energy** |
| Base | Gain **6** Block. **Channel 2 Frost.** |
| Upgraded | Gain **9** Block. **Channel 2 Frost.** |

### Hologram — `CARD.HOLOGRAM`

| Field | Value |
|--------|--------|
| Type / Rarity | Skill · Common |
| Cost | **1 Energy** |
| Base | Gain **3** Block. Put a card from your **discard pile** into your hand. **Exhaust.** |
| Upgraded | Gain **5** Block. Put a card from your discard pile into your hand. **No longer Exhaust** (per Untapped upgrade line). |

---

## Necrobinder

### Friendship — `CARD.FRIENDSHIP`

| Field | Value |
|--------|--------|
| Type / Rarity | Power · Uncommon |
| Cost | **1 Energy** |
| Base | Lose **2** Strength. Gain **1 Necrobinder Energy** at the start of each turn. *(Community sites often truncate the middle of this line; effect described consistently in tier notes and explainers.)* |
| Upgraded | Lose **1** Strength. Same energy gain each turn. |

### Debilitate — `CARD.DEBILITATE`

| Field | Value |
|--------|--------|
| Type / Rarity | Attack · Uncommon |
| Cost | **1 Energy** |
| Base | Deal **7** damage. **Vulnerable** and **Weak** are **twice** as effective against that enemy for the next **3** turns. |
| Upgraded | Deal **9** damage. Same debuff rule for **4** turns. |

---

## Regent

### Reflect — `CARD.REFLECT`

| Field | Value |
|--------|--------|
| Type / Rarity | Skill · Uncommon |
| Cost | **1 Energy + 3 Stars** *(second cost inferred from Regent star economy + tier commentary; card text on wikis lists only block/reflect)* |
| Base | Gain **17** Block. Blocked attack damage is **reflected** to the attacker this turn. |
| Upgraded | Gain **21** Block. Same reflect rule. |

### Void Form — `CARD.VOID_FORM`

| Field | Value |
|--------|--------|
| Type / Rarity | Power · Rare |
| Cost | **3 Energy** |
| Base | **End your turn** immediately. The **first 2** cards you play each subsequent turn cost **0**. |
| Upgraded | **End your turn** immediately. The **first 3** cards you play each subsequent turn cost **0**. |

### Particle Wall — `CARD.PARTICLE_WALL`

| Field | Value |
|--------|--------|
| Type / Rarity | Skill · Uncommon |
| Cost | **0 Energy + 2 Stars** *(inferred from dual-cost display + guide commentary)* |
| Base | Gain **9** Block. **Return this card to your hand.** |
| Upgraded | Gain **12** Block. Return this card to your hand. |

### Knockout Blow — `CARD.KNOCKOUT_BLOW`

| Field | Value |
|--------|--------|
| Type / Rarity | Attack · Uncommon |
| Cost | **3 Energy** |
| Base | Deal **30** damage. If this **kills** an enemy, **gain Stars** *(exact number not shown on scraped card pages — verify in-game)*. |
| Upgraded | Deal **38** damage. Same on-kill clause. |

---

## Maintenance

When Mega Crit patches cards, re-check:

- [Untapped STS2 cards](https://sts2.untapped.gg/en/cards)
- Steam in-game collection / hover text

After updating this file, rerun `python3 scripts/build_dataset.py` if you want exports and the dashboard aligned with new run history only (card text is independent of the pipeline).
