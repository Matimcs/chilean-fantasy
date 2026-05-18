from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file="env", extra="ignore", env_ignore_empty=True)

    app_env: str = "dev"
    app_host: str = "127.0.0.1"
    app_port: int = 8080

    database_url: str = "sqlite:///./data/app.db"

    apisports_key: str = ""
    apisports_season: int = 2026
    apisports_league_id: int | None = None

    # Admin (para disparar sync jobs sin exponerlos públicamente)
    admin_key: str = ""  # env: ADMIN_KEY

    # Supabase Auth
    supabase_url: str = ""           # ej: https://xxxx.supabase.co
    supabase_jwt_secret: str = ""    # Project Settings → API → JWT Secret

    # CORS (solo relevante en producción; separar varios orígenes con coma)
    cors_origins: str = ""           # ej: https://mifrontend.com,https://api.mifrontend.com

    google_play_service_account_json: str = ""
    google_play_package_name: str = ""

    apple_app_bundle_id: str = ""
    apple_app_issuer_id: str = ""
    apple_app_key_id: str = ""
    apple_app_private_key_p8: str = ""


settings = Settings()

