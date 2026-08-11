"""Per-map parameters that live in the competition READMEs, not in the map JSON itself.

The map files are bare grids: they carry the treasure tile but NOT the start position, the
timer, or the per-map point overrides. Those come from each event's README in
aws-ai-community/ai-league-competition-data. Without the start position the grids are
unplayable (BFS from a default (0,0) lands on a wall on several maps).

Note the overrides: London's finale rounds re-priced c17 from 750 down to 50 and finale 2
tripled coins to 750. That is direct evidence that tile values are per-map, so never bake the
default table into the agent's strategy (see AI_LEAGUE_CONTEXT.md section 7).
"""

MAP_META = {
    # El tablero fijo de "Test your agent", capturado de los logs de CloudWatch de la
    # lambda Pathfinding (el payload real que le manda el juego). 6 challenges = 3100 pts.
    "practice-board": {
        "start": (0, 0),
        "timer": 300,
        "lives": 5,
        "treasure_bonus": 1000,
        "overrides": {},
    },
    "Hero-Community-Builder-map": {
        "start": (0, 0),
        "timer": 230,
        "lives": 5,
        "treasure_bonus": 1000,
        "overrides": {},
    },
    "London-Summit-map": {
        "start": (0, 0),
        "timer": 350,
        "lives": 5,
        "treasure_bonus": 1000,
        "overrides": {},
    },
    "London-Summit-finale-1-map": {
        "start": (9, 0),
        "timer": 65,
        "lives": 5,
        "treasure_bonus": 5000,
        "overrides": {"c17": {"points": 50}},
    },
    "London-Summit-finale-2-map": {
        "start": (0, 5),
        "timer": 95,
        "lives": 5,
        "treasure_bonus": 1000,
        "overrides": {"c17": {"points": 50}, "c7": {"points": 750}},
    },
    "London-Summit-finale-3-map": {
        "start": (8, 4),
        "timer": 120,
        "lives": 5,
        "treasure_bonus": 1000,
        "overrides": {"c17": {"points": 50}},
    },
}

# Rough time model, calibrated from our own live run (logs/play-run-2026-08-11T18-31-24.json:
# 6 moves + 1 challenge answered in 14-17s). Moves are cheap; each challenge costs a full LLM
# round-trip. These are ESTIMATES from a single observation — treat the step budgets they
# produce as a sanity bound, not a precise limit.
SECONDS_PER_MOVE = 1.0
SECONDS_PER_CHALLENGE = 10.0


def step_budget(timer: int, expected_challenges: int = 0) -> int:
    """How many moves plausibly fit in the timer, given some challenges will be answered."""
    usable = timer - expected_challenges * SECONDS_PER_CHALLENGE
    return max(0, int(usable / SECONDS_PER_MOVE))
