"""Achievement definitions, progress calculation and unlocking."""

ACHIEVEMENTS = [
    {"id": "word_explorer", "name": "Word Explorer", "icon": "compass", "tone": "green",
     "desc": "Discover 50 hidden words across any difficulty level.",
     "stat": "words_found", "target": 50},
    {"id": "speed_master", "name": "Speed Master", "icon": "gauge", "tone": "purple",
     "desc": "Complete a Medium or Hard puzzle in under 2 minutes.",
     "stat": "speed_wins", "target": 1},
    {"id": "perfect_round", "name": "Perfect Round", "icon": "badge-check", "tone": "amber",
     "desc": "Find every word in a round without using any hints.",
     "stat": "perfect_rounds", "target": 1},
    {"id": "word_streak", "name": "Word Streak", "icon": "flame", "tone": "purple",
     "desc": "Submit 5 consecutive correct words without an error.",
     "stat": "best_streak", "target": 5},
    {"id": "vocabulary_champion", "name": "Vocabulary Champion", "icon": "medal", "tone": "purple",
     "desc": "Reach a cumulative total score of 30,000 points.",
     "stat": "total_score", "target": 30000},
    {"id": "level_master", "name": "Level Master", "icon": "flag", "tone": "purple",
     "desc": "Win 10 rounds on Hard (10 × 10) difficulty.",
     "stat": "hard_wins", "target": 10},
]
BY_ID = {a["id"]: a for a in ACHIEVEMENTS}

PLAYED = "status IN ('completed', 'timeout')"


def compute_stats(db, user_id):
    row = db.execute(
        f"""SELECT COUNT(*)                                   AS games_played,
                   COALESCE(SUM(score), 0)                    AS total_score,
                   COALESCE(MAX(score), 0)                    AS best_score,
                   COALESCE(SUM(words_found), 0)              AS words_found,
                   COALESCE(MAX(best_streak), 0)              AS best_streak,
                   COALESCE(SUM(status = 'completed' AND difficulty = 'hard'), 0) AS hard_wins,
                   COALESCE(SUM(status = 'completed' AND difficulty IN ('medium', 'hard')
                                AND time_taken < 120), 0)     AS speed_wins,
                   COALESCE(SUM(status = 'completed' AND hints_used = 0), 0)      AS perfect_rounds
              FROM games WHERE user_id = ? AND {PLAYED}""",
        (user_id,),
    ).fetchone()
    return dict(row)


def get_all(db, user_id, stats=None):
    """Every achievement with the player's progress and unlock state."""
    stats = stats or compute_stats(db, user_id)
    unlocked = {r["achievement_id"]: r["unlocked_at"] for r in db.execute(
        "SELECT achievement_id, unlocked_at FROM user_achievements WHERE user_id = ?", (user_id,))}
    out = []
    for a in ACHIEVEMENTS:
        current = min(stats[a["stat"]], a["target"])
        is_unlocked = a["id"] in unlocked
        if is_unlocked:
            current = a["target"]
        out.append({**a, "current": current, "unlocked": is_unlocked,
                    "unlocked_at": unlocked.get(a["id"]),
                    "percent": round(current / a["target"] * 100)})
    return out


def unlock_new(db, user_id, game_id):
    """Unlock anything newly earned; returns the list of newly unlocked definitions."""
    stats = compute_stats(db, user_id)
    have = {r["achievement_id"] for r in db.execute(
        "SELECT achievement_id FROM user_achievements WHERE user_id = ?", (user_id,))}
    new = []
    for a in ACHIEVEMENTS:
        if a["id"] not in have and stats[a["stat"]] >= a["target"]:
            db.execute("INSERT INTO user_achievements (user_id, achievement_id, game_id) "
                       "VALUES (?, ?, ?)", (user_id, a["id"], game_id))
            new.append(a)
    return new
