import os
import sqlite3
import subprocess
import sys


def test_upgrade_preserves_existing_catalog(tmp_path):
    database = tmp_path / "legacy.db"
    env = dict(os.environ, DATABASE_URL=f"sqlite+aiosqlite:///{database.as_posix()}")
    with sqlite3.connect(database) as db:
        db.executescript("""
            CREATE TABLE user (id INTEGER PRIMARY KEY, username TEXT UNIQUE);
            CREATE TABLE movies (id INTEGER PRIMARY KEY, title TEXT);
            CREATE TABLE favorites (user_id REFERENCES user(id), movie_id REFERENCES movies(id));
            CREATE TABLE watch_history (user_id REFERENCES user(id), movie_id REFERENCES movies(id));
            INSERT INTO user VALUES (1, 'alice');
            INSERT INTO movies VALUES (2, 'Solaris');
            INSERT INTO favorites VALUES (1, 2);
            INSERT INTO watch_history VALUES (1, 2);
        """)
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"], env=env, check=True
        )
        assert db.execute("SELECT username FROM users").fetchone() == ("alice",)
        assert db.execute("SELECT * FROM favorites").fetchone() == (1, 2)
        assert db.execute("SELECT * FROM watch_history").fetchone() == (1, 2)
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        assert db.execute("SELECT count(*) FROM sessions").fetchone() == (0,)
