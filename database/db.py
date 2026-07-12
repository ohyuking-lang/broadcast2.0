import sqlite3
from typing import List, Optional, Dict, Any
import os


DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "users.db")


def init_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT,
            last_name TEXT,
            joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS assistants (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER UNIQUE NOT NULL,
            api_id INTEGER NOT NULL,
            api_hash TEXT NOT NULL,
            session_string TEXT NOT NULL,
            auto_reply_message TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()


def add_user(user_id: int, username: Optional[str], first_name: Optional[str], last_name: Optional[str]):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT OR IGNORE INTO users (user_id, username, first_name, last_name)
        VALUES (?, ?, ?, ?)
    """, (user_id, username, first_name, last_name))
    conn.commit()
    conn.close()


def get_all_users() -> List[int]:
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT user_id FROM users")
    users = [row[0] for row in cursor.fetchall()]
    conn.close()
    return users


def get_user_count() -> int:
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM users")
    count = cursor.fetchone()[0]
    conn.close()
    return count


def remove_user(user_id: int):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM users WHERE user_id = ?", (user_id,))
    conn.commit()
    conn.close()


# Assistant functions
def add_assistant(user_id: int, api_id: int, api_hash: str, session_string: str):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT OR REPLACE INTO assistants (user_id, api_id, api_hash, session_string)
        VALUES (?, ?, ?, ?)
    """, (user_id, api_id, api_hash, session_string))
    conn.commit()
    conn.close()


def set_assistant_auto_reply(user_id: int, message: str):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE assistants SET auto_reply_message = ? WHERE user_id = ?
    """, (message, user_id))
    conn.commit()
    conn.close()


def get_all_assistants() -> List[Dict[str, Any]]:
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        SELECT id, user_id, api_id, api_hash, session_string, auto_reply_message FROM assistants
    """)
    assistants = []
    for row in cursor.fetchall():
        assistants.append({
            "id": row[0],
            "user_id": row[1],
            "api_id": row[2],
            "api_hash": row[3],
            "session_string": row[4],
            "auto_reply_message": row[5]
        })
    conn.close()
    return assistants


def remove_assistant(user_id: int):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM assistants WHERE user_id = ?", (user_id,))
    conn.commit()
    conn.close()
