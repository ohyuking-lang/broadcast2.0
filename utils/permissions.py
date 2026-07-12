from config import settings


def is_owner(user_id: int) -> bool:
    return user_id == settings.OWNER_ID


def is_owner_or_assistant(user_id: int) -> bool:
    if is_owner(user_id):
        return True
    if hasattr(settings, 'ASSISTANT_ID') and settings.ASSISTANT_ID:
        return user_id == settings.ASSISTANT_ID
    return False
