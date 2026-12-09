"""Game rules: difficulty settings, puzzle generation, scoring, levels."""
import math
import random
import string

from words import WORDS

# ---- scoring knobs -------------------------------------------------------
STREAK_BONUS = 10          # extra points per consecutive correct word (max 5 steps)
HINT_PENALTY = 25
WRONG_PENALTY = 10
TIME_BONUS_PER_SEC = 2     # only when every word was found
XP_PER_ACHIEVEMENT = 200

_RIGHT_DOWN = [(0, 1), (1, 0)]
_PLUS_DIAG = _RIGHT_DOWN + [(1, 1)]
_ALL_DIRS = _PLUS_DIAG + [(-1, 1), (0, -1), (-1, 0), (-1, -1), (1, -1)]

DIFFICULTIES = {
    "easy": {
        "key": "easy", "label": "Easy", "level_name": "Beginner", "icon": "leaf",
        "tone": "green", "grid": 5, "min_len": 3, "max_len": 5, "words": 4,
        "time": 300, "hints": 5, "per_letter": 20, "dirs": _RIGHT_DOWN,
        "blurb": "Perfect for players who are just getting started. Simple and familiar words.",
    },
    "medium": {
        "key": "medium", "label": "Medium", "level_name": "Intermediate", "icon": "zap",
        "tone": "purple", "grid": 8, "min_len": 5, "max_len": 8, "words": 6,
        "time": 210, "hints": 3, "per_letter": 30, "dirs": _PLUS_DIAG,
        "blurb": "Test your vocabulary and improve your word-finding skills with balanced pacing.",
    },
    "hard": {
        "key": "hard", "label": "Hard", "level_name": "Advanced", "icon": "flame",
        "tone": "amber", "grid": 10, "min_len": 7, "max_len": 10, "words": 6,
        "time": 150, "hints": 1, "per_letter": 40, "dirs": _ALL_DIRS,
        "blurb": "Challenge your vocabulary and push your skills further with complex terms.",
    },
}


# ---- puzzle generation ---------------------------------------------------
def _overlaps(chosen):
    """True if any word is hidden inside another (forwards or backwards)."""
    return any(a != b and (a in b or a[::-1] in b) for a in chosen for b in chosen)


def _try_place(chosen, n, dirs, rng):
    grid = [[None] * n for _ in range(n)]
    placements = []
    for word in sorted(chosen, key=len, reverse=True):
        length = len(word)
        for _ in range(400):
            dr, dc = rng.choice(dirs)
            rows = range(0, n) if dr == 0 else (range(0, n - length + 1) if dr == 1 else range(length - 1, n))
            cols = range(0, n) if dc == 0 else (range(0, n - length + 1) if dc == 1 else range(length - 1, n))
            if not rows or not cols:
                continue
            r, c = rng.choice(rows), rng.choice(cols)
            cells = [(r + dr * i, c + dc * i) for i in range(length)]
            if all(grid[y][x] in (None, word[i]) for i, (y, x) in enumerate(cells)):
                for i, (y, x) in enumerate(cells):
                    grid[y][x] = word[i]
                placements.append({"word": word, "row": r, "col": c, "dr": dr, "dc": dc})
                break
        else:
            return None
    return grid, placements


def generate_puzzle(difficulty, rng=random):
    """Return (grid_as_row_major_string, placements) for a difficulty key."""
    cfg = DIFFICULTIES[difficulty]
    n = cfg["grid"]
    pool = [w for w in WORDS if cfg["min_len"] <= len(w) <= min(cfg["max_len"], n)]
    for _ in range(500):
        chosen = rng.sample(pool, cfg["words"])
        if _overlaps(chosen):
            continue
        placed = _try_place(chosen, n, cfg["dirs"], rng)
        if placed:
            grid, placements = placed
            for r in range(n):
                for c in range(n):
                    if grid[r][c] is None:
                        grid[r][c] = rng.choice(string.ascii_uppercase)
            rng.shuffle(placements)
            return "".join("".join(row) for row in grid), placements
    raise RuntimeError(f"could not generate a {difficulty} puzzle")


def line_cells(start, end, n):
    """Cells on the straight line start -> end (inclusive), or None if not a line."""
    try:
        (r1, c1), (r2, c2) = start, end
        r1, c1, r2, c2 = int(r1), int(c1), int(r2), int(c2)
    except (TypeError, ValueError):
        return None
    if not all(0 <= v < n for v in (r1, c1, r2, c2)):
        return None
    dr, dc = r2 - r1, c2 - c1
    if not (dr == 0 or dc == 0 or abs(dr) == abs(dc)):
        return None
    steps = max(abs(dr), abs(dc))
    sr = (dr > 0) - (dr < 0)
    sc = (dc > 0) - (dc < 0)
    return [[r1 + sr * i, c1 + sc * i] for i in range(steps + 1)]


def mask_word(word):
    """'PUZZLE' -> 'P _ _ _ _ E'"""
    return " ".join([word[0]] + ["_"] * (len(word) - 2) + [word[-1]])


# ---- scoring -------------------------------------------------------------
def word_points(word, difficulty, streak):
    cfg = DIFFICULTIES[difficulty]
    return len(word) * cfg["per_letter"] + STREAK_BONUS * min(max(streak - 1, 0), 5)


def calc_score(word_points_total, time_bonus, hints_used, wrong_submissions):
    return max(0, word_points_total + time_bonus - HINT_PENALTY * hints_used
               - WRONG_PENALTY * wrong_submissions)


def elapsed_seconds(game, now):
    end = game["paused_at"] if game["paused_at"] else now
    return max(0.0, end - game["started_at"] - game["paused_total"])


# ---- levels --------------------------------------------------------------
_TITLES = [(1, "Novice"), (3, "Learner"), (6, "Seeker"), (10, "Explorer"),
           (15, "Strategist"), (20, "Master")]


def level_info(xp):
    """Level n starts at 180 * (n - 1)^2 XP."""
    level = 1 + int(math.sqrt(max(xp, 0) / 180))
    floor, ceil = 180 * (level - 1) ** 2, 180 * level ** 2
    title = [t for lvl, t in _TITLES if level >= lvl][-1]
    return {"level": level, "title": title, "xp": xp,
            "progress": round((xp - floor) / (ceil - floor) * 100)}
