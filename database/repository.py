"""SQLite repository for Dragonborn Control Center."""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from database.migrations import initialize_database
from database.models import RecordRow, SearchQuery
from discovery.models import LoadOrderEntry
from parser.models import NormalizedRecord


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


_ALLOWED_SORT_COLUMNS = {
    "display_name": "r.display_name COLLATE NOCASE",
    "editor_id": "r.editor_id COLLATE NOCASE",
    "category": "r.category COLLATE NOCASE",
    "resolved_form_id": "r.resolved_form_id",
    "record_type": "r.record_type",
    "source_plugin": "r.source_plugin COLLATE NOCASE",
    "damage": "COALESCE(r.damage, -1)",
    "speed": "COALESCE(r.speed, -1)",
    "reach": "COALESCE(r.reach, -1)",
    "crit_damage": "COALESCE(r.crit_damage, -1)",
    "armor_rating": "COALESCE(r.armor_rating, -1)",
    "weight": "COALESCE(r.weight, -1)",
    "value": "COALESCE(r.value, -1)",
    "value_weight": "CASE WHEN COALESCE(r.weight, 0) > 0 THEN COALESCE(r.value, 0) * 1.0 / r.weight ELSE -1 END",
    "spell_cost": "COALESCE(r.spell_cost, -1)",
    "actor_level": "COALESCE(r.actor_level, -1)",
}


