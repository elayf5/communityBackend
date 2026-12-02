from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    env: str = "development"  # development | test | production
    database_url: str = "postgresql+psycopg://communitea:communitea@localhost:5432/communitea"

    # "cognito" (real JWT verification) or "dev" (local fake tokens, never in production)
    auth_mode: str = "cognito"
    cognito_region: str = ""
    cognito_user_pool_id: str = ""
    cognito_app_client_id: str = ""
    # Comma-separated emails that are always treated as admin (verified emails only).
    admin_emails: str = ""

    cors_origins: str = "http://localhost:5173"

    # Product image uploads (S3 + CloudFront)
    s3_bucket: str = ""
    s3_region: str = ""
    cdn_base_url: str = ""

    low_stock_threshold: int = 5
    timezone: str = "Asia/Jerusalem"  # used for "today" on the admin dashboard

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def admin_email_set(self) -> set[str]:
        return {e.strip().lower() for e in self.admin_emails.split(",") if e.strip()}

    @property
    def cognito_issuer(self) -> str:
        return f"https://cognito-idp.{self.cognito_region}.amazonaws.com/{self.cognito_user_pool_id}"

    @property
    def cognito_jwks_url(self) -> str:
        return f"{self.cognito_issuer}/.well-known/jwks.json"


@lru_cache
def get_settings() -> Settings:
    return Settings()


def validate_settings(s: Settings) -> None:
    """Fail fast on unsafe or incomplete configuration."""
    if s.auth_mode not in ("cognito", "dev"):
        raise RuntimeError("AUTH_MODE must be 'cognito' or 'dev'")
    if s.auth_mode == "dev" and s.env == "production":
        raise RuntimeError("AUTH_MODE=dev is not allowed when ENV=production")
    if s.auth_mode == "cognito" and not (
        s.cognito_region and s.cognito_user_pool_id and s.cognito_app_client_id
    ):
        raise RuntimeError(
            "Cognito is not configured: set COGNITO_REGION, COGNITO_USER_POOL_ID and "
            "COGNITO_APP_CLIENT_ID (or use AUTH_MODE=dev for local development)"
        )
