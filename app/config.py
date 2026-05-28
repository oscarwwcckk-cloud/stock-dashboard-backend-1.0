from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "sqlite:///./sector_dashboard.db"
    allowed_origins: str = "http://localhost:5173"
    tz: str = "America/New_York"
    refresh_hour: int = 16
    refresh_minute: int = 35
    stale_hours: int = 8

    @property
    def origins_list(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",")]


settings = Settings()
