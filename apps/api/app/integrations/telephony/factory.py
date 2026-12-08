from app.core.config import get_settings
from app.core.crypto import decrypt_secret
from app.core.errors import ValidationDomainError
from app.integrations.telephony.base import TelephonyProvider
from app.integrations.telephony.exotel import ExotelProvider
from app.integrations.telephony.simulator import SimulatedTelephonyProvider
from app.models.telephony import TelephonyConfig


def get_telephony_provider(config: TelephonyConfig) -> TelephonyProvider:
    settings = get_settings()
    if config.provider_type == "exotel":
        aad = f"myconnect:telephony:org:{config.organization_id}"
        api_key = decrypt_secret(config.exotel_api_key_encrypted, associated_data=aad)
        api_token = decrypt_secret(config.exotel_api_token_encrypted, associated_data=aad)
        return ExotelProvider(
            account_sid=config.exotel_account_sid or "",
            api_key=api_key,
            api_token=api_token,
            region=config.exotel_region,
            subdomain=config.exotel_subdomain,
        )

    if not settings.ALLOW_SIMULATED_TELEPHONY:
        raise ValidationDomainError("Simulated telephony provider is disabled in this environment")
    return SimulatedTelephonyProvider()
