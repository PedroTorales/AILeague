"""Offline replica of the AI League dungeon engine: walk a path, score the run.

Why this exists: the live "Test your agent" board is a fixed map that only ever routes
through one c3 tile (see AI_LEAGUE_CONTEXT.md), so there is no way to measure a change to
c1/c2/c4/c18 handling against it. This reimplements the movement + scoring rules from the
community-edition engine so strategies can be compared against REAL competition maps
(sim/maps/) without burning live attempts.

Rules mirrored from ai-league-community-edition/lambda/agentic-api/game_runner.py and
score_calculator.py. Tile point/damage values are the documented defaults; real maps may
override them per-map (see AI_LEAGUE_CONTEXT.md section 7), so pass tile_overrides when a
map's README lists them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Set, Tuple

TREASURE = "treasure"
COINS = "c7"
SPIKES = "c8"

DOOR_TILES = {"c30", "c31", "c32", "c33"}
KEY_TILES = {"c40", "c41", "c42", "c43"}
KEY_TO_DOOR = {"c40": "c30", "c41": "c31", "c42": "c32", "c43": "c33"}

CHALLENGE_TILES = {
    "c1", "c2", "c3", "c4", "c5", "c6",
    "c17", "c18",
    *DOOR_TILES, *KEY_TILES,
}

DEFAULT_TILE_CONFIG: Dict[str, Dict[str, int]] = {
    "c1": {"points": 400, "damage": 1},
    "c2": {"points": 600, "damage": 1},
    "c3": {"points": 550, "damage": 1},
    "c4": {"points": 800, "damage": 1},
    "c5": {"points": 250, "damage": 1},
    "c6": {"points": 1000, "damage": 2},
    "c7": {"points": 250, "damage": 0},
    "c8": {"points": 0, "damage": 1},
    "c17": {"points": 750, "damage": 2},
    "c18": {"points": 500, "damage": 1},
    "c30": {"points": 1000, "damage": 5},
    "c31": {"points": 1000, "damage": 5},
    "c32": {"points": 1000, "damage": 5},
    "c33": {"points": 1000, "damage": 5},
    "c40": {"points": 50, "damage": 0},
    "c41": {"points": 50, "damage": 0},
    "c42": {"points": 50, "damage": 0},
    "c43": {"points": 50, "damage": 0},
}

MOVES = {"up": (-1, 0), "down": (1, 0), "left": (0, -1), "right": (0, 1)}

# Token cost per challenge answered, used to model the tokenBonus. 265 is the measured
# average from our own live runs (logs/play-run-*.json: 529 tokens / 2 challenges).
DEFAULT_TOKENS_PER_CHALLENGE = 265

# Wall-clock model. Calibrated from one live run (6 moves + 1 challenge in ~14-17s), so these
# are estimates: moves are near-free, each challenge costs a full LLM round-trip. The timer
# matters a lot on the short finale maps (65-120s), where a greedy detour strategy can easily
# collect more challenges than it has seconds to answer.
SECONDS_PER_MOVE = 1.0
SECONDS_PER_CHALLENGE = 10.0

_CUSTOM_MODEL_REDUCTION = {0: 0.0, 1: 0.50, 2: 0.70, 3: 0.85, 4: 0.92}


def custom_model_reduction(n: int) -> float:
    if n < 0:
        return 0.0
    return 0.95 if n >= 5 else _CUSTOM_MODEL_REDUCTION.get(n, 0.0)


@dataclass
class RunResult:
    outcome: str  # "victory" | "game_over" | "path_ended" | "timeout"
    lives: int
    challenge_points: int
    coin_points: int
    reached_treasure: bool
    challenges_visited: int
    steps: int
    events: List[str] = field(default_factory=list)
    est_seconds: float = 0.0

    # filled in by score()
    total_score: int = 0
    qa_score: int = 0
    life_bonus: int = 0
    token_bonus: int = 0
    treasure_bonus: int = 0


def tile_cfg(tile: str, overrides: Optional[Dict[str, Dict[str, int]]] = None) -> Dict[str, int]:
    cfg = dict(DEFAULT_TILE_CONFIG.get(tile, {"points": 0, "damage": 0}))
    if overrides and tile in overrides:
        cfg.update(overrides[tile])
    return cfg


def find_tile(grid: Sequence[Sequence[str]], target: str) -> Optional[Tuple[int, int]]:
    for r, row in enumerate(grid):
        for c, cell in enumerate(row):
            if cell == target:
                return (r, c)
    return None


def simulate(
    grid: Sequence[Sequence[str]],
    path: Sequence[str],
    start: Optional[Tuple[int, int]] = None,
    starting_lives: int = 5,
    winnable: Optional[Set[str]] = None,
    tile_overrides: Optional[Dict[str, Dict[str, int]]] = None,
    timer: Optional[int] = None,
) -> RunResult:
    """Walk `path` (a list of "up"/"down"/"left"/"right") from `start` and score it.

    `winnable` is the set of challenge tile types the agent can actually answer correctly.
    Anything not in that set is treated as a failed challenge (costs damage, earns nothing) —
    this is what makes the c2/c4 gap measurable in points.

    `timer` (seconds) ends the run early when the estimated wall-clock cost of the moves and
    challenges so far exceeds it, matching the real game (the champion stops exploring when
    time runs out, keeping earned points but forfeiting the treasure bonus).
    """
    if winnable is None:
        winnable = set(CHALLENGE_TILES)

    rows, cols = len(grid), len(grid[0])
    if start is None:
        start = find_tile(grid, "start") or (0, 0)

    r, c = start
    lives = starting_lives
    challenge_points = 0
    coin_points = 0
    challenges_visited = 0
    consumed: Set[str] = set()
    unlocked_doors: Set[str] = set()
    events: List[str] = []
    reached_treasure = False
    outcome = "path_ended"
    steps = 0
    elapsed = 0.0

    for move in path:
        if move not in MOVES:
            events.append(f"invalid move {move!r}")
            outcome = "game_over"
            lives = 0
            break
        dr, dc = MOVES[move]
        r, c = r + dr, c + dc
        steps += 1
        elapsed += SECONDS_PER_MOVE
        if timer is not None and elapsed > timer:
            events.append(f"step {steps}: out of time ({elapsed:.0f}s > {timer}s)")
            outcome = "timeout"
            steps -= 1
            break

        if not (0 <= r < rows and 0 <= c < cols):
            events.append(f"step {steps}: walked off-grid -> game over")
            lives = 0
            outcome = "game_over"
            break

        cell = grid[r][c]
        if cell == "wall":
            events.append(f"step {steps}: hit a wall at ({r},{c}) -> game over")
            lives = 0
            outcome = "game_over"
            break

        key = f"{r},{c}"
        if key in consumed:
            continue

        if cell == TREASURE:
            reached_treasure = True
            consumed.add(key)
            events.append(f"step {steps}: reached treasure at ({r},{c})")
            outcome = "victory"
            break

        if cell == COINS:
            pts = tile_cfg(cell, tile_overrides)["points"]
            coin_points += pts
            consumed.add(key)
            events.append(f"step {steps}: coins at ({r},{c}) +{pts}")
            continue

        if cell == SPIKES:
            dmg = tile_cfg(cell, tile_overrides)["damage"]
            lives -= dmg
            consumed.add(key)
            events.append(f"step {steps}: spikes at ({r},{c}) -{dmg} life")
            if lives <= 0:
                outcome = "game_over"
                break
            continue

        if cell in DOOR_TILES:
            cfg = tile_cfg(cell, tile_overrides)
            consumed.add(key)
            challenges_visited += 1
            elapsed += SECONDS_PER_CHALLENGE
            if cell in unlocked_doors and cell in winnable:
                challenge_points += cfg["points"]
                events.append(f"step {steps}: opened {cell} at ({r},{c}) +{cfg['points']}")
            else:
                lives -= cfg["damage"]
                why = "no key" if cell not in unlocked_doors else "wrong answer"
                events.append(f"step {steps}: {cell} at ({r},{c}) {why} -{cfg['damage']} lives")
                if lives <= 0:
                    outcome = "game_over"
                    break
            continue

        if cell in KEY_TILES:
            cfg = tile_cfg(cell, tile_overrides)
            consumed.add(key)
            challenges_visited += 1
            elapsed += SECONDS_PER_CHALLENGE
            unlocked_doors.add(KEY_TO_DOOR[cell])
            challenge_points += cfg["points"]
            events.append(f"step {steps}: picked up {cell} at ({r},{c}) +{cfg['points']}")
            continue

        if cell in CHALLENGE_TILES:
            cfg = tile_cfg(cell, tile_overrides)
            consumed.add(key)
            challenges_visited += 1
            elapsed += SECONDS_PER_CHALLENGE
            if cell in winnable:
                challenge_points += cfg["points"]
                events.append(f"step {steps}: won {cell} at ({r},{c}) +{cfg['points']}")
            else:
                lives -= cfg["damage"]
                events.append(f"step {steps}: LOST {cell} at ({r},{c}) -{cfg['damage']} lives")
                if lives <= 0:
                    outcome = "game_over"
                    break
            continue

        # "normal" / "start" — nothing happens

    return RunResult(
        outcome=outcome,
        lives=max(0, lives),
        challenge_points=challenge_points,
        coin_points=coin_points,
        reached_treasure=reached_treasure,
        challenges_visited=challenges_visited,
        steps=steps,
        events=events,
        est_seconds=elapsed,
    )


def score(
    run: RunResult,
    tokens_per_challenge: int = DEFAULT_TOKENS_PER_CHALLENGE,
    custom_models: int = 0,
    lives_multiplier: int = 250,
    token_bonus_base: int = 1000,
    treasure_bonus_value: int = 1000,
) -> RunResult:
    """Fill in the score fields on a RunResult using the engine's exact formula."""
    run.qa_score = run.challenge_points + run.coin_points
    run.life_bonus = run.lives * lives_multiplier
    run.treasure_bonus = treasure_bonus_value if run.reached_treasure else 0

    if run.challenges_visited <= 0:
        run.token_bonus = round(max(0, token_bonus_base))
    else:
        total_tokens = tokens_per_challenge * run.challenges_visited
        penalty = (total_tokens / run.challenges_visited) * (1 - custom_model_reduction(custom_models))
        run.token_bonus = round(max(0.0, min(token_bonus_base - penalty, token_bonus_base)))

    run.total_score = run.qa_score + run.life_bonus + run.token_bonus + run.treasure_bonus
    return run
