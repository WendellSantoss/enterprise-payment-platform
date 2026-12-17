from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Enterprise Payment Platform"
    database_url: str = "postgresql+psycopg://payments:payments@db:5432/payments"
    cors_origins: str = "http://localhost:5173"
    payment_api_key: str = "dev-sandbox-key"
    admin_api_key: str = "dev-admin-key"
    environment: str = "development"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def allowed_origins(self):
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()
