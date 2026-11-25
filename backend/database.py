import hashlib
import secrets
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "blog.db"


def get_connection():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 120_000).hex()
    return f"{salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt, digest = stored.split("$", 1)
        candidate = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 120_000).hex()
        return secrets.compare_digest(candidate, digest)
    except (ValueError, AttributeError):
        return False


def init_database():
    with get_connection() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('admin', 'editor', 'reader')),
            status TEXT NOT NULL CHECK(status IN ('active', 'suspended')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS sessions (
            token TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS articles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            theme TEXT NOT NULL,
            content TEXT NOT NULL,
            summary TEXT NOT NULL DEFAULT '',
            tags TEXT NOT NULL DEFAULT '[]',
            status TEXT NOT NULL CHECK(status IN ('draft', 'published')) DEFAULT 'draft',
            author_id INTEGER,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(author_id) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS comments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            article_id INTEGER NOT NULL,
            user_id INTEGER,
            display_name TEXT NOT NULL,
            body TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('pending', 'approved', 'rejected')) DEFAULT 'pending',
            category TEXT NOT NULL DEFAULT 'pending',
            severity INTEGER NOT NULL DEFAULT 0,
            confidence REAL NOT NULL DEFAULT 0,
            reason TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(article_id) REFERENCES articles(id) ON DELETE CASCADE,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE SET NULL
        );

        CREATE TABLE IF NOT EXISTS moderation_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            comment_id INTEGER NOT NULL,
            actor TEXT NOT NULL,
            previous_status TEXT,
            new_status TEXT NOT NULL,
            reason TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(comment_id) REFERENCES comments(id) ON DELETE CASCADE
        );
        """)

        if db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            db.execute("INSERT INTO users (username,password_hash,role,status) VALUES (?,?,?,?)", ("admin", hash_password("admin123"), "admin", "active"))
            db.execute("INSERT INTO users (username,password_hash,role,status) VALUES (?,?,?,?)", ("lectora", hash_password("lectora123"), "reader", "active"))

        if db.execute("SELECT COUNT(*) FROM articles").fetchone()[0] == 0:
            admin_id = db.execute("SELECT id FROM users WHERE username='admin'").fetchone()[0]
            db.execute("""INSERT INTO articles (title,theme,content,summary,tags,status,author_id)
            VALUES (?,?,?,?,?,?,?)""", (
                "La inteligencia artificial en la educación",
                "La evolución de la inteligencia artificial en la educación",
                "# Una oportunidad para aprender mejor\n\nLa inteligencia artificial puede ayudar a personalizar el aprendizaje, ofreciendo recursos adaptados al ritmo y las necesidades de cada estudiante.\n\n## Retos y responsabilidades\n\nTambién plantea retos relacionados con la privacidad, la verificación de la información y la dependencia tecnológica. Las instituciones deben establecer criterios claros de uso y supervisión humana.",
                "Presentación equilibrada de las oportunidades y riesgos de la IA aplicada a la educación.",
                '["educación","inteligencia artificial","tecnología"]',
                "published",
                admin_id,
            ))
