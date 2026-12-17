from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_name: str = "Enterprise Payment Platform"
    database_url: str = "postgresql+psycopg://payments:payments@db:5432/payments"
    cors_origins: str = "http://localhost:5173"
    payment_api_key: str = "dev-sandbox-key"
    environment: str = "development"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    @property
    def allowed_origins(self):
        return [x.strip() for x in self.cors_origins.split(",") if x.strip()]

settings = Settings()
