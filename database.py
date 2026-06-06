import os
import sqlite3
import json
from pathlib import Path
from crypto import encrypt_value, decrypt_value, mask_key

DATA_DIR = Path(os.environ.get("CODE_PILOT_DATA", str(Path(__file__).parent)))
DB_PATH = DATA_DIR / "rotator.db"


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    conn = get_db()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS configs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            provider TEXT NOT NULL,
            base_url TEXT NOT NULL,
            api_key_encrypted TEXT DEFAULT '',
            model TEXT DEFAULT '',
            extra_env TEXT DEFAULT '{}',
            is_active INTEGER DEFAULT 0,
            is_default INTEGER DEFAULT 0,
            created_at TEXT DEFAULT (datetime('now')),
            updated_at TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS settings_backup (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            config_id INTEGER,
            settings_json TEXT NOT NULL,
            backed_up_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY (config_id) REFERENCES configs(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS provider_keys (
            provider TEXT PRIMARY KEY,
            api_key_encrypted TEXT DEFAULT '',
            updated_at TEXT DEFAULT (datetime('now'))
        );
    """)
    conn.commit()
    conn.close()


def _row_to_dict(row, include_key=False):
    d = dict(row)
    ciphertext = d.get("api_key_encrypted", "")
    try:
        decrypted = decrypt_value(ciphertext)
    except Exception:
        decrypted = ""
        if ciphertext:
            d["_crypto_error"] = True
    if include_key:
        d["api_key"] = decrypted
    if ciphertext and not decrypted:
        d["api_key_masked"] = "[decryption failed]"
    else:
        d["api_key_masked"] = mask_key(decrypted)
    d.pop("api_key_encrypted", None)
    try:
        d["extra_env"] = json.loads(d.get("extra_env", "{}"))
    except (json.JSONDecodeError, ValueError):
        d["extra_env"] = {}
    return d


def list_configs():
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM configs ORDER BY is_default DESC, is_active DESC, name"
    ).fetchall()
    conn.close()
    return [_row_to_dict(r) for r in rows]


def get_config(config_id, include_key=False):
    conn = get_db()
    row = conn.execute("SELECT * FROM configs WHERE id = ?", (config_id,)).fetchone()
    conn.close()
    if not row:
        return None
    return _row_to_dict(row, include_key=include_key)


def get_active_config(include_key=False):
    conn = get_db()
    row = conn.execute("SELECT * FROM configs WHERE is_active = 1").fetchone()
    conn.close()
    if not row:
        return None
    return _row_to_dict(row, include_key=include_key)


def save_config(name, provider, base_url, api_key, model, extra_env=None, is_default=False):
    encrypted_key = encrypt_value(api_key) if api_key else ""
    extra_env_json = json.dumps(extra_env or {})
    conn = get_db()
    try:
        cur = conn.execute(
            """INSERT INTO configs (name, provider, base_url, api_key_encrypted, model, extra_env, is_default)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (name, provider, base_url, encrypted_key, model, extra_env_json, int(is_default)),
        )
        conn.commit()
        config_id = cur.lastrowid
    finally:
        conn.close()
    return config_id


def update_config(config_id, name, provider, base_url, api_key, model, extra_env=None):
    encrypted_key = encrypt_value(api_key) if api_key else ""
    extra_env_json = json.dumps(extra_env or {})
    conn = get_db()
    try:
        conn.execute(
            """UPDATE configs
               SET name=?, provider=?, base_url=?, api_key_encrypted=?, model=?,
                   extra_env=?, updated_at=datetime('now')
               WHERE id=?""",
            (name, provider, base_url, encrypted_key, model, extra_env_json, config_id),
        )
        conn.commit()
    finally:
        conn.close()


def activate_config(config_id):
    conn = get_db()
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("UPDATE configs SET is_active = 0")
        conn.execute("UPDATE configs SET is_active = 1 WHERE id = ?", (config_id,))
        conn.commit()
    finally:
        conn.close()


def deactivate_all():
    conn = get_db()
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("UPDATE configs SET is_active = 0")
        conn.commit()
    finally:
        conn.close()


def delete_config(config_id):
    conn = get_db()
    try:
        row = conn.execute("SELECT is_default FROM configs WHERE id = ?", (config_id,)).fetchone()
        if not row:
            return False
        if row["is_default"]:
            return False
        conn.execute("DELETE FROM configs WHERE id = ?", (config_id,))
        conn.commit()
    finally:
        conn.close()
    return True


def save_backup(settings_json, config_id=None):
    conn = get_db()
    try:
        conn.execute(
            "INSERT INTO settings_backup (config_id, settings_json) VALUES (?, ?)",
            (config_id, json.dumps(settings_json)),
        )
        conn.commit()
    finally:
        conn.close()


def get_latest_backup():
    conn = get_db()
    row = conn.execute(
        "SELECT * FROM settings_backup ORDER BY backed_up_at DESC LIMIT 1"
    ).fetchone()
    conn.close()
    if row:
        try:
            settings = json.loads(row["settings_json"])
        except (json.JSONDecodeError, ValueError):
            settings = {}
        return {**dict(row), "settings_json": settings}
    return None


def save_provider_key(provider, api_key):
    encrypted = encrypt_value(api_key) if api_key else ""
    conn = get_db()
    try:
        conn.execute(
            """INSERT INTO provider_keys (provider, api_key_encrypted)
               VALUES (?, ?)
               ON CONFLICT(provider) DO UPDATE
               SET api_key_encrypted=excluded.api_key_encrypted, updated_at=datetime('now')""",
            (provider, encrypted),
        )
        conn.commit()
    finally:
        conn.close()


def get_provider_key(provider):
    conn = get_db()
    row = conn.execute(
        "SELECT api_key_encrypted FROM provider_keys WHERE provider = ?", (provider,)
    ).fetchone()
    conn.close()
    if row and row["api_key_encrypted"]:
        try:
            return decrypt_value(row["api_key_encrypted"])
        except Exception:
            return ""
    return ""


def list_provider_keys():
    conn = get_db()
    rows = conn.execute("SELECT provider, api_key_encrypted, updated_at FROM provider_keys ORDER BY provider").fetchall()
    conn.close()
    results = []
    for r in rows:
        try:
            key_plain = decrypt_value(r["api_key_encrypted"]) if r["api_key_encrypted"] else ""
        except Exception:
            key_plain = ""
        results.append({
            "provider": r["provider"],
            "api_key_masked": mask_key(key_plain),
            "has_key": bool(key_plain),
            "updated_at": r["updated_at"],
        })
    return results


def delete_provider_key(provider):
    conn = get_db()
    try:
        conn.execute("DELETE FROM provider_keys WHERE provider = ?", (provider,))
        conn.commit()
    finally:
        conn.close()


def get_history(limit=20):
    conn = get_db()
    rows = conn.execute(
        """SELECT b.id, b.backed_up_at, b.config_id, c.name as config_name, c.provider
           FROM settings_backup b
           LEFT JOIN configs c ON b.config_id = c.id
           ORDER BY b.backed_up_at DESC
           LIMIT ?""",
        (limit,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]
