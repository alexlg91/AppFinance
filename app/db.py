"""Accès SQLite : schéma v2 (multi-utilisateurs), mise à niveau depuis la v1, initialisation."""
import logging
import sqlite3
from pathlib import Path

from . import constants as C

log = logging.getLogger("banque.db")

SCHEMA_VERSION = 2

T_META = """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
)"""

# Identifiant insensible à la casse (ASCII). password_hash = SHA-256 hexadécimal (compatible avec l'ancien JSON).
T_USERS = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL DEFAULT '',
    is_admin      INTEGER NOT NULL DEFAULT 0,
    created_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
)"""

# Toutes les données métier appartiennent à un utilisateur (isolation stricte, suppression en cascade).
T_ACCOUNTS = """
CREATE TABLE IF NOT EXISTS accounts (
    user_id       INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name          TEXT NOT NULL,
    position      INTEGER NOT NULL,
    initial_cents INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, name)
)"""

T_CATEGORIES = """
CREATE TABLE IF NOT EXISTS categories (
    user_id  INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name     TEXT NOT NULL,
    position INTEGER NOT NULL,
    color    TEXT NOT NULL,
    system   INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (user_id, name)
)"""

# AUTOINCREMENT : un ID supprimé n'est jamais réattribué.
T_TRANSACTIONS = """
CREATE TABLE IF NOT EXISTS transactions (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id        INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    date           TEXT NOT NULL,                 -- ISO 8601 : AAAA-MM-JJ
    type           TEXT NOT NULL CHECK (type IN ('Entrée', 'Sortie', 'Transfert')),
    account        TEXT NOT NULL,
    target_account TEXT,
    category       TEXT NOT NULL,
    name           TEXT NOT NULL DEFAULT '',
    amount_cents   INTEGER NOT NULL
)"""

# Seul le hash SHA-256 du jeton est stocké : une fuite de la base ne donne pas de session valide.
T_SESSIONS = """
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at INTEGER NOT NULL
)"""

INDEXES = [
    "CREATE INDEX IF NOT EXISTS idx_tx_user_date    ON transactions(user_id, date)",
    "CREATE INDEX IF NOT EXISTS idx_tx_user_account ON transactions(user_id, type, account)",
    "CREATE INDEX IF NOT EXISTS idx_tx_user_target  ON transactions(user_id, type, target_account)",
    "CREATE INDEX IF NOT EXISTS idx_sessions_user   ON sessions(user_id)",
]

TABLES = [T_META, T_USERS, T_ACCOUNTS, T_CATEGORIES, T_TRANSACTIONS, T_SESSIONS]
SYSTEM_CATEGORY_POSITION = 10_000


def connect(path) -> sqlite3.Connection:
    """Ouvre une connexion (1 par requête). WAL = lectures non bloquées par les écritures."""
    conn = sqlite3.connect(str(path), timeout=10, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn


def get_meta(conn: sqlite3.Connection, key: str, default=None):
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def set_meta(conn: sqlite3.Connection, key: str, value) -> None:
    conn.execute(
        "INSERT INTO meta(key, value) VALUES(?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, str(value)),
    )


# ------------------------------------------------------------------ utilisateurs & valeurs par défaut
def create_user_row(conn: sqlite3.Connection, username: str, password_hash: str = "",
                    is_admin: bool = False) -> int:
    return conn.execute(
        "INSERT INTO users(username, password_hash, is_admin) VALUES(?, ?, ?)",
        (username, password_hash, 1 if is_admin else 0)).lastrowid


def seed_user_defaults(conn: sqlite3.Connection, uid: int) -> None:
    """Comptes et catégories par défaut d'un NOUVEL utilisateur (mêmes que l'ancienne appli)."""
    conn.executemany(
        "INSERT INTO accounts(user_id, name, position, initial_cents) VALUES(?, ?, ?, 0)",
        [(uid, n, i) for i, n in enumerate(C.DEFAULT_ACCOUNTS)],
    )
    conn.executemany(
        "INSERT INTO categories(user_id, name, position, color, system) VALUES(?, ?, ?, ?, 0)",
        [(uid, n, i, C.DEFAULT_CATEGORY_COLORS.get(n, C.FALLBACK_COLOR))
         for i, n in enumerate(C.DEFAULT_CATEGORIES)],
    )


def ensure_system_categories(conn: sqlite3.Connection) -> None:
    """« Virement interne » existe pour chaque utilisateur (imposée aux transferts, non supprimable)."""
    conn.execute(
        "INSERT OR IGNORE INTO categories(user_id, name, position, color, system) "
        "SELECT id, ?, ?, ?, 1 FROM users",
        (C.INTERNAL_CATEGORY, SYSTEM_CATEGORY_POSITION, C.DEFAULT_CATEGORY_COLORS[C.INTERNAL_CATEGORY]),
    )


# ------------------------------------------------------------------ schéma & mise à niveau
def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
                        (name,)).fetchone() is not None


def _upgrade_v1_to_v2(conn: sqlite3.Connection, backup_dir: Path | None) -> None:
    """v1 (un seul utilisateur implicite) -> v2 : toutes les données passent à l'utilisateur « Admin ».

    - copie de sauvegarde `banque.v1.bak.db` AVANT toute modification ;
    - transaction unique : en cas d'erreur, rollback complet et l'application refuse de démarrer ;
    - IDs de transactions, ordre des comptes/catégories et mot de passe conservés ; les sessions v1 sont abandonnées.
    """
    log.warning("Mise à niveau de la base v1 -> v2 (multi-utilisateurs)…")
    if backup_dir is not None:
        backup = sqlite3.connect(str(Path(backup_dir) / "banque.v1.bak.db"))
        try:
            conn.backup(backup)
        finally:
            backup.close()

    protected = get_meta(conn, "password_enabled") == "1"
    old_hash = (get_meta(conn, "app_password", "") or "") if protected else ""
    row = conn.execute("SELECT seq FROM sqlite_sequence WHERE name = 'transactions'").fetchone()
    old_seq = row["seq"] if row else 0
    conn.commit()

    try:
        conn.execute("BEGIN")
        for table in ("accounts", "categories", "transactions", "sessions"):
            conn.execute(f"ALTER TABLE {table} RENAME TO {table}_v1")
        for ddl in TABLES:
            conn.execute(ddl)
        uid = create_user_row(conn, C.DEFAULT_ADMIN_USERNAME, old_hash, is_admin=True)
        conn.execute("INSERT INTO accounts(user_id, name, position, initial_cents) "
                     "SELECT ?, name, position, initial_cents FROM accounts_v1", (uid,))
        conn.execute("INSERT INTO categories(user_id, name, position, color, system) "
                     "SELECT ?, name, position, color, system FROM categories_v1", (uid,))
        conn.execute("INSERT INTO transactions(id, user_id, date, type, account, target_account, category, name, amount_cents) "
                     "SELECT id, ?, date, type, account, target_account, category, name, amount_cents FROM transactions_v1", (uid,))
        conn.execute("UPDATE sqlite_sequence SET seq = MAX(seq, ?) WHERE name = 'transactions'", (old_seq,))
        for table in ("accounts", "categories", "transactions", "sessions"):
            conn.execute(f"DROP TABLE {table}_v1")        # supprime aussi les anciens index
        conn.execute("DELETE FROM meta WHERE key IN ('password_enabled', 'app_password')")
        for index in INDEXES:
            conn.execute(index)
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    log.warning("Mise à niveau terminée : vos données appartiennent à l'utilisateur « %s ».", C.DEFAULT_ADMIN_USERNAME)


def bootstrap_database(conn: sqlite3.Connection, legacy_json: Path | None = None,
                       backup_dir: Path | None = None) -> None:
    """Crée / met à niveau le schéma et, au tout premier démarrage uniquement, importe `banque_data.json`.

    - Le JSON n'est JAMAIS modifié ni supprimé (rollback possible vers Streamlit).
    - Import atomique : en cas d'erreur, rien n'est écrit et l'application refuse de démarrer
      avec un message explicite (mieux que démarrer vide et laisser croire que les données ont disparu).
    """
    from . import migration  # import local : évite l'import circulaire

    version = conn.execute("PRAGMA user_version").fetchone()[0]
    if version < SCHEMA_VERSION:
        if _table_exists(conn, "transactions"):          # base créée par la v1 de l'application
            _upgrade_v1_to_v2(conn, backup_dir)
        else:                                            # base neuve
            with conn:
                for statement in (*TABLES, *INDEXES):
                    conn.execute(statement)
                conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    if get_meta(conn, "initialized") != "1":
        with conn:  # transaction unique
            if legacy_json is not None and Path(legacy_json).is_file():
                stats = migration.import_legacy_json(conn, legacy_json)
                log.info("Migration de %s terminée : %s", legacy_json, stats)
            else:
                uid = create_user_row(conn, C.DEFAULT_ADMIN_USERNAME, "", is_admin=True)
                seed_user_defaults(conn, uid)
                log.info("Base initialisée (utilisateur « %s », valeurs par défaut).", C.DEFAULT_ADMIN_USERNAME)
            set_meta(conn, "initialized", "1")

    with conn:
        ensure_system_categories(conn)
