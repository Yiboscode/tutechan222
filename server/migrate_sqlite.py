"""Import an offline SQLite backup into an initialized, empty MySQL database."""

import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
from tempfile import TemporaryDirectory

from . import db


# Parents precede dependants. User-to-user references are restored in a second pass.
TABLES = (
    "settings", "cities", "communities", "merchants", "stores", "users", "sessions",
    "login_attempts", "media", "products", "inventory", "addresses", "cart",
    "orders", "order_rules", "settlements", "ledgers", "refunds", "compensations",
    "withdrawals", "gift_claims", "delivery_events", "followups", "licenses",
    "buyouts", "audit", "idempotency", "outbox", "manual_payments",
    "profitsharing_receivers", "profitsharing_orders", "profitsharing_lines",
    "ticket_redemptions", "qrcode_cache", "wechat_tokens", "paper_ticket_batches",
    "paper_tickets", "integration_attempts", "integration_events", "integration_bindings",
    "tracking_cache", "integration_jobs",
    # 2026-11-27
    "wechat_login_tickets", "ticket_holder_codes", "ticket_redemption_staff", "ticket_voids",
    "bank_cards", "payment_challenges", "payment_trades",
)
OPTIONAL_TABLES = frozenset(TABLES[TABLES.index("profitsharing_receivers"):])
OPTIONAL_COLUMNS = {
    "users": {"must_change_password", "sales_user_id", "sales_bound_at"},
    "addresses": {"coord_system"},
    "stores": {"coord_system", "ticket_code"},
}
USER_REFERENCES = ("referrer_id", "sales_user_id")
GENERATED_COLUMNS = {"users": {"username_fold"}}
MEDIA_ID = re.compile(r"[A-Za-z0-9_-]{1,96}")
BATCH = 1000
UNBALANCED_LEDGER = "SELECT event_key FROM ledgers GROUP BY event_key HAVING SUM(amount_cents) <> 0 LIMIT 1"


class MigrationError(RuntimeError):
    pass


def identifier(value):
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value):
        raise MigrationError("Invalid schema identifier")
    return f"`{value}`"


def source_tables(source):
    integrity = source.execute("PRAGMA integrity_check").fetchall()
    if [row[0] for row in integrity] != ["ok"]:
        raise MigrationError("SQLite backup failed its integrity check")
    if source.execute("PRAGMA foreign_key_check").fetchone() is not None:
        raise MigrationError("SQLite backup has orphaned foreign keys")
    observed = {
        row[0] for row in source.execute("SELECT name FROM sqlite_master WHERE type='table'")
        if not row[0].startswith("sqlite_")
    }
    required = set(TABLES) - OPTIONAL_TABLES
    if unknown := observed - set(TABLES):
        raise MigrationError(f"Unknown SQLite tables: {', '.join(sorted(unknown))}")
    if missing := required - observed:
        raise MigrationError(f"Missing SQLite tables: {', '.join(sorted(missing))}")
    return observed


def check_target(cursor):
    cursor.execute("SELECT @@session.sql_mode, @@session.foreign_key_checks")
    modes, foreign_keys = cursor.fetchone()
    if not {"STRICT_TRANS_TABLES", "STRICT_ALL_TABLES"}.intersection(modes.split(",")) or not foreign_keys:
        raise MigrationError("MySQL must enforce strict SQL mode and foreign keys")
    cursor.execute("SELECT table_name FROM information_schema.tables WHERE table_schema=DATABASE() AND table_type='BASE TABLE'")
    if {row[0] for row in cursor.fetchall()} != set(TABLES) | {"mall_locks"}:
        raise MigrationError("MySQL target must be a dedicated, initialized mall database")
    for table in TABLES:
        if table == "settings":
            continue
        cursor.execute(f"SELECT 1 FROM {identifier(table)} LIMIT 1")
        if cursor.fetchone():
            raise MigrationError(f"MySQL target already contains rows in {table}")
    cursor.execute("SELECT `key`, value FROM settings")
    if {key: json.loads(value) for key, value in cursor.fetchall()} != db.DEFAULTS:
        raise MigrationError("MySQL target settings must match the freshly initialized defaults")


