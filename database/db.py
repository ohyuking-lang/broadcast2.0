"""MongoDB database layer for broadcast2.0.

Replaces the previous SQLite implementation with MongoDB. All public
function signatures are kept identical (synchronous pymongo calls) so the
rest of the codebase (handlers, main.py, utils) does not need to change.

Collections:
    users      -> {user_id (unique), username, first_name, last_name, joined_at}
    assistants -> {user_id (unique), api_id, api_hash, session_string,
                   auto_reply_message, created_at}
"""

from typing import List, Optional, Dict, Any
from datetime import datetime, timezone
from typing import Any as _Any

from pymongo import MongoClient, ASCENDING
from pymongo.errors import DuplicateKeyError

try:
    from config import settings
except ImportError:  # pragma: no cover - allows importing module in isolation
    settings = None


# Optional MongoClient injected at test time. When None, init_db() builds one
# from settings.MONGO_URI (defaulting to a local standalone instance).
_client: Optional[MongoClient] = None
_db: _Any = None
_users: _Any = None
_assistants: _Any = None


def _get_db_name(client: MongoClient) -> str:
    """Resolve the database name from the client's default, or fall back."""
    try:
        return client.get_default_database().name
    except Exception:
        return "broadcast_bot"


def init_db(client: Optional[MongoClient] = None):
    """Initialise the MongoDB connection and ensure collection indexes.

    Passing ``client`` allows tests to inject a fake client (e.g. mongomock).
    """
    global _client, _db, _users, _assistants

    if client is not None:
        _client = client
    elif _client is None:
        uri = "mongodb://localhost:27017/broadcast_bot"
        if settings is not None:
            uri = getattr(settings, "MONGO_URI", uri) or uri
        _client = MongoClient(uri)

    _db = _client[_get_db_name(_client)]
    _users = _db["users"]
    _assistants = _db["assistants"]

    # Ensure uniqueness constraints (equivalent to SQLite PRIMARY KEY / UNIQUE).
    _users.create_index([("user_id", ASCENDING)], unique=True)
    _assistants.create_index([("user_id", ASCENDING)], unique=True)


# --------------------------------------------------------------------------- #
# User functions
# --------------------------------------------------------------------------- #
def add_user(
    user_id: int,
    username: Optional[str],
    first_name: Optional[str],
    last_name: Optional[str],
):
    """Insert a user, ignoring the write if the user_id already exists."""
    _users.update_one(
        {"user_id": user_id},
        {
            "$setOnInsert": {
                "user_id": user_id,
                "username": username,
                "first_name": first_name,
                "last_name": last_name,
                "joined_at": datetime.now(timezone.utc),
            }
        },
        upsert=True,
    )


def get_all_users() -> List[int]:
    return [doc["user_id"] for doc in _users.find({}, {"user_id": 1})]


def get_user_count() -> int:
    return _users.count_documents({})


def remove_user(user_id: int):
    _users.delete_one({"user_id": user_id})


# --------------------------------------------------------------------------- #
# Assistant functions
# --------------------------------------------------------------------------- #
def add_assistant(user_id: int, api_id: int, api_hash: str, session_string: str):
    """Insert or replace an assistant for the given user_id.

    Equivalent to SQLite's ``INSERT OR REPLACE`` on the unique user_id column.
    """
    _assistants.replace_one(
        {"user_id": user_id},
        {
            "user_id": user_id,
            "api_id": api_id,
            "api_hash": api_hash,
            "session_string": session_string,
            "auto_reply_message": None,
            "created_at": datetime.now(timezone.utc),
        },
        upsert=True,
    )


def set_assistant_auto_reply(user_id: int, message: str):
    _assistants.update_one(
        {"user_id": user_id},
        {"$set": {"auto_reply_message": message}},
    )


def get_all_assistants() -> List[Dict[str, Any]]:
    assistants: List[Dict[str, Any]] = []
    for doc in _assistants.find({}):
        assistants.append(
            {
                "id": str(doc.get("_id")),
                "user_id": doc["user_id"],
                "api_id": doc["api_id"],
                "api_hash": doc["api_hash"],
                "session_string": doc["session_string"],
                "auto_reply_message": doc.get("auto_reply_message"),
            }
        )
    return assistants


def remove_assistant(user_id: int):
    _assistants.delete_one({"user_id": user_id})
