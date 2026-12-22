"""SQLite schema creation and versioned migrations."""

from __future__ import annotations

import sqlite3

CURRENT_SCHEMA_VERSION = 1

SCHEMA_V1 = """
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS plugins (
    filename TEXT PRIMARY KEY,
    path TEXT NOT NULL,
    file_size INTEGER NOT NULL,
    mtime_ns INTEGER NOT NULL,
    plugin_type TEXT NOT NULL,
    load_order_index INTEGER NOT NULL,
    load_order_prefix TEXT NOT NULL,
    active INTEGER NOT NULL,
    is_localized INTEGER NOT NULL,
    is_light INTEGER NOT NULL,
    record_count INTEGER NOT NULL,
    masters_json TEXT NOT NULL,
    missing_masters_json TEXT NOT NULL,
    strings_source TEXT NOT NULL DEFAULT '',
    backend TEXT NOT NULL DEFAULT '',
    last_indexed_at TEXT NOT NULL,
    parse_status TEXT NOT NULL,
    error_message TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    resolved_form_id TEXT NOT NULL,
    original_form_id TEXT NOT NULL,
    record_type TEXT NOT NULL,
    category TEXT NOT NULL,
    subcategory TEXT NOT NULL DEFAULT '',
    display_name TEXT NOT NULL,
    editor_id TEXT NOT NULL DEFAULT '',
    source_plugin TEXT NOT NULL,
    winning_plugin TEXT NOT NULL,
    plugin_type TEXT NOT NULL,
    load_order_prefix TEXT NOT NULL,
    load_order_index INTEGER NOT NULL,
    resolved INTEGER NOT NULL,
    resolution_note TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    damage REAL,
    armor_rating REAL,
    weight REAL,
    value INTEGER,
    speed REAL,
    reach REAL,
    crit_damage INTEGER,
    spell_cost INTEGER,
    actor_level INTEGER,
    metadata_json TEXT NOT NULL DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS idx_records_name ON records(display_name COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_records_edid ON records(editor_id COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_records_fid ON records(resolved_form_id);
CREATE INDEX IF NOT EXISTS idx_records_type_cat ON records(record_type, category);
CREATE INDEX IF NOT EXISTS idx_records_plugin ON records(source_plugin COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_records_winning ON records(winning_plugin COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_records_resolved ON records(resolved);

CREATE TABLE IF NOT EXISTS record_effects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    record_id INTEGER NOT NULL,
    effect_form_id TEXT NOT NULL,
    effect_name TEXT NOT NULL,
    magnitude REAL NOT NULL,
    area INTEGER NOT NULL,
    duration INTEGER NOT NULL,
    resolved INTEGER NOT NULL,
    FOREIGN KEY(record_id) REFERENCES records(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_effects_record ON record_effects(record_id);
CREATE INDEX IF NOT EXISTS idx_effects_name ON record_effects(effect_name COLLATE NOCASE);

CREATE TABLE IF NOT EXISTS favourites (
    resolved_form_id TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    record_type TEXT NOT NULL,
    category TEXT NOT NULL,
    added_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS recent_items (
    resolved_form_id TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    record_type TEXT NOT NULL,
    category TEXT NOT NULL,
    last_used_at TEXT NOT NULL,
    use_count INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS execution_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    command_text TEXT NOT NULL,
    command_type TEXT NOT NULL,
    category TEXT NOT NULL,
    item_name TEXT NOT NULL DEFAULT '',
    resolved_form_id TEXT NOT NULL DEFAULT '',
    quantity INTEGER,
    target_game TEXT NOT NULL DEFAULT '',
    target_window TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL,
    dry_run INTEGER NOT NULL DEFAULT 0,
    error_message TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_history_time ON execution_history(timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_history_status ON execution_history(status);

CREATE TABLE IF NOT EXISTS presets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL DEFAULT 'character',
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS custom_scripts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE NOT NULL,
    content TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS favourite_commands (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    label TEXT NOT NULL,
    command_text TEXT UNIQUE NOT NULL,
    category TEXT NOT NULL DEFAULT 'general',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS index_errors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    plugin_name TEXT NOT NULL,
    severity TEXT NOT NULL,
    message TEXT NOT NULL
);
"""


def get_schema_version(conn: sqlite3.Connection) -> int:
    try:
        row = conn.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()
        return int(row[0]) if row else 0
    except sqlite3.OperationalError:
        return 0


def initialize_database(conn: sqlite3.Connection) -> int:
    """Apply pragmas and run pending schema migrations."""
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA synchronous = NORMAL;")

    version = get_schema_version(conn)
    if version < 1:
        conn.executescript(SCHEMA_V1)
        conn.execute(
            "INSERT OR REPLACE INTO meta(key, value) VALUES ('schema_version', ?)",
            (str(CURRENT_SCHEMA_VERSION),),
        )
        conn.commit()
        return CURRENT_SCHEMA_VERSION

    return version
