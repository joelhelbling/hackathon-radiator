"""Decide which slide shows next.

Pure functions: no clock, no database, no randomness of their own. The caller
passes those in, which keeps this easy to test.
"""

WELCOME_ID = "welcome"


def weight(age_seconds, half_life_seconds, floor):
    """Odds of being picked: 1.0 when new, halving every half-life, down to a floor."""
    return max(floor, 0.5 ** (max(0.0, age_seconds) / half_life_seconds))


def choose(artifacts, last_id, now, cfg, rng, debuts=True):
    """Return the id of the slide to show next.

    artifacts: dicts with "id", "created_at" and "first_shown_at" (None if never shown).
    last_id:   what is on screen now, so it isn't picked again straight away.
    debuts:    whether never-shown artifacts jump the queue (true for the projector).
    """
    candidates = [a for a in artifacts if a["id"] != last_id]
    if debuts:
        unseen = [a for a in candidates if a["first_shown_at"] is None]
        if unseen:
            return min(unseen, key=lambda a: a["created_at"])["id"]

    half_life = cfg.half_life_minutes * 60
    pool = [(a["id"], weight(now - a["created_at"], half_life, cfg.weight_floor))
            for a in candidates]
    if last_id != WELCOME_ID or not pool:
        pool.append((WELCOME_ID, cfg.welcome_weight))

    pick = rng.random() * sum(w for _, w in pool)
    for slide_id, w in pool:
        pick -= w
        if pick < 0:
            return slide_id
    return pool[-1][0]
