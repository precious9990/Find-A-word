"""XP / level maths. Identical formula to the game module so both halves agree after merging."""
import math

TITLES = [(1, "Novice"), (3, "Learner"), (6, "Seeker"), (10, "Explorer"), (15, "Strategist"), (20, "Master")]


def title_for(level):
    return [t for lvl, t in TITLES if level >= lvl][-1]


def level_info(xp):
    """Level n starts at 180 * (n - 1)^2 XP."""
    xp = max(int(xp or 0), 0)
    level = 1 + int(math.sqrt(xp / 180))
    floor, ceil = 180 * (level - 1) ** 2, 180 * level ** 2
    return {"level": level, "title": title_for(level), "xp": xp, "floor": floor, "ceil": ceil,
            "progress": round((xp - floor) / (ceil - floor) * 100), "remaining": ceil - xp,
            "next_title": title_for(level + 1)}
