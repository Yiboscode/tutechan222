"""Legacy unit tests use an explicit SQLite reference database."""
import os


os.environ.setdefault("MALL_DB_ENGINE", "sqlite")
