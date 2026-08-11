"""Pathfinding strategies, scored against the offline engine.

`swift` and `get_coins` replicate the reference Pathfinder lambda that ships with the game
(ai-league-community-edition/lambda/pathfinder-tool/index.py) so we have an honest baseline.

`value_path` is ours. It used to be a second implementation living in this file, which promptly
drifted: the lambda got upgraded to beam search while this copy stayed greedy, so compare.py was
quietly measuring code that no longer matched anything deployable. There is now ONE
implementation and it is the one that ships (agent/lambdas/pathfinding_v2.py); what follows is a
thin adapter onto its real handler.
"""

from __future__ import annotations

import importlib.util
import json
from collections import deque
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from engine import CHALLENGE_TILES, COINS, TREASURE, find_tile

DIRECTIONS = [(-1, 0, "up"), (1, 0, "down"), (0, -1, "left"), (0, 1, "right")]


# --------------------------------------------------------------------------------------
# Reference strategies (replicas of the shipped Pathfinder lambda)
# --------------------------------------------------------------------------------------

def _bfs(grid, start: Tuple[int, int], goal: Tuple[int, int]) -> Optional[List[str]]:
    rows, cols = len(grid), len(grid[0])
    q = deque([(start[0], start[1], [])])
    seen = {start}
    while q:
        r, c, path = q.popleft()
        if (r, c) == goal:
            return path
        for dr, dc, mv in DIRECTIONS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and grid[nr][nc] != "wall" and (nr, nc) not in seen:
                seen.add((nr, nc))
                q.append((nr, nc, path + [mv]))
    return None


def swift(grid, start=None, **_) -> List[str]:
    """BFS shortest path to the treasure (the game's default)."""
    start = start or find_tile(grid, "start") or (0, 0)
    treasure = find_tile(grid, TREASURE)
    if not treasure:
        return []
    return _bfs(grid, start, treasure) or []


def get_coins(grid, start=None, **_) -> List[str]:
    """Greedily grab the nearest c7 coin repeatedly, then head for the treasure."""
    start = start or find_tile(grid, "start") or (0, 0)
    treasure = find_tile(grid, TREASURE)
    if not treasure:
        return []

    board = [list(row) for row in grid]
    r, c = start
    full: List[str] = []
    rows, cols = len(board), len(board[0])

    for _ in range(50):
        q = deque([(r, c, [])])
        seen = {(r, c)}
        targets = []
        while q:
            cr, cc, p = q.popleft()
            if board[cr][cc] == COINS and (cr, cc) != (r, c):
                targets.append((max(len(p), 1), p, cr, cc))
            for dr, dc, mv in DIRECTIONS:
                nr, nc = cr + dr, cc + dc
                if 0 <= nr < rows and 0 <= nc < cols and board[nr][nc] != "wall" and (nr, nc) not in seen:
                    seen.add((nr, nc))
                    q.append((nr, nc, p + [mv]))
        if not targets:
            break
        targets.sort(key=lambda t: t[0])
        _, path_to, r, c = targets[0]
        full.extend(path_to)
        board[r][c] = "normal"

    tail = _bfs(board, (r, c), treasure)
    return full + tail if tail is not None else swift(grid, start)


# --------------------------------------------------------------------------------------
# Value-aware strategy: adapter onto the deployable lambda
# --------------------------------------------------------------------------------------

_LAMBDA_PATH = Path(__file__).resolve().parent.parent / "lambdas" / "pathfinding_v2.py"
_spec = importlib.util.spec_from_file_location("pathfinding_v2", _LAMBDA_PATH)
pathfinding_v2 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pathfinding_v2)


def value_path(
    grid,
    start=None,
    winnable: Optional[Set[str]] = None,
    time_budget: Optional[float] = None,
    tile_overrides: Optional[Dict[str, Dict[str, int]]] = None,
    starting_lives: int = 5,
    **_,
) -> List[str]:
    """Plan a route by calling the deployable lambda through its real handler.

    Going through the handler (rather than importing its internals) means compare.py exercises
    the same entry point and payload shape the AgentCore Gateway uses, so a change that would
    break in production breaks here too.
    """
    start = start or find_tile(grid, "start") or (0, 0)
    if winnable is None:
        winnable = set(CHALLENGE_TILES)

    event = {
        "game_map": [list(row) for row in grid],
        "start_pos": list(start),
        "strategy": "value",
        "avoid": sorted(set(pathfinding_v2.CHALLENGE_TILES) - set(winnable)),
        "time_limit": time_budget if time_budget is not None else pathfinding_v2.DEFAULT_TIMER,
        "lives": starting_lives,
        "tile_config": tile_overrides or {},
    }
    body = json.loads(pathfinding_v2.lambda_handler(event, None)["body"])
    return body.get("path") or []


STRATEGIES = {
    "swift": swift,
    "get_coins": get_coins,
    "value_path": value_path,
}
