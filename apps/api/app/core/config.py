from functools import lru_cache

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_JWT_DEFAULT = "dev-only-jwt-secret-key-change-in-production-32chars"
_DEV_ENC_DEFAULT = "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY="


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_ENV: str = "development"
    APP_NAME: str = "MY CONNECT"
    PUBLIC_BASE_URL: str = "http://localhost:8000"
    FRONTEND_URL: str = "http://localhost:3000"
    CORS_ORIGINS: str = (
        "http://localhost:3000,http://127.0.0.1:3000,http://localhost:3010,http://127.0.0.1:3010"
    )
    TRUSTED_PROXY_IPS: str = "127.0.0.1,::1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16"

    JWT_SECRET_KEY: str = _DEV_JWT_DEFAULT
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_EXPIRE_MINUTES: int = 15
    JWT_REFRESH_EXPIRE_DAYS: int = 7

    # Base64url 32-byte key for AES-256-GCM credential encryption
    TELEPHONY_ENCRYPTION_KEY: str = _DEV_ENC_DEFAULT

    DB_SSL: bool = False
    DATABASE_URL: str = "mysql+asyncmy://myconnect:myconnect_pass@localhost:3307/myconnect"
    SYNC_DATABASE_URL: str = "mysql+pymysql://myconnect:myconnect_pass@localhost:3307/myconnect"
    TEST_DATABASE_URL: str = "mysql+asyncmy://myconnect:myconnect_pass@localhost:3307/myconnect_test"

    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/1"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/2"

    S3_ENDPOINT_URL: str = "http://localhost:9000"
    S3_ACCESS_KEY: str = "myconnect_minio"
    S3_SECRET_KEY: str = "myconnect_minio_secret"
    S3_BUCKET_RECORDINGS: str = "myconnect-recordings"
    S3_REGION: str = "ap-south-1"
    LOCAL_STORAGE_FALLBACK_DIR: str = "./local_recordings"

    TELEPHONY_PROVIDER: str = "simulator"
    ALLOW_SIMULATED_TELEPHONY: bool = True
    EXOTEL_ALLOWED_IPS: str = ""
    EXOTEL_ACCOUNT_SID: str = ""
    EXOTEL_API_KEY: str = ""
    EXOTEL_API_TOKEN: str = ""
    EXOTEL_SUBDOMAIN: str = "api.exotel.com"
    EXOTEL_FLOW_ID: str = ""
    EXOTEL_CALLER_ID: str = ""
    RATE_LIMIT_LOGIN_PER_MIN: int = 30

    # AI Lead-Calling Agent & Sarvam AI settings
    AI_AGENT_GLOBAL_ENABLED: bool = True
    AI_PROVIDER: str = "mock"
    AI_REQUEST_TIMEOUT: float = 15.0
    SARVAM_API_KEY: str = ""
    SARVAM_BASE_URL: str = "https://api.sarvam.ai"
    SARVAM_CHAT_MODEL: str = "sarvam-105b"
    SARVAM_STT_MODEL: str = "saaras:v3"
    SARVAM_TTS_MODEL: str = "bulbul:v3"
    GROQ_API_KEY: str = ""
    GROQ_BASE_URL: str = "https://api.groq.com/openai/v1"
    GROQ_CHAT_MODEL: str = "openai/gpt-oss-20b"
    GEMINI_API_KEY: str = ""
    AI_DEFAULT_MAX_ATTEMPTS_PER_LEAD: int = 3
    AI_DEFAULT_COOLDOWN_MINUTES: int = 60

    # Tone AI voice platform settings (server-side only; env prefix: tone_test_ / tone_live_)
    TONE_VOICE_ENABLED: bool = False
    TONE_API_KEY: str = ""
    TONE_ENVIRONMENT: str = "test"
    TONE_BASE_URL: str = "https://api.usetone.ai"
    TONE_WS_AUTH_SECRET: str = ""
    TONE_DEFAULT_NUMBER_ID: str = ""
    TONE_CALL_TOKEN_TTL_SECONDS: int = 180
    TONE_REQUEST_TIMEOUT: float = 15.0

    # Twilio Programmable Voice + Media Streams
    TWILIO_ACCOUNT_SID: str = ""
    TWILIO_AUTH_TOKEN: str = ""
    TWILIO_PHONE_NUMBER: str = ""

    @field_validator("TONE_ENVIRONMENT")
    @classmethod
    def _validate_tone_environment(cls, v: str) -> str:
        normalized = v.strip().lower()
        if normalized not in ("test", "live"):
            raise ValueError("TONE_ENVIRONMENT must be 'test' or 'live'")
        return normalized

    @field_validator("TONE_API_KEY", "TONE_WS_AUTH_SECRET", "TONE_DEFAULT_NUMBER_ID")
    @classmethod
    def _clean_tone_key(cls, v: str) -> str:
        return v.strip()

    @field_validator("TONE_CALL_TOKEN_TTL_SECONDS")
    @classmethod
    def _validate_tone_token_ttl(cls, v: int) -> int:
        if not (30 <= v <= 900):
            raise ValueError("TONE_CALL_TOKEN_TTL_SECONDS must be between 30 and 900")
        return v

    @field_validator("TONE_REQUEST_TIMEOUT")
    @classmethod
    def _validate_tone_timeout(cls, v: float) -> float:
        if v <= 0 or v > 60:
            raise ValueError("TONE_REQUEST_TIMEOUT must be > 0 and <= 60 seconds")
        return float(v)

    @field_validator("CORS_ORIGINS")
    @classmethod
    def _clean_cors(cls, v: str) -> str:
        return ",".join(part.strip() for part in v.split(",") if part.strip())

    @model_validator(mode="after")
    def _validate_prod_secrets(self) -> "Settings":
        if self.APP_ENV not in ("development", "test"):
            if (
                self.JWT_SECRET_KEY == _DEV_JWT_DEFAULT
                or len(self.JWT_SECRET_KEY) < 32
                or "replace-with" in self.JWT_SECRET_KEY
            ):
                raise ValueError(
                    "Production requires a strong non-default JWT_SECRET_KEY (>=32 chars)"
                )
            if (
                self.TELEPHONY_ENCRYPTION_KEY == _DEV_ENC_DEFAULT
                or "replace-with" in self.TELEPHONY_ENCRYPTION_KEY
            ):
                raise ValueError("Production requires a unique TELEPHONY_ENCRYPTION_KEY")
            if self.DATABASE_URL.startswith("sqlite") or self.SYNC_DATABASE_URL.startswith(
                "sqlite"
            ):
                raise ValueError(
                    "Production cannot use SQLite; configure a MySQL/TiDB connection URL"
                )
            if self.TONE_VOICE_ENABLED:
                if not self.TONE_API_KEY:
                    raise ValueError(
                        "TONE_API_KEY is required in production when TONE_VOICE_ENABLED=true"
                    )
                if not self.TONE_WS_AUTH_SECRET:
                    raise ValueError(
                        "TONE_WS_AUTH_SECRET is required in production when TONE_VOICE_ENABLED=true"
                    )
                if self.TONE_WS_AUTH_SECRET == self.JWT_SECRET_KEY:
                    raise ValueError(
                        "TONE_WS_AUTH_SECRET must be distinct from JWT_SECRET_KEY in production"
                    )
                if not self.TONE_BASE_URL.strip().lower().startswith("https://"):
                    raise ValueError("TONE_BASE_URL must use HTTPS in production")
        if self.TONE_API_KEY:
            expected_prefix = "tone_test_" if self.TONE_ENVIRONMENT == "test" else "tone_live_"
            if not self.TONE_API_KEY.startswith(expected_prefix):
                raise ValueError(
                    "TONE_API_KEY prefix does not match TONE_ENVIRONMENT "
                    "(expected 'tone_test_' for test or 'tone_live_' for live)"
                )
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        origins = [o.strip().rstrip("/") for o in self.CORS_ORIGINS.split(",") if o.strip()]
        if self.FRONTEND_URL:
            fe = self.FRONTEND_URL.strip().rstrip("/")
            if fe and fe not in origins:
                origins.append(fe)
        return origins

    @property
    def exotel_allowed_ip_list(self) -> list[str]:
        return [ip.strip() for ip in self.EXOTEL_ALLOWED_IPS.split(",") if ip.strip()]

    @property
    def trusted_proxy_ip_list(self) -> list[str]:
        return [ip.strip() for ip in self.TRUSTED_PROXY_IPS.split(",") if ip.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
