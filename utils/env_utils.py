
import os
from typing import Dict, Any
from utils import logger

ENV_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env")


def load_env() -> Dict[str, str]:
    """Load all key-value pairs from .env file"""
    env_vars = {}
    if os.path.exists(ENV_PATH):
        with open(ENV_PATH, "r") as f:
            for line in f:
                line = line.strip()
                if "=" in line:
                    key, value = line.split("=", 1)
                    env_vars[key.strip()] = value.strip()
    return env_vars


def save_env(env_vars: Dict[str, str]) -> None:
    """Save all key-value pairs to .env file"""
    with open(ENV_PATH, "w") as f:
        for key, value in env_vars.items():
            f.write(f"{key}={value}\n")


def add_session_string(user_id: int, session_string: str) -> str:
    """Add a new session string to .env with sequential naming (SESSION_STRING_1, SESSION_STRING_2, etc.)"""
    env_vars = load_env()
    existing_session_keys = [k for k in env_vars.keys() if k.startswith("SESSION_STRING_")]
    next_number = len(existing_session_keys) + 1
    key = f"SESSION_STRING_{next_number}"
    env_vars[key] = session_string
    # Also save the mapping from user_id to session key
    env_vars[f"USER_{user_id}_SESSION_KEY"] = key
    save_env(env_vars)
    logger.info(f"Saved session string for user {user_id} as {key}")
    return key

