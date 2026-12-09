-- Find A Word database schema (SQLite). Safe to run repeatedly.

CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name     TEXT    NOT NULL,
    username      TEXT    NOT NULL,
    email         TEXT    NOT NULL,
    password_hash TEXT    NOT NULL,
    theme         TEXT    NOT NULL DEFAULT 'light',      -- light | dark
    sound_effects INTEGER NOT NULL DEFAULT 1,
    notify_daily  INTEGER NOT NULL DEFAULT 1,
    notify_rank   INTEGER NOT NULL DEFAULT 0,
    created_at    TEXT    NOT NULL DEFAULT (datetime('now'))
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_users_username ON users (username COLLATE NOCASE);
CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email    ON users (email COLLATE NOCASE);

CREATE TABLE IF NOT EXISTS games (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id             INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    difficulty          TEXT    NOT NULL,                -- easy | medium | hard
    grid                TEXT    NOT NULL,                -- row-major letters, grid_size x grid_size
    status              TEXT    NOT NULL DEFAULT 'active', -- active | completed | timeout | abandoned
    words_total         INTEGER NOT NULL,
    words_found         INTEGER NOT NULL DEFAULT 0,
    word_points         INTEGER NOT NULL DEFAULT 0,
    time_bonus          INTEGER NOT NULL DEFAULT 0,
    score               INTEGER NOT NULL DEFAULT 0,
    hints_used          INTEGER NOT NULL DEFAULT 0,
    correct_submissions INTEGER NOT NULL DEFAULT 0,
    wrong_submissions   INTEGER NOT NULL DEFAULT 0,
    streak              INTEGER NOT NULL DEFAULT 0,
    best_streak         INTEGER NOT NULL DEFAULT 0,
    started_at          REAL    NOT NULL,                -- unix time
    paused_at           REAL,                            -- set while the game is paused
    paused_total        REAL    NOT NULL DEFAULT 0,      -- seconds spent paused
    time_taken          REAL,                            -- seconds, set when the game ends
    created_at          TEXT    NOT NULL DEFAULT (datetime('now')),
    finished_at         TEXT
);
CREATE INDEX IF NOT EXISTS idx_games_user  ON games (user_id, status);
CREATE INDEX IF NOT EXISTS idx_games_board ON games (status, finished_at);

CREATE TABLE IF NOT EXISTS game_words (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id     INTEGER NOT NULL REFERENCES games (id) ON DELETE CASCADE,
    word        TEXT    NOT NULL,
    start_row   INTEGER NOT NULL,
    start_col   INTEGER NOT NULL,
    dir_row     INTEGER NOT NULL,
    dir_col     INTEGER NOT NULL,
    found       INTEGER NOT NULL DEFAULT 0,
    found_cells TEXT                                     -- JSON [[r, c], ...] once found
);
CREATE INDEX IF NOT EXISTS idx_game_words_game ON game_words (game_id);

CREATE TABLE IF NOT EXISTS user_achievements (
    user_id        INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    achievement_id TEXT    NOT NULL,
    game_id        INTEGER REFERENCES games (id) ON DELETE SET NULL,
    unlocked_at    TEXT    NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (user_id, achievement_id)
);