def table_columns(source, cursor, table):
    cursor.execute(f"SHOW COLUMNS FROM {identifier(table)}")
    target_cols = {row[0] for row in cursor.fetchall()} - GENERATED_COLUMNS.get(table, set())
    columns = [row[1] for row in source.execute(f"PRAGMA table_info({identifier(table)})")]
    if set(columns) - target_cols or target_cols - set(columns) - OPTIONAL_COLUMNS.get(table, set()):
        raise MigrationError(f"Schema mismatch between SQLite and MySQL for {table}")
    return columns


def sha256(path):
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").digest()


def copy_media(row, source_root, stage, target_root):
    media_id = row["id"]
    if not isinstance(media_id, str) or not MEDIA_ID.fullmatch(media_id):
        raise MigrationError("SQLite contains an invalid media ID")
    original = source_root / media_id
    copied = stage / media_id
    if original.is_symlink() or not original.is_file() or original.stat().st_size != row["size_bytes"]:
        raise MigrationError(f"Media missing or size mismatch for {media_id}")
    with original.open("rb") as input_file, copied.open("xb") as output_file:
        shutil.copyfileobj(input_file, output_file)
        output_file.flush()
        os.fsync(output_file.fileno())
    if sha256(original) != sha256(copied):
        raise MigrationError(f"Media checksum mismatch for {media_id}")
    return str(target_root / media_id)


def copy_table(source, cursor, table, media):
    columns = table_columns(source, cursor, table)
    quoted = ", ".join(map(identifier, columns))
    placeholders = ", ".join(("%s",) * len(columns))
    statement = f"INSERT INTO {identifier(table)} ({quoted}) VALUES ({placeholders})"
    if table == "settings":
        statement += " AS source_row ON DUPLICATE KEY UPDATE value=source_row.value"
    query = source.execute(f"SELECT {quoted} FROM {identifier(table)}")
    count = 0
    while batch := query.fetchmany(BATCH):
        payload = []
        for row in batch:
            if table == "media":
                path = copy_media(row, *media)
                payload.append(tuple(path if column == "path" else row[column] for column in columns))
            elif table == "users":
                payload.append(tuple(None if column in USER_REFERENCES else row[column] for column in columns))
            else:
                payload.append(tuple(row))
        cursor.executemany(statement, payload)
        count += len(batch)
    if table == "users":
        for reference in set(USER_REFERENCES).intersection(columns):
            quoted_reference = identifier(reference)
            query = source.execute(f"SELECT {quoted_reference}, id FROM users WHERE {quoted_reference} IS NOT NULL")
            while batch := query.fetchmany(BATCH):
                cursor.executemany(f"UPDATE users SET {quoted_reference}=%s WHERE id=%s", list(map(tuple, batch)))
    if table == "settings":
        cursor.execute("SELECT `key`, value FROM settings")
        source_settings = dict(source.execute("SELECT `key`, value FROM settings"))
        try:
            for value in source_settings.values():
                json.loads(value)
        except (TypeError, ValueError):
            raise MigrationError("SQLite settings contain invalid JSON") from None
        target_settings = dict(cursor.fetchall())
        defaults = {key for key in db.DEFAULTS if key not in source_settings}
        if set(target_settings) != defaults | set(source_settings) or any(
            target_settings[key] != value for key, value in source_settings.items()
        ) or any(json.loads(target_settings[key]) != db.DEFAULTS[key] for key in defaults):
            raise MigrationError("MySQL settings differ from the SQLite backup and initialized defaults")
    else:
        cursor.execute(f"SELECT COUNT(*) FROM {identifier(table)}")
        if cursor.fetchone()[0] != count:
            raise MigrationError(f"Row count mismatch for {table}")
    return count


def media_roots(source, source_media, target_media):
    if not source.execute("SELECT 1 FROM media LIMIT 1").fetchone():
        return None, None
    if not source_media or not target_media:
        raise MigrationError("Provide both source and target media directories")
    source_root = Path(source_media).resolve(strict=True)
    target_root = Path(target_media).absolute()
    if not source_root.is_dir() or not target_root.parent.is_dir():
        raise MigrationError("Source media and target parent must be existing directories")
    target_root = target_root.parent.resolve(strict=True) / target_root.name
    if target_root.exists() or target_root.is_symlink() or target_root.is_relative_to(source_root):
        raise MigrationError("Target media must be a new directory outside the source media directory")
    return source_root, target_root


