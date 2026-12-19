"""Environment configuration. No usable credentials are committed to the repository."""
from functools import lru_cache
from typing import Literal
from urllib.parse import urlparse
from cryptography.fernet import Fernet
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file='.env', extra='ignore', case_sensitive=False)
    app_env: Literal['development', 'test', 'production'] = 'development'
    public_base_url: str = 'http://localhost:8000'
    app_secret: str
    field_encryption_key: str
    database_url: str = 'sqlite:///./var/dev.db'
    migration_database_url: str = ''
    redis_url: str = ''
    secure_cookies: bool = False
    session_hours: int = Field(default=12, ge=1, le=168)
    run_inline_worker: bool = False
    worker_interval_seconds: float = Field(default=5.0, ge=0.5, le=300)
    event_bus: Literal['database', 'kafka'] = 'database'
    kafka_bootstrap_servers: str = 'kafka:9092'
    kafka_topic: str = 'growmoretrading.events.v1'
    kafka_security_protocol: str = 'PLAINTEXT'
    kafka_sasl_mechanism: str = 'PLAIN'
    kafka_sasl_username: str = ''
    kafka_sasl_password: str = ''
    email_backend: Literal['smtp', 'resend', 'memory'] = 'smtp'
    email_from: str = 'Growmoretrading Demo <onboarding@growmoretrading.example>'
    smtp_host: str = 'localhost'
    smtp_port: int = Field(default=1025, ge=1, le=65535)
    smtp_username: str = ''
    smtp_password: str = ''
    smtp_starttls: bool = False
    resend_api_key: str = ''
    bootstrap_admin_email: str = 'admin@example.com'
    bootstrap_admin_password: str = ''
    market_data_provider: Literal['demo', 'http'] = 'demo'
    market_data_url: str = ''
    market_data_api_key: str = ''
    quote_max_age_seconds: int = Field(default=20, ge=1, le=300)
    ai_provider: Literal['offline', 'openai'] = 'offline'
    openai_api_key: str = ''
    openai_model: str = ''
    ai_daily_limit: int = Field(default=20, ge=1, le=1000)
    initial_paper_cash: int = Field(default=1000000, ge=100, le=1000000000)

    @model_validator(mode='after')
    def validate_settings(self):
        if len(self.app_secret) < 32 or self.app_secret.startswith('CHANGE'):
            raise ValueError('APP_SECRET must be a fresh random secret of at least 32 characters. Run scripts/configure.py.')
        try:
            Fernet(self.field_encryption_key.encode())
        except Exception as exc:
            raise ValueError('FIELD_ENCRYPTION_KEY must be a Fernet key. Run scripts/configure.py.') from exc
        origin = urlparse(self.public_base_url)
        if origin.scheme not in ('http', 'https') or not origin.netloc or origin.path not in ('', '/') or origin.query or origin.fragment or origin.username or origin.password:
            raise ValueError('PUBLIC_BASE_URL must be an origin such as https://example.com (no path).')
        self.public_base_url = self.public_base_url.rstrip('/')
        if self.ai_provider == 'openai' and (not self.openai_api_key or not self.openai_model):
            raise ValueError('OpenAI mode requires OPENAI_API_KEY and OPENAI_MODEL.')
        if self.email_backend == 'resend' and not self.resend_api_key:
            raise ValueError('RESEND_API_KEY is required for the resend mail backend.')
        if self.email_backend == 'memory' and self.app_env != 'test':
            raise ValueError('The memory mail backend is reserved for automated tests.')
        if self.market_data_provider == 'http' and not self.market_data_url.startswith('https://'):
            raise ValueError('A licensed market-data gateway must use HTTPS.')
        if self.app_env == 'production':
            if origin.scheme != 'https' or not self.secure_cookies:
                raise ValueError('Public deployments require HTTPS and SECURE_COOKIES=true.')
            if not self.database_url.startswith(('postgres://', 'postgresql://', 'postgresql+psycopg://')):
                raise ValueError('Public deployments require PostgreSQL, not SQLite.')
            if self.email_backend == 'smtp' and not self.smtp_starttls:
                raise ValueError('Public SMTP must use STARTTLS; free Render demos should use resend.')
        return self

@lru_cache
def get_settings() -> Settings:
    return Settings()
