from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    BOT_TOKEN: str
    OWNER_ID: int
    MONGO_URI: str = "mongodb://localhost:27017/broadcast_bot"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