def check_inventory(source, target):
    from pymysql.cursors import SSCursor

    with target.cursor(SSCursor) as cursor:
        for table, statement in (
            ("products", "SELECT id, stock, sales_count FROM products ORDER BY id"),
            ("inventory", "SELECT * FROM inventory ORDER BY id"),
        ):
            source_rows = source.execute(statement)
            cursor.execute(statement)
            while True:
                batch = list(map(tuple, source_rows.fetchmany(BATCH)))
                if batch != list(cursor.fetchmany(BATCH)):
                    raise MigrationError(f"Imported inventory values differ in {table}")
                if not batch:
                    break


def import_data(source, target, cursor, tables, media):
    target.begin()
    published = False
    try:
        cursor.execute("SELECT bucket FROM mall_locks WHERE bucket=0 FOR UPDATE")
        if cursor.fetchone() is None:
            raise MigrationError("Initialize the MySQL target before importing")
        check_target(cursor)
        if source.execute(UNBALANCED_LEDGER).fetchone() is not None:
            raise MigrationError("SQLite source contains an unbalanced ledger event")
        counts = {table: copy_table(source, cursor, table, media) for table in TABLES if table in tables}
        cursor.execute(UNBALANCED_LEDGER)
        if cursor.fetchone() is not None:
            raise MigrationError("Imported MySQL contains an unbalanced ledger event")
        check_inventory(source, target)
        if media:
            _, stage, target_root = media
            if target_root.exists() or target_root.is_symlink():
                raise MigrationError("Target media directory appeared during import")
            stage.rename(target_root)
            published = True
        target.commit()
        return counts
    except Exception:
        try:
            if target.open:
                target.rollback()
        finally:
            if published:
                raise MigrationError("Verify the MySQL commit before retrying. Imported media were published.") from None
        raise


def migrate(sqlite_path, target, source_media=None, target_media=None):
    """Use a raw PyMySQL connection, with the target application and workers stopped."""
    path = Path(sqlite_path).resolve(strict=True)
    if not path.is_file() or any(Path(f"{path}{suffix}").exists() for suffix in ("-wal", "-journal")):
        raise MigrationError("Provide an offline, checkpointed SQLite backup with no WAL or journal")
    with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro&immutable=1", uri=True)) as source, target.cursor() as cursor:
        source.execute("PRAGMA trusted_schema=OFF")
        source.row_factory = sqlite3.Row
        tables = source_tables(source)
        source_root, target_root = media_roots(source, source_media, target_media)
        cursor.execute("SELECT GET_LOCK(CONCAT('mall-import:', DATABASE()), 0)")
        if cursor.fetchone()[0] != 1:
            raise MigrationError("MySQL already has a migration running for this database")
        try:
            if target_root is None:
                return import_data(source, target, cursor, tables, None)
            with TemporaryDirectory(prefix=".mall-migrate-", dir=target_root.parent) as work:
                stage = Path(work) / "media"
                stage.mkdir(mode=0o700)
                return import_data(source, target, cursor, tables, (source_root, stage, target_root))
        finally:
            if target.open:
                cursor.execute("SELECT RELEASE_LOCK(CONCAT('mall-import:', DATABASE()))")


def main():
    from .mysql_db import open_connection

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sqlite", type=Path, required=True, help="offline SQLite backup")
    parser.add_argument("--source-media", type=Path, help="media snapshot directory")
    parser.add_argument("--target-media", type=Path, help="new media directory to publish after import")
    args = parser.parse_args()
    with closing(open_connection().raw) as target:
        counts = migrate(args.sqlite, target, args.source_media, args.target_media)
    print(json.dumps({"imported_rows": counts, "ledger_balance_cents": 0}, ensure_ascii=False))


if __name__ == "__main__":
    main()
