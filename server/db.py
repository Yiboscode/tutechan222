"""MySQL persistence, with a SQLite reference backend for migration and regressions."""
from contextlib import contextmanager
import hashlib
import json
import re
import os
from pathlib import Path
import sqlite3
import threading
import time
import uuid

import pymysql

from . import mysql_db

_local = threading.local()


def uid(prefix=""):
    return prefix + uuid.uuid4().hex


def now():
    return int(time.time())


def db_path():
    return Path(os.environ.get("MALL_DB", str(Path(__file__).resolve().parent.parent / "runtime" / "mall.sqlite3")))


def sqlite_synchronous():
    level = os.environ.get("MALL_SQLITE_SYNCHRONOUS", "FULL").strip().upper()
    return level if level in ("FULL", "NORMAL", "EXTRA") else "FULL"


def _open(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=30, isolation_level=None, check_same_thread=True)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=30000")
    # WAL keeps readers lock-free. R2-004: payments, settlements and manual
    # payouts are acknowledged to WeChat / operators right after commit, so the
    # default is synchronous=FULL (a committed money record survives power loss).
    # MALL_SQLITE_SYNCHRONOUS=NORMAL restores the higher-throughput setting
    # where losing the last commits on power failure is an accepted trade-off.
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=" + sqlite_synchronous())
    # 每连接 16MB 页缓存 + 64MB mmap：线程池最多 40 连接，避免总内存放大
    conn.execute("PRAGMA cache_size=-16000")
    conn.execute("PRAGMA mmap_size=67108864")
    conn.execute("PRAGMA journal_size_limit=67108864")
    return conn


def is_mysql(conn=None):
    if conn is not None:
        return isinstance(conn, mysql_db.Connection)
    engine = os.environ.get("MALL_DB_ENGINE", "mysql").lower()
    if engine not in {"mysql", "sqlite"}:
        raise RuntimeError("MALL_DB_ENGINE must be mysql or sqlite")
    return engine == "mysql"


def connect():
    """Return the thread's connection, reconnecting only outside active transactions."""
    use_mysql = is_mysql()
    config = mysql_db.configuration() if use_mysql else str(db_path().resolve())
    cached = getattr(_local, "conn", None)
    if cached is not None and config == getattr(_local, "path", None):
        if use_mysql and not getattr(_local, "in_transaction", False):
            # Bound connection lifetime checks without adding a ping to every read.
            current = time.monotonic()
            if current - _local.checked_at >= 30:
                try:
                    cached.raw.ping(reconnect=False)
                except (pymysql.OperationalError, pymysql.InterfaceError):
                    close_local()
                    cached = None
                _local.checked_at = current
        if cached is not None:
            return cached
    if cached is not None:
        close_local()
    conn = mysql_db.open_connection(config) if use_mysql else _open(Path(config))
    _local.path, _local.conn, _local.checked_at = config, conn, time.monotonic()
    return conn


def for_update(sql, conn=None, *, skip_locked=False):
    if not is_mysql(conn):
        return sql
    return sql + (" FOR UPDATE SKIP LOCKED" if skip_locked else " FOR UPDATE")


def lock(conn, *keys):
    if not is_mysql(conn):
        return
    buckets = sorted({1 + int.from_bytes(hashlib.sha256(key.encode()).digest()[:4], "big") % 1023
                      for key in keys})
    for bucket in buckets:
        conn.execute("SELECT bucket FROM mall_locks WHERE bucket=? FOR UPDATE", (bucket,)).fetchone()


def table_present(conn, name):
    if is_mysql(conn):
        return conn.execute(
            "SELECT 1 FROM information_schema.tables WHERE table_schema=DATABASE() AND table_name=?",
            (name,)).fetchone() is not None
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def columns(conn, table):
    if is_mysql(conn):
        return {row[0] for row in conn.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name=?",
            (table,))}
    return {row["name"] for row in conn.execute("PRAGMA table_info(" + _identifier(table) + ")")}


def _identifier(name):
    if not re.fullmatch(r"[a-z][a-z0-9_]*", name):
        raise ValueError("Invalid SQL identifier")
    return chr(96) + name + chr(96)


def _insert(conn, table, fields, values):
    names = ",".join(_identifier(name) for name in fields)
    markers = ",".join("?" for _ in fields)
    return conn.execute(f"INSERT INTO {_identifier(table)}({names}) VALUES({markers})", tuple(values))


