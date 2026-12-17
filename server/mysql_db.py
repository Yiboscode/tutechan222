"""The MySQL connection and the small row interface used by the existing domain code."""
from decimal import Decimal
from pathlib import Path
import os

import pymysql
from pymysql.constants import CLIENT


def _secret(key):
    filename = os.environ.get(key + "_FILE")
    if filename:
        return Path(filename).read_text(encoding="utf-8").rstrip("\r\n")
    return os.environ.get(key)


def configuration():
    host = os.environ.get("MALL_MYSQL_HOST", "127.0.0.1")
    ca = os.environ.get("MALL_MYSQL_SSL_CA")
    if host not in {"127.0.0.1", "localhost", "::1"} and not ca:
        raise RuntimeError("MALL_MYSQL_SSL_CA is required for non-loopback MySQL connections")
    config = {
        "host": host,
        "port": int(os.environ.get("MALL_MYSQL_PORT", "3306")),
        "user": os.environ.get("MALL_MYSQL_USER"),
        "password": _secret("MALL_MYSQL_PASSWORD"),
        "database": os.environ.get("MALL_MYSQL_DATABASE"),
    }
    if not config["user"] or not config["database"]:
        raise RuntimeError("Configure MALL_MYSQL_USER and MALL_MYSQL_DATABASE before starting the mall")
    if ca:
        config.update(ssl_ca=ca, ssl_verify_cert=True, ssl_verify_identity=True)
    return config


def open_connection(config=None):
    raw = pymysql.connect(**(configuration() if config is None else config), charset="utf8mb4",
                          autocommit=True, connect_timeout=5, read_timeout=35, write_timeout=35,
                          client_flag=CLIENT.FOUND_ROWS, local_infile=False,
                          sql_mode="STRICT_TRANS_TABLES,ONLY_FULL_GROUP_BY,NO_ENGINE_SUBSTITUTION")
    with raw.cursor() as cursor:
        cursor.execute("SET SESSION time_zone = '+00:00'")
        cursor.execute("SET SESSION TRANSACTION ISOLATION LEVEL READ COMMITTED")
        cursor.execute("SET SESSION innodb_lock_wait_timeout = 20")
    return Connection(raw)


def _statement(sql):
    result = []
    quoted = None
    for char in sql:
        if char == quoted:
            quoted = None
        elif quoted is None and char in ("'", '"', "`"):
            quoted = char
        if char == "?" and quoted is None:
            result.append("%s")
        elif char == "%":
            result.append("%%")
        else:
            result.append(char)
    return "".join(result)


def _number(value):
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    return value


class Row:
    def __init__(self, labels, values):
        self._values = tuple(_number(value) for label, value in zip(labels, values)
                             if label != "username_fold")
        self._labels = tuple(label for label in labels if label != "username_fold")
        self._lookup = {}
        for label, value in zip(self._labels, self._values):
            self._lookup.setdefault(label, value)

    def __getitem__(self, field):
        return self._lookup[field] if isinstance(field, str) else self._values[field]

    def keys(self):
        return self._labels

    def __iter__(self):
        return iter(self._values)

    def __len__(self):
        return len(self._values)


class Result:
    def __init__(self, cursor):
        self.rowcount = cursor.rowcount
        self.lastrowid = cursor.lastrowid
        labels = [column[0] for column in cursor.description] if cursor.description else []
        self._rows = iter(Row(labels, values) for values in (cursor.fetchall() if labels else ()))

    def fetchone(self):
        return next(self._rows, None)

    def fetchall(self):
        return list(self._rows)

    def __iter__(self):
        return self._rows


class Connection:
    def __init__(self, raw):
        self.raw = raw

    def execute(self, sql, args=()):
        with self.raw.cursor() as cursor:
            cursor.execute(_statement(sql) if args else sql, args or None)
            return Result(cursor)

    def executemany(self, sql, args):
        with self.raw.cursor() as cursor:
            cursor.executemany(_statement(sql), args)
            return Result(cursor)

    def begin(self):
        self.raw.begin()

    def commit(self):
        self.raw.commit()

    def rollback(self):
        self.raw.rollback()

    def close(self):
        self.raw.close()