class DatabaseRepository:
    """Thread-safe SQLite repository backing search, indexing, history, presets, and scripts."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            initialize_database(self._conn)

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # ------------------------------------------------------------------
    # Meta helpers
    # ------------------------------------------------------------------
    def get_meta(self, key: str, default: str = "") -> str:
        with self._lock:
            row = self._conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
            return str(row["value"]) if row else default

    def set_meta_many(self, items: dict[str, str]) -> None:
        with self._lock:
            self._conn.executemany(
                "INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)",
                list(items.items()),
            )
            self._conn.commit()

    def get_all_meta(self) -> dict[str, str]:
        with self._lock:
            rows = self._conn.execute("SELECT key, value FROM meta").fetchall()
            return {str(r["key"]): str(r["value"]) for r in rows}

    # ------------------------------------------------------------------
    # Plugin & index replacement
    # ------------------------------------------------------------------
    def get_indexed_plugins(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM plugins ORDER BY active DESC, load_order_index ASC, filename COLLATE NOCASE ASC"
            ).fetchall()
            return [dict(r) for r in rows]

    def get_plugin_fingerprints(self) -> dict[str, tuple[int, int, int, str]]:
        """Return {filename_lower: (file_size, mtime_ns, active, parse_status)}."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT filename, file_size, mtime_ns, active, parse_status FROM plugins"
            ).fetchall()
            return {
                str(r["filename"]).lower(): (
                    int(r["file_size"]),
                    int(r["mtime_ns"]),
                    int(r["active"]),
                    str(r["parse_status"]),
                )
                for r in rows
            }

    def get_index_errors(self, limit: int = 200) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM index_errors ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]

    def replace_index(
        self,
        plugin_rows: list[tuple[LoadOrderEntry, str, str, str, str]],
        records: list[NormalizedRecord],
        errors: list[tuple[str, str, str]],
        meta_updates: dict[str, str],
    ) -> None:
        """Atomically replace indexed plugins, records, effects, and index errors.

        Preserves user data tables (favourites, recent_items, history, presets, scripts).
        """
        now = _utc_now_iso()
        with self._lock:
            cur = self._conn.cursor()
            cur.execute("BEGIN")
            try:
                cur.execute("DELETE FROM record_effects")
                cur.execute("DELETE FROM records")
                cur.execute("DELETE FROM plugins")
                cur.execute("DELETE FROM index_errors")

                cur.executemany(
                    """
                    INSERT INTO plugins (
                        filename, path, file_size, mtime_ns, plugin_type,
                        load_order_index, load_order_prefix, active, is_localized,
                        is_light, record_count, masters_json, missing_masters_json,
                        strings_source, backend, last_indexed_at, parse_status, error_message
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            entry.header.filename,
                            str(entry.header.path),
                            entry.header.file_size,
                            entry.header.mtime_ns,
                            entry.header.plugin_type,
                            entry.load_order_index,
                            entry.prefix_display,
                            1 if entry.active else 0,
                            1 if entry.header.is_localized else 0,
                            1 if entry.header.is_light else 0,
                            entry.header.record_count,
                            json.dumps(list(entry.header.masters)),
                            json.dumps(list(entry.missing_masters)),
                            strings_source,
                            backend,
                            now,
                            status,
                            err_msg,
                        )
                        for entry, strings_source, backend, status, err_msg in plugin_rows
                    ],
                )

                effect_batch: list[tuple[int, str, str, float, int, int, int]] = []
                for rec in records:
                    cur.execute(
                        """
                        INSERT INTO records (
                            resolved_form_id, original_form_id, record_type, category,
                            subcategory, display_name, editor_id, source_plugin,
                            winning_plugin, plugin_type, load_order_prefix,
                            load_order_index, resolved, resolution_note, description,
                            damage, armor_rating, weight, value, speed, reach,
                            crit_damage, spell_cost, actor_level, metadata_json
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            rec.resolved_form_id,
                            rec.original_form_id,
                            rec.record_type,
                            rec.category,
                            rec.subcategory,
                            rec.display_name,
                            rec.editor_id,
                            rec.source_plugin,
                            rec.winning_plugin,
                            rec.plugin_type,
                            rec.load_order_prefix,
                            rec.load_order_index,
                            1 if rec.resolved else 0,
                            rec.resolution_note,
                            rec.description,
                            rec.damage,
                            rec.armor_rating,
                            rec.weight,
                            rec.value,
                            rec.speed,
                            rec.reach,
                            rec.crit_damage,
                            rec.spell_cost,
                            rec.actor_level,
                            json.dumps(rec.metadata),
                        ),
                    )
                    rec_id = cur.lastrowid
                    if rec.effects and rec_id is not None:
                        for eff in rec.effects:
                            effect_batch.append(
                                (
                                    int(rec_id),
                                    eff.effect_form_id,
                                    eff.effect_name,
                                    eff.magnitude,
                                    eff.area,
                                    eff.duration,
                                    1 if eff.resolved else 0,
                                )
                            )

                if effect_batch:
                    cur.executemany(
                        """
                        INSERT INTO record_effects (
                            record_id, effect_form_id, effect_name, magnitude, area, duration, resolved
                        ) VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        effect_batch,
                    )

                if errors:
                    cur.executemany(
                        "INSERT INTO index_errors(timestamp, plugin_name, severity, message) VALUES (?, ?, ?, ?)",
                        [(now, pname, sev, msg) for pname, sev, msg in errors],
                    )

                cur.executemany(
                    "INSERT OR REPLACE INTO meta(key, value) VALUES (?, ?)",
                    list(meta_updates.items()),
                )
                cur.execute("COMMIT")
            except Exception:
                cur.execute("ROLLBACK")
                raise

    # ------------------------------------------------------------------
    # Dynamic search
    # ------------------------------------------------------------------
    def _build_where_clause(self, query: SearchQuery) -> tuple[str, list[Any]]:
        clauses: list[str] = []
        params: list[Any] = []

        if query.text.strip():
            like = f"%{query.text.strip()}%"
            clauses.append(
                "(r.display_name LIKE ? OR r.editor_id LIKE ? OR r.resolved_form_id LIKE ? OR r.original_form_id LIKE ?)"
            )
            params.extend([like, like, like, like])

        if query.record_types:
            placeholders = ",".join("?" for _ in query.record_types)
            clauses.append(f"r.record_type IN ({placeholders})")
            params.extend(query.record_types)

        if query.categories:
            placeholders = ",".join("?" for _ in query.categories)
            clauses.append(f"r.category IN ({placeholders})")
            params.extend(query.categories)

        if query.subcategories:
            placeholders = ",".join("?" for _ in query.subcategories)
            clauses.append(f"r.subcategory IN ({placeholders})")
            params.extend(query.subcategories)

        if query.source_plugin.strip():
            clauses.append("(r.source_plugin = ? OR r.winning_plugin = ?)")
            params.extend([query.source_plugin.strip(), query.source_plugin.strip()])

        if query.effect_text.strip():
            elike = f"%{query.effect_text.strip()}%"
            clauses.append(
                "EXISTS (SELECT 1 FROM record_effects e WHERE e.record_id = r.id AND e.effect_name LIKE ?)"
            )
            params.append(elike)

        if query.resolved_only:
            clauses.append("r.resolved = 1")

        if query.favourites_only:
            clauses.append("f.resolved_form_id IS NOT NULL")

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        return where_sql, params

    def search_records(self, query: SearchQuery) -> tuple[list[RecordRow], int]:
        """Run a parameterized SQLite search returning (rows, total_count)."""
        where_sql, params = self._build_where_clause(query)
        sort_col = _ALLOWED_SORT_COLUMNS.get(query.sort_by, _ALLOWED_SORT_COLUMNS["display_name"])
        direction = "DESC" if query.sort_desc else "ASC"

        with self._lock:
            count_sql = f"""
                SELECT COUNT(*)
                FROM records r
                LEFT JOIN favourites f ON r.resolved_form_id != '' AND f.resolved_form_id = r.resolved_form_id
                {where_sql}
            """
            total = int(self._conn.execute(count_sql, params).fetchone()[0])

            data_sql = f"""
                SELECT r.*, CASE WHEN f.resolved_form_id IS NOT NULL THEN 1 ELSE 0 END AS is_fav
                FROM records r
                LEFT JOIN favourites f ON r.resolved_form_id != '' AND f.resolved_form_id = r.resolved_form_id
                {where_sql}
                ORDER BY {sort_col} {direction}, r.display_name COLLATE NOCASE ASC
                LIMIT ? OFFSET ?
            """
            rows = self._conn.execute(data_sql, [*params, query.limit, query.offset]).fetchall()

            record_ids = [int(row["id"]) for row in rows]
            effects_map: dict[int, list[dict[str, Any]]] = {}
            if record_ids:
                placeholders = ",".join("?" for _ in record_ids)
                eff_rows = self._conn.execute(
                    f"SELECT * FROM record_effects WHERE record_id IN ({placeholders}) ORDER BY id ASC",
                    record_ids,
                ).fetchall()
                for er in eff_rows:
                    effects_map.setdefault(int(er["record_id"]), []).append(
                        {
                            "effect_form_id": er["effect_form_id"],
                            "effect_name": er["effect_name"],
                            "magnitude": er["magnitude"],
                            "area": er["area"],
                            "duration": er["duration"],
                            "resolved": bool(er["resolved"]),
                        }
                    )

            hydrated: list[RecordRow] = []
            for r in rows:
                try:
                    meta = json.loads(r["metadata_json"] or "{}")
                except json.JSONDecodeError:
                    meta = {}
                rid = int(r["id"])
                hydrated.append(
                    RecordRow(
                        id=rid,
                        resolved_form_id=r["resolved_form_id"],
                        original_form_id=r["original_form_id"],
                        record_type=r["record_type"],
                        category=r["category"],
                        subcategory=r["subcategory"],
                        display_name=r["display_name"],
                        editor_id=r["editor_id"],
                        source_plugin=r["source_plugin"],
                        winning_plugin=r["winning_plugin"],
                        plugin_type=r["plugin_type"],
                        load_order_prefix=r["load_order_prefix"],
                        load_order_index=int(r["load_order_index"]),
                        resolved=bool(r["resolved"]),
                        resolution_note=r["resolution_note"],
                        description=r["description"],
                        damage=r["damage"],
                        armor_rating=r["armor_rating"],
                        weight=r["weight"],
                        value=r["value"],
                        speed=r["speed"],
                        reach=r["reach"],
                        crit_damage=r["crit_damage"],
                        spell_cost=r["spell_cost"],
                        actor_level=r["actor_level"],
                        metadata=meta,
                        effects=effects_map.get(rid, []),
                        is_favourite=bool(r["is_fav"]),
                    )
                )

            return hydrated, total

    def get_distinct_plugins(self) -> list[str]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT DISTINCT source_plugin FROM records ORDER BY source_plugin COLLATE NOCASE ASC"
            ).fetchall()
            return [str(r[0]) for r in rows if r[0]]

    def get_record_type_counts(self) -> dict[str, int]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT record_type, COUNT(*) AS cnt FROM records GROUP BY record_type ORDER BY cnt DESC"
            ).fetchall()
            return {str(r["record_type"]): int(r["cnt"]) for r in rows}

    def get_alchemy_effects(self) -> list[str]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT DISTINCT e.effect_name
                FROM record_effects e
                JOIN records r ON r.id = e.record_id
                WHERE r.record_type IN ('INGR', 'ALCH') AND e.effect_name != ''
                ORDER BY e.effect_name COLLATE NOCASE ASC
                """
            ).fetchall()
            return [str(r[0]) for r in rows]

    def find_ingredient_combinations(self, effect_name: str, limit: int = 100) -> list[tuple[RecordRow, RecordRow, str]]:
        """Find pairs of indexed INGR records sharing a verified effect name."""
        rows, _ = self.search_records(
            SearchQuery(record_types=["INGR"], effect_text=effect_name, resolved_only=True, limit=200)
        )
        combos: list[tuple[RecordRow, RecordRow, str]] = []
        low = effect_name.strip().lower()
        for i in range(len(rows)):
            eff_i = {e["effect_name"] for e in rows[i].effects if low in e["effect_name"].lower()}
            for j in range(i + 1, len(rows)):
                eff_j = {e["effect_name"] for e in rows[j].effects if low in e["effect_name"].lower()}
                shared = sorted(eff_i & eff_j)
                if shared:
                    combos.append((rows[i], rows[j], ", ".join(shared)))
                    if len(combos) >= limit:
                        return combos
        return combos

    def get_armour_sets(self) -> dict[str, list[RecordRow]]:
        """Group discovered armour records dynamically into sets by common prefix tokens."""
        rows, _ = self.search_records(
            SearchQuery(record_types=["ARMO"], resolved_only=True, limit=5000, sort_by="display_name")
        )
        slot_suffixes = {
            "helmet", "helm", "hood", "cowl",
            "cuirass", "armor", "armour", "plate", "mail", "robes", "robe", "clothes", "tunic", "brigandine",
            "gauntlets", "gloves", "bracers", "vambraces",
            "boots", "greaves", "shoes",
            "shield",
        }
        grouped: dict[str, list[RecordRow]] = {}
        for row in rows:
            if row.category not in {"helmet", "cuirass", "gauntlets", "boots", "shield"}:
                continue
            words = row.display_name.split()
            if len(words) < 2:
                continue
            # Strip trailing slot token to obtain the dynamic set prefix (e.g., "Daedric Helmet" -> "Daedric").
            last = words[-1].lower().strip("(),")
            if last in slot_suffixes:
                prefix = " ".join(words[:-1]).strip()
                if prefix:
                    grouped.setdefault(prefix, []).append(row)

        # Keep genuine multi-piece sets (at least 2 distinct pieces discovered).
        return {
            name: sorted(pieces, key=lambda p: p.category)
            for name, pieces in sorted(grouped.items(), key=lambda kv: kv[0].lower())
            if len({p.category for p in pieces}) >= 2
        }

    # ------------------------------------------------------------------
    # Favourites & recently used items
    # ------------------------------------------------------------------
    def toggle_favourite(self, record: RecordRow) -> bool:
        if not record.resolved_form_id:
            return False
        with self._lock:
            existing = self._conn.execute(
                "SELECT 1 FROM favourites WHERE resolved_form_id = ?",
                (record.resolved_form_id,),
            ).fetchone()
            if existing:
                self._conn.execute(
                    "DELETE FROM favourites WHERE resolved_form_id = ?",
                    (record.resolved_form_id,),
                )
                self._conn.commit()
                return False
            self._conn.execute(
                """
                INSERT INTO favourites(resolved_form_id, display_name, record_type, category, added_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (record.resolved_form_id, record.display_name, record.record_type, record.category, _utc_now_iso()),
            )
            self._conn.commit()
            return True

    def record_recent_item(self, form_id: str, display_name: str, record_type: str, category: str) -> None:
        if not form_id:
            return
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO recent_items(resolved_form_id, display_name, record_type, category, last_used_at, use_count)
                VALUES (?, ?, ?, ?, ?, 1)
                ON CONFLICT(resolved_form_id) DO UPDATE SET
                    last_used_at = excluded.last_used_at,
                    use_count = use_count + 1
                """,
                (form_id, display_name, record_type, category, _utc_now_iso()),
            )
            self._conn.commit()

    def get_recent_items(self, limit: int = 25) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM recent_items ORDER BY last_used_at DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]

    # ------------------------------------------------------------------
    # Execution history
    # ------------------------------------------------------------------
    def add_history(
        self,
        command_text: str,
        command_type: str,
        category: str,
        status: str,
        item_name: str = "",
        resolved_form_id: str = "",
        quantity: int | None = None,
        target_game: str = "Skyrim AE",
        target_window: str = "",
        dry_run: bool = False,
        error_message: str = "",
    ) -> int:
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO execution_history (
                    timestamp, command_text, command_type, category, item_name,
                    resolved_form_id, quantity, target_game, target_window,
                    status, dry_run, error_message
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    _utc_now_iso(),
                    command_text,
                    command_type,
                    category,
                    item_name,
                    resolved_form_id,
                    quantity,
                    target_game,
                    target_window,
                    status,
                    1 if dry_run else 0,
                    error_message,
                ),
            )
            self._conn.commit()
            return int(cur.lastrowid or 0)

    def get_history(self, search: str = "", status: str = "", limit: int = 500) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if search.strip():
            like = f"%{search.strip()}%"
            clauses.append("(command_text LIKE ? OR item_name LIKE ? OR category LIKE ? OR resolved_form_id LIKE ?)")
            params.extend([like, like, like, like])
        if status.strip() and status != "All":
            clauses.append("status = ?")
            params.append(status.strip())
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._lock:
            rows = self._conn.execute(
                f"SELECT * FROM execution_history {where_sql} ORDER BY id DESC LIMIT ?",
                [*params, limit],
            ).fetchall()
            return [dict(r) for r in rows]

    def get_last_history(self) -> dict[str, Any] | None:
        rows = self.get_history(limit=1)
        return rows[0] if rows else None

    def clear_history(self) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM execution_history")
            self._conn.commit()

    # ------------------------------------------------------------------
    # Favourite commands
    # ------------------------------------------------------------------
    def add_favourite_command(self, label: str, command_text: str, category: str = "general") -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO favourite_commands(label, command_text, category, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (label, command_text, category, _utc_now_iso()),
            )
            self._conn.commit()

    def get_favourite_commands(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM favourite_commands ORDER BY label COLLATE NOCASE ASC"
            ).fetchall()
            return [dict(r) for r in rows]

    def delete_favourite_command(self, cmd_id: int) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM favourite_commands WHERE id = ?", (cmd_id,))
            self._conn.commit()

    # ------------------------------------------------------------------
    # Presets
    # ------------------------------------------------------------------
    def save_preset(self, name: str, payload: dict[str, Any], description: str = "", category: str = "character") -> None:
        now = _utc_now_iso()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO presets(name, description, category, payload_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(name) DO UPDATE SET
                    description = excluded.description,
                    category = excluded.category,
                    payload_json = excluded.payload_json,
                    updated_at = excluded.updated_at
                """,
                (name, description, category, json.dumps(payload), now, now),
            )
            self._conn.commit()

    def get_presets(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM presets ORDER BY name COLLATE NOCASE ASC").fetchall()
            result = []
            for r in rows:
                d = dict(r)
                try:
                    d["payload"] = json.loads(d["payload_json"])
                except json.JSONDecodeError:
                    d["payload"] = {}
                result.append(d)
            return result

    def delete_preset(self, name: str) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM presets WHERE name = ?", (name,))
            self._conn.commit()

    # ------------------------------------------------------------------
    # Custom scripts
    # ------------------------------------------------------------------
    def save_script(self, name: str, content: str) -> None:
        now = _utc_now_iso()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO custom_scripts(name, content, created_at, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(name) DO UPDATE SET
                    content = excluded.content,
                    updated_at = excluded.updated_at
                """,
                (name, content, now, now),
            )
            self._conn.commit()

    def get_scripts(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM custom_scripts ORDER BY updated_at DESC, name COLLATE NOCASE ASC"
            ).fetchall()
            return [dict(r) for r in rows]

    def delete_script(self, name: str) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM custom_scripts WHERE name = ?", (name,))
            self._conn.commit()