def _existing(conn, table, fields, values, conflict_columns):
    by_column = dict(zip(fields, values, strict=True))
    where = " AND ".join(_identifier(name) + "=?" for name in conflict_columns)
    bindings = tuple(by_column[name] for name in conflict_columns)
    row = conn.execute(for_update(f"SELECT 1 FROM {_identifier(table)} WHERE {where}", conn),
                       bindings).fetchone()
    return row is not None, by_column, where, bindings


def insert_if_absent(conn, table, columns, values, conflict_columns):
    present, _, _, _ = _existing(conn, table, columns, values, conflict_columns)
    if present:
        return False
    _insert(conn, table, columns, values)
    return True


def upsert(conn, table, columns, values, conflict_columns, update_columns):
    present, by_column, where, bindings = _existing(conn, table, columns, values, conflict_columns)
    if not present:
        return _insert(conn, table, columns, values)
    sets = ",".join(_identifier(name) + "=?" for name in update_columns)
    updates = tuple(by_column[name] for name in update_columns)
    return conn.execute(f"UPDATE {_identifier(table)} SET {sets} WHERE {where}", (*updates, *bindings))


def username_where(conn):
    return "username_fold=?" if is_mysql(conn) else "username=?"


def fold_username(value):
    return value.translate(str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz"))


def username_value(conn, value):
    return fold_username(value) if is_mysql(conn) else value


@contextmanager
def transaction():
    if is_mysql():
        conn = connect()
        if getattr(_local, "in_transaction", False):
            raise RuntimeError("Nested write transaction")
        conn.begin()
        _local.in_transaction = True
        try:
            # Preserve the legacy service's atomic check-and-update behavior,
            # including across ASGI processes and the maintenance worker.
            if conn.execute("SELECT bucket FROM mall_locks WHERE bucket=0 FOR UPDATE").fetchone() is None:
                raise RuntimeError("MySQL schema has not been initialized")
            yield conn
            conn.commit()
        except BaseException:
            try:
                conn.rollback()
            except (pymysql.OperationalError, pymysql.InterfaceError):
                close_local()
            raise
        finally:
            _local.in_transaction = False
        return

    # D45: under heavy write contention BEGIN IMMEDIATE can
    # still exceed the busy timeout even though readers are never blocked. A
    # bounded retry keeps legitimate writes from surfacing as 500s while a peer
    # transaction finishes; the lease/unique constraints still guarantee
    # correctness (no double-spend) because each attempt is a fresh BEGIN.
    last_error = None
    for attempt in range(4):
        conn = connect()
        started = False
        try:
            conn.execute("BEGIN IMMEDIATE")
            started = True
            yield conn
            conn.commit()
            return
        except sqlite3.OperationalError as exc:
            conn.rollback()
            last_error = exc
            # Only retry failures acquiring the write lock; once the body has
            # started, a lock error must surface (no blind re-execution).
            if started or ('locked' not in str(exc).lower() and 'busy' not in str(exc).lower()):
                raise
            time.sleep(0.02 * (attempt + 1) * (1 + (attempt % 2)))
        except BaseException:
            conn.rollback()
            raise
    raise last_error


@contextmanager
def reading():
    conn = connect()
    try:
        yield conn
    finally:
        # Connections are per-thread and reused; never close here.
        pass


def close_local():
    """Drop this thread's cached connection (used by init_db and tests)."""
    conn = getattr(_local, "conn", None)
    if conn is not None:
        try:
            conn.close()
        except Exception:
            pass
    _local.conn = None
    _local.path = None


SCHEMA = """
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cities(id TEXT PRIMARY KEY,name TEXT NOT NULL UNIQUE,active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS communities(id TEXT PRIMARY KEY,city_id TEXT NOT NULL REFERENCES cities(id),name TEXT NOT NULL,
 latitude REAL,longitude REAL,active INTEGER NOT NULL DEFAULT 1,UNIQUE(city_id,name));
CREATE TABLE IF NOT EXISTS merchants(id TEXT PRIMARY KEY,name TEXT NOT NULL,city_id TEXT NOT NULL REFERENCES cities(id),
 source TEXT NOT NULL DEFAULT '',status TEXT NOT NULL DEFAULT 'pending',profile TEXT NOT NULL DEFAULT '{}');
CREATE TABLE IF NOT EXISTS stores(id TEXT PRIMARY KEY,name TEXT NOT NULL,city_id TEXT NOT NULL REFERENCES cities(id),
 community_id TEXT UNIQUE REFERENCES communities(id),active INTEGER NOT NULL DEFAULT 1,profile TEXT NOT NULL DEFAULT '{}',
 latitude REAL,longitude REAL,coord_system TEXT,buyout_status TEXT NOT NULL DEFAULT 'unregistered',ticket_code TEXT);
CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,username TEXT NOT NULL COLLATE NOCASE UNIQUE,password_hash TEXT NOT NULL,
 name TEXT NOT NULL,phone TEXT NOT NULL DEFAULT '',role TEXT NOT NULL CHECK(role IN ('admin','merchant','user','store','rider')),
 city_id TEXT REFERENCES cities(id),merchant_id TEXT REFERENCES merchants(id),store_id TEXT REFERENCES stores(id),
 tier INTEGER CHECK(tier BETWEEN 0 AND 5),referrer_id TEXT REFERENCES users(id),referral_code TEXT NOT NULL UNIQUE,
 active INTEGER NOT NULL DEFAULT 1,created_at INTEGER NOT NULL,must_change_password INTEGER NOT NULL DEFAULT 0,
 sales_user_id TEXT REFERENCES users(id),sales_bound_at INTEGER);
CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 csrf_token TEXT NOT NULL,expires_at INTEGER NOT NULL,created_at INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS sessions_user ON sessions(user_id);
CREATE TABLE IF NOT EXISTS login_attempts(ip TEXT NOT NULL,username TEXT NOT NULL,created_at INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS login_attempts_date ON login_attempts(created_at);
CREATE INDEX IF NOT EXISTS login_attempts_ip ON login_attempts(ip, created_at);
CREATE INDEX IF NOT EXISTS login_attempts_user ON login_attempts(username, created_at);
CREATE TABLE IF NOT EXISTS media(id TEXT PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id),kind TEXT NOT NULL,mime TEXT NOT NULL,
 path TEXT NOT NULL,size_bytes INTEGER NOT NULL,duration_seconds REAL,created_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS products(id TEXT PRIMARY KEY,name TEXT NOT NULL,category TEXT NOT NULL,city_id TEXT NOT NULL REFERENCES cities(id),
 merchant_id TEXT NOT NULL REFERENCES merchants(id),kind TEXT NOT NULL DEFAULT 'goods',price_cents INTEGER NOT NULL CHECK(price_cents>0),
 stock INTEGER NOT NULL CHECK(stock>=0),status TEXT NOT NULL DEFAULT 'pending',description TEXT NOT NULL DEFAULT '',
 images TEXT NOT NULL DEFAULT '[]',video_id TEXT REFERENCES media(id),sales_count INTEGER NOT NULL DEFAULT 0 CHECK(sales_count>=0),
 created_at INTEGER NOT NULL,updated_at INTEGER NOT NULL,review_note TEXT NOT NULL DEFAULT '');
CREATE INDEX IF NOT EXISTS products_catalog ON products(status,city_id,merchant_id);
CREATE TABLE IF NOT EXISTS inventory(id TEXT PRIMARY KEY,product_id TEXT NOT NULL REFERENCES products(id),delta INTEGER NOT NULL,
 before_quantity INTEGER NOT NULL,after_quantity INTEGER NOT NULL,reason TEXT NOT NULL,actor_id TEXT NOT NULL REFERENCES users(id),
 order_id TEXT,created_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS addresses(id TEXT PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id),name TEXT NOT NULL,phone TEXT NOT NULL,
 city_id TEXT NOT NULL REFERENCES cities(id),community_id TEXT NOT NULL REFERENCES communities(id),detail TEXT NOT NULL,
 latitude REAL,longitude REAL,coord_system TEXT,is_default INTEGER NOT NULL DEFAULT 0,active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS cart(user_id TEXT NOT NULL REFERENCES users(id),product_id TEXT NOT NULL REFERENCES products(id),
 quantity INTEGER NOT NULL CHECK(quantity>0),PRIMARY KEY(user_id,product_id));
CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY,number TEXT NOT NULL UNIQUE,checkout_id TEXT NOT NULL,kind TEXT NOT NULL,
 user_id TEXT NOT NULL REFERENCES users(id),merchant_id TEXT NOT NULL REFERENCES merchants(id),store_id TEXT REFERENCES stores(id),
 city_id TEXT NOT NULL REFERENCES cities(id),referral_user_id TEXT REFERENCES users(id),address TEXT NOT NULL,items TEXT NOT NULL,
 total_cents INTEGER NOT NULL CHECK(total_cents>=0),paid_cents INTEGER NOT NULL DEFAULT 0,status TEXT NOT NULL DEFAULT 'pending_payment',
 tracking_no TEXT,carrier_code TEXT,rider_id TEXT REFERENCES users(id),created_at INTEGER NOT NULL,expires_at INTEGER,
 paid_at INTEGER,settled_at INTEGER,payment_provider TEXT,paid_reference TEXT,received_at INTEGER,review TEXT,
 original_status TEXT,refund_id TEXT,completed_at INTEGER);
CREATE INDEX IF NOT EXISTS orders_owner ON orders(user_id,merchant_id,store_id,status);
CREATE TABLE IF NOT EXISTS order_rules(order_id TEXT PRIMARY KEY REFERENCES orders(id),rules TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS settlements(order_id TEXT PRIMARY KEY REFERENCES orders(id),allocations TEXT NOT NULL,
 total_cents INTEGER NOT NULL,reversed INTEGER NOT NULL DEFAULT 0,created_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS ledgers(id TEXT PRIMARY KEY,event_key TEXT NOT NULL,order_id TEXT REFERENCES orders(id),
 owner_type TEXT NOT NULL,owner_id TEXT NOT NULL,amount_cents INTEGER NOT NULL,kind TEXT NOT NULL,note TEXT NOT NULL DEFAULT '',
 created_at INTEGER NOT NULL,UNIQUE(event_key,owner_type,owner_id));
CREATE INDEX IF NOT EXISTS ledgers_owner ON ledgers(owner_type,owner_id);
CREATE TABLE IF NOT EXISTS refunds(id TEXT PRIMARY KEY,order_id TEXT NOT NULL UNIQUE REFERENCES orders(id),reason TEXT NOT NULL,
 type TEXT NOT NULL,evidence_media_ids TEXT NOT NULL DEFAULT '[]',status TEXT NOT NULL DEFAULT 'requested',
 original_status TEXT NOT NULL,original_total_cents INTEGER NOT NULL,approved_compensation_cents INTEGER NOT NULL DEFAULT 0,
 note TEXT NOT NULL DEFAULT '',created_at INTEGER NOT NULL,decided_at INTEGER,provider_reference TEXT);
CREATE TABLE IF NOT EXISTS compensations(id TEXT PRIMARY KEY,refund_id TEXT UNIQUE NOT NULL REFERENCES refunds(id),
 amount_cents INTEGER NOT NULL CHECK(amount_cents>=0),status TEXT NOT NULL DEFAULT 'pending_payment',created_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS withdrawals(id TEXT PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id),owner_type TEXT NOT NULL,
 owner_id TEXT NOT NULL,amount_cents INTEGER NOT NULL CHECK(amount_cents>0),status TEXT NOT NULL DEFAULT 'requested',
 note TEXT NOT NULL DEFAULT '',created_at INTEGER NOT NULL,decided_at INTEGER,paid_reference TEXT);
CREATE INDEX IF NOT EXISTS withdrawals_owner ON withdrawals(owner_type,owner_id,status);
CREATE TABLE IF NOT EXISTS gift_claims(order_id TEXT PRIMARY KEY REFERENCES orders(id),user_id TEXT NOT NULL REFERENCES users(id),
 quantity INTEGER NOT NULL DEFAULT 1,status TEXT NOT NULL DEFAULT 'reserved');
CREATE TABLE IF NOT EXISTS delivery_events(id TEXT PRIMARY KEY,order_id TEXT NOT NULL REFERENCES orders(id),actor_id TEXT NOT NULL REFERENCES users(id),
 event TEXT NOT NULL,note TEXT NOT NULL DEFAULT '',created_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS followups(id TEXT PRIMARY KEY,order_id TEXT NOT NULL REFERENCES orders(id),actor_id TEXT NOT NULL REFERENCES users(id),
 note TEXT NOT NULL,created_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS licenses(id TEXT PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id),kind TEXT NOT NULL,
 media_id TEXT NOT NULL REFERENCES media(id),number TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'pending',note TEXT NOT NULL DEFAULT '',
 created_at INTEGER NOT NULL,reviewed_at INTEGER);
CREATE TABLE IF NOT EXISTS buyouts(id TEXT PRIMARY KEY,store_id TEXT NOT NULL UNIQUE REFERENCES stores(id),amount_cents INTEGER,
 status TEXT NOT NULL DEFAULT 'registered',proof_media_id TEXT REFERENCES media(id),note TEXT NOT NULL DEFAULT '',created_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS audit(id TEXT PRIMARY KEY,actor_id TEXT,action TEXT NOT NULL,entity_type TEXT NOT NULL,entity_id TEXT,
 details TEXT NOT NULL DEFAULT '{}',created_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS idempotency(scope TEXT NOT NULL,user_id TEXT NOT NULL,key TEXT NOT NULL,payload_hash TEXT NOT NULL,
 response TEXT NOT NULL,created_at INTEGER NOT NULL,PRIMARY KEY(scope,user_id,key));
CREATE TABLE IF NOT EXISTS outbox(id TEXT PRIMARY KEY,operation TEXT NOT NULL,entity_id TEXT NOT NULL,payload TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'pending',created_at INTEGER NOT NULL,UNIQUE(operation,entity_id));
CREATE TABLE IF NOT EXISTS manual_payments(id TEXT PRIMARY KEY,kind TEXT NOT NULL,entity_id TEXT NOT NULL,
 reference TEXT NOT NULL UNIQUE,proof_media_id TEXT NOT NULL REFERENCES media(id),amount_cents INTEGER NOT NULL,
 note TEXT NOT NULL,actor_id TEXT NOT NULL REFERENCES users(id),created_at INTEGER NOT NULL,UNIQUE(kind,entity_id));
CREATE TABLE IF NOT EXISTS profitsharing_receivers(owner_type TEXT NOT NULL,owner_id TEXT NOT NULL,
 receiver_type TEXT NOT NULL,account TEXT NOT NULL,name TEXT NOT NULL,relation_type TEXT NOT NULL,
 consent_reference TEXT NOT NULL,status TEXT NOT NULL,updated_at INTEGER NOT NULL,PRIMARY KEY(owner_type,owner_id));
CREATE TABLE IF NOT EXISTS profitsharing_orders(order_id TEXT PRIMARY KEY REFERENCES orders(id),mode TEXT NOT NULL,
 mchid TEXT NOT NULL,max_bps INTEGER NOT NULL,approval_reference TEXT NOT NULL,snapshot TEXT NOT NULL,
 out_order_no TEXT NOT NULL UNIQUE,status TEXT NOT NULL,provider_order_id TEXT,response TEXT NOT NULL DEFAULT '{}',
 last_error TEXT NOT NULL DEFAULT '',lease_until INTEGER NOT NULL DEFAULT 0,updated_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS profitsharing_lines(order_id TEXT NOT NULL REFERENCES orders(id),owner_type TEXT NOT NULL,
 owner_id TEXT NOT NULL,receiver_type TEXT NOT NULL,account TEXT NOT NULL,amount_cents INTEGER NOT NULL,
 status TEXT NOT NULL,return_status TEXT NOT NULL DEFAULT '',return_reference TEXT,PRIMARY KEY(order_id,owner_type,owner_id));
CREATE INDEX IF NOT EXISTS profitsharing_owner ON profitsharing_lines(owner_type,owner_id,status);
CREATE INDEX IF NOT EXISTS delivery_events_order ON delivery_events(order_id);
CREATE INDEX IF NOT EXISTS orders_merchant_date ON orders(merchant_id,created_at);
CREATE INDEX IF NOT EXISTS orders_store_date ON orders(store_id,created_at);
CREATE INDEX IF NOT EXISTS orders_rider ON orders(rider_id);
CREATE INDEX IF NOT EXISTS orders_status_expires ON orders(status,expires_at);
CREATE INDEX IF NOT EXISTS orders_created ON orders(created_at);
CREATE INDEX IF NOT EXISTS inventory_product ON inventory(product_id);
CREATE INDEX IF NOT EXISTS followups_order ON followups(order_id);
CREATE INDEX IF NOT EXISTS ledgers_order ON ledgers(order_id);
CREATE INDEX IF NOT EXISTS products_merchant_date ON products(merchant_id,created_at);
CREATE INDEX IF NOT EXISTS orders_reviewed ON orders(created_at) WHERE review IS NOT NULL;
CREATE INDEX IF NOT EXISTS orders_status_created ON orders(status,created_at);
CREATE INDEX IF NOT EXISTS orders_report_cover ON orders(created_at,status,paid_at,paid_cents);
CREATE INDEX IF NOT EXISTS orders_city_report_cover ON orders(city_id,created_at,status,paid_at,paid_cents);
CREATE INDEX IF NOT EXISTS orders_user_created ON orders(user_id,created_at);
CREATE TABLE IF NOT EXISTS ticket_redemptions(id TEXT PRIMARY KEY,batch_id TEXT NOT NULL,order_id TEXT NOT NULL REFERENCES orders(id),
 user_id TEXT NOT NULL REFERENCES users(id),store_id TEXT NOT NULL REFERENCES stores(id),quantity INTEGER NOT NULL CHECK(quantity>0),
 created_at INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS ticket_redemptions_order ON ticket_redemptions(order_id);
CREATE INDEX IF NOT EXISTS ticket_redemptions_store ON ticket_redemptions(store_id,created_at);
CREATE INDEX IF NOT EXISTS ticket_redemptions_user ON ticket_redemptions(user_id,created_at);
CREATE INDEX IF NOT EXISTS ticket_redemptions_created ON ticket_redemptions(created_at);
CREATE TABLE IF NOT EXISTS qrcode_cache(cache_key TEXT PRIMARY KEY,mime TEXT NOT NULL,data BLOB NOT NULL,source TEXT NOT NULL,
 created_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS wechat_tokens(app_id TEXT PRIMARY KEY,token TEXT NOT NULL,expires_at INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS orders_referral_user ON orders(referral_user_id,created_at);
CREATE INDEX IF NOT EXISTS orders_paid ON orders(paid_at);
CREATE TABLE IF NOT EXISTS paper_ticket_batches(id TEXT PRIMARY KEY,store_id TEXT NOT NULL REFERENCES stores(id),
 product_id TEXT NOT NULL REFERENCES products(id),store_name TEXT NOT NULL,product_name TEXT NOT NULL,
 quantity INTEGER NOT NULL CHECK(quantity>0),first_seq INTEGER NOT NULL,hotline TEXT NOT NULL DEFAULT '',
 terms TEXT NOT NULL DEFAULT '',note TEXT NOT NULL DEFAULT '',created_by TEXT NOT NULL REFERENCES users(id),created_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS paper_tickets(id TEXT PRIMARY KEY,batch_id TEXT NOT NULL REFERENCES paper_ticket_batches(id),
 seq INTEGER NOT NULL UNIQUE,code TEXT NOT NULL UNIQUE,store_id TEXT NOT NULL REFERENCES stores(id),
 product_id TEXT NOT NULL REFERENCES products(id),status TEXT NOT NULL DEFAULT 'issued' CHECK(status IN ('issued','redeemed','void')),
 redeemed_at INTEGER,redeemed_by TEXT REFERENCES users(id),redeem_note TEXT NOT NULL DEFAULT '',
 voided_at INTEGER,voided_by TEXT REFERENCES users(id),void_reason TEXT NOT NULL DEFAULT '',created_at INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS paper_tickets_batch ON paper_tickets(batch_id,seq);
CREATE INDEX IF NOT EXISTS paper_tickets_store ON paper_tickets(store_id,status);
CREATE INDEX IF NOT EXISTS paper_tickets_redeemer ON paper_tickets(redeemed_by,redeemed_at);
""" + """
-- 2026-11-27: WeChat login, staff ticket redemption, ticket refunds, Alipay and bank cards.
CREATE TABLE IF NOT EXISTS wechat_login_tickets(token_hash TEXT PRIMARY KEY,app_id TEXT NOT NULL,openid TEXT NOT NULL,
 expires_at INTEGER NOT NULL,created_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS ticket_holder_codes(code TEXT PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id),
 expires_at INTEGER NOT NULL,created_at INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS ticket_holder_codes_user ON ticket_holder_codes(user_id,expires_at);
CREATE TABLE IF NOT EXISTS ticket_redemption_staff(batch_id TEXT PRIMARY KEY,actor_id TEXT NOT NULL REFERENCES users(id),
 actor_role TEXT NOT NULL,created_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS ticket_voids(order_id TEXT PRIMARY KEY REFERENCES orders(id),refund_id TEXT NOT NULL,
 voided_quantity INTEGER NOT NULL,redeemed_quantity INTEGER NOT NULL,refund_cents INTEGER NOT NULL,
 consumed_cents INTEGER NOT NULL,created_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS bank_cards(id TEXT PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id),bank_name TEXT NOT NULL,
 card_type TEXT NOT NULL,card_last4 TEXT NOT NULL,holder_masked TEXT NOT NULL,phone_masked TEXT NOT NULL,provider TEXT NOT NULL,
 provider_token TEXT NOT NULL,status TEXT NOT NULL,created_at INTEGER NOT NULL,verified_at INTEGER,removed_at INTEGER);
CREATE INDEX IF NOT EXISTS bank_cards_user ON bank_cards(user_id,status);
CREATE TABLE IF NOT EXISTS payment_challenges(id TEXT PRIMARY KEY,purpose TEXT NOT NULL,user_id TEXT NOT NULL REFERENCES users(id),
 entity_id TEXT NOT NULL,code_hash TEXT NOT NULL,attempts INTEGER NOT NULL DEFAULT 0,expires_at INTEGER NOT NULL,
 consumed_at INTEGER,created_at INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS payment_challenges_user ON payment_challenges(user_id,created_at);
CREATE TABLE IF NOT EXISTS payment_trades(id TEXT PRIMARY KEY,order_id TEXT NOT NULL REFERENCES orders(id),provider TEXT NOT NULL,
 out_trade_no TEXT NOT NULL UNIQUE,amount_cents INTEGER NOT NULL,status TEXT NOT NULL,card_id TEXT,provider_reference TEXT,
 response TEXT NOT NULL DEFAULT '{}',created_at INTEGER NOT NULL,updated_at INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS payment_trades_order ON payment_trades(order_id,provider,status);
"""

# Same tables for MySQL. init_db() creates them on existing databases, so upgrading needs no manual step.
EXTENSION_MYSQL = (
    """CREATE TABLE IF NOT EXISTS wechat_login_tickets (
    token_hash VARCHAR(64) PRIMARY KEY, app_id VARCHAR(64) NOT NULL, openid VARCHAR(128) NOT NULL,
    expires_at BIGINT NOT NULL, created_at BIGINT NOT NULL
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin""",
    """CREATE TABLE IF NOT EXISTS ticket_holder_codes (
    code VARCHAR(64) PRIMARY KEY, user_id VARCHAR(96) NOT NULL, expires_at BIGINT NOT NULL, created_at BIGINT NOT NULL,
    INDEX ticket_holder_codes_user (user_id, expires_at), FOREIGN KEY (user_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin""",
    """CREATE TABLE IF NOT EXISTS ticket_redemption_staff (
    batch_id VARCHAR(96) PRIMARY KEY, actor_id VARCHAR(96) NOT NULL, actor_role VARCHAR(16) NOT NULL, created_at BIGINT NOT NULL,
    FOREIGN KEY (actor_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin""",
    """CREATE TABLE IF NOT EXISTS ticket_voids (
    order_id VARCHAR(96) PRIMARY KEY, refund_id VARCHAR(96) NOT NULL, voided_quantity BIGINT NOT NULL,
    redeemed_quantity BIGINT NOT NULL, refund_cents BIGINT NOT NULL, consumed_cents BIGINT NOT NULL, created_at BIGINT NOT NULL,
    FOREIGN KEY (order_id) REFERENCES orders (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin""",
    """CREATE TABLE IF NOT EXISTS bank_cards (
    id VARCHAR(96) PRIMARY KEY, user_id VARCHAR(96) NOT NULL, bank_name VARCHAR(64) NOT NULL, card_type VARCHAR(16) NOT NULL,
    card_last4 VARCHAR(4) NOT NULL, holder_masked VARCHAR(64) NOT NULL, phone_masked VARCHAR(32) NOT NULL,
    provider VARCHAR(32) NOT NULL, provider_token VARCHAR(128) NOT NULL, status VARCHAR(16) NOT NULL,
    created_at BIGINT NOT NULL, verified_at BIGINT, removed_at BIGINT,
    INDEX bank_cards_user (user_id, status), FOREIGN KEY (user_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin""",
    """CREATE TABLE IF NOT EXISTS payment_challenges (
    id VARCHAR(96) PRIMARY KEY, purpose VARCHAR(16) NOT NULL, user_id VARCHAR(96) NOT NULL, entity_id VARCHAR(96) NOT NULL,
    code_hash VARCHAR(64) NOT NULL, attempts BIGINT NOT NULL DEFAULT 0, expires_at BIGINT NOT NULL, consumed_at BIGINT,
    created_at BIGINT NOT NULL, INDEX payment_challenges_user (user_id, created_at), FOREIGN KEY (user_id) REFERENCES users (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin""",
    """CREATE TABLE IF NOT EXISTS payment_trades (
    id VARCHAR(96) PRIMARY KEY, order_id VARCHAR(96) NOT NULL, provider VARCHAR(32) NOT NULL, out_trade_no VARCHAR(64) NOT NULL UNIQUE,
    amount_cents BIGINT NOT NULL, status VARCHAR(16) NOT NULL, card_id VARCHAR(96), provider_reference VARCHAR(128),
    response LONGTEXT NOT NULL, created_at BIGINT NOT NULL, updated_at BIGINT NOT NULL,
    INDEX payment_trades_order (order_id, provider, status), FOREIGN KEY (order_id) REFERENCES orders (id)
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_bin""",
)
EXTENSION_TABLES = ("wechat_login_tickets", "ticket_holder_codes", "ticket_redemption_staff", "ticket_voids",
                    "bank_cards", "payment_challenges", "payment_trades")

DEFAULTS = {
    "rules_confirmed": False, "merchant_bps": 8000, "platform_bps": 500,
    "referral_bps": 900, "store_bps": 600, "counterfeit_multiplier": 100,
    "water_gift_every": 10, "session_seconds": 7200, "payment_expiry_seconds": 1800,
    "buyout_price_cents": None, "video_min_seconds": 20, "video_max_seconds": 40,
    "permissions": {
        "0": ["marketing.self", "marketing.team"],
        "1": ["marketing.self", "marketing.team", "marketing.report"],
        "2": ["marketing.self", "marketing.team", "marketing.report"],
        "3": ["marketing.self", "marketing.team", "marketing.report", "marketing.city"],
        "4": ["marketing.self", "marketing.team", "marketing.report", "marketing.city"],
        "5": ["marketing.self", "marketing.team", "marketing.report", "marketing.city"],
    },
}


def initialize_mysql():
    if not is_mysql():
        raise RuntimeError("MySQL initialization requires MALL_DB_ENGINE=mysql")
    conn = connect()
    script = Path(__file__).with_name("mysql_schema.sql").read_text(encoding="utf-8-sig")
    try:
        for statement in script.split(";"):
            if statement.strip():
                conn.execute(statement)
        conn.begin()
        conn.executemany("INSERT INTO mall_locks(bucket) VALUES(?) ON DUPLICATE KEY UPDATE bucket=mall_locks.bucket",
                         [(bucket,) for bucket in range(1024)])
        for key, value in DEFAULTS.items():
            insert_if_absent(conn, "settings", ("key", "value"),
                             (key, json.dumps(value, ensure_ascii=False)), ("key",))
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        close_local()


def init_db():
    if is_mysql():
        try:
            conn = connect()
            if (not table_present(conn, "mall_locks") or
                    conn.execute("SELECT bucket FROM mall_locks WHERE bucket=0").fetchone() is None):
                raise RuntimeError("MySQL schema is missing. Initialize it with python -m server.cli init-db")
            # Tables added after the first deployment (idempotent CREATE TABLE IF NOT EXISTS).
            for statement in EXTENSION_MYSQL:
                conn.execute(statement)
        finally:
            close_local()
        return
    conn = connect()
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript(SCHEMA)
        # D36: track accounts whose password was admin-reset and must change it
        # on first login. Added as a migration so existing databases upgrade.
        columns = {x["name"] for x in conn.execute("PRAGMA table_info(users)")}
        if "must_change_password" not in columns:
            conn.execute("ALTER TABLE users ADD COLUMN must_change_password INTEGER NOT NULL DEFAULT 0")
        for table in ("addresses", "stores"):
            cols = {x["name"] for x in conn.execute("PRAGMA table_info(" + table + ")")}
            if "coord_system" not in cols:
                conn.execute("ALTER TABLE " + table + " ADD COLUMN coord_system TEXT")
        # Customer attribution from a salesperson's customer QR code (separate
        # from the registration referral that decides team membership).
        if "sales_user_id" not in columns:
            conn.execute("ALTER TABLE users ADD COLUMN sales_user_id TEXT REFERENCES users(id)")
        if "sales_bound_at" not in columns:
            conn.execute("ALTER TABLE users ADD COLUMN sales_bound_at INTEGER")
        store_columns = {x["name"] for x in conn.execute("PRAGMA table_info(stores)")}
        if "ticket_code" not in store_columns:
            conn.execute("ALTER TABLE stores ADD COLUMN ticket_code TEXT")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS stores_ticket_code ON stores(ticket_code) WHERE ticket_code IS NOT NULL")
        conn.execute("CREATE INDEX IF NOT EXISTS users_sales_user ON users(sales_user_id)")
        for key, value in DEFAULTS.items():
            conn.execute("INSERT OR IGNORE INTO settings VALUES(?,?)", (key, json.dumps(value, ensure_ascii=False)))
    finally:
        close_local()


def settings(conn):
    return {r["key"]: json.loads(r["value"]) for r in conn.execute("SELECT * FROM settings")}


def audit(conn, user, action, entity_type, entity_id=None, details=None):
    actor = user.get("id") if isinstance(user, dict) else user
    conn.execute("INSERT INTO audit VALUES(?,?,?,?,?,?,?)", (uid("au_"), actor, action, entity_type, entity_id, json.dumps(details or {}, ensure_ascii=False), now()))


def rows(conn, sql, args=()):
    return [dict(r) for r in conn.execute(sql, args)]
