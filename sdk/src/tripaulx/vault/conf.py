"""Defaults for the vault, overridable through ``settings.TRIPAULX``."""

from tripaulx.core.conf import AppSettings

app_settings = AppSettings(
    {
        # Master key that wraps every workspace key: 32 bytes, url-safe
        # base64 (``manage.py generate_vault_key``). Empty derives one from
        # SECRET_KEY, for development only; production must set it.
        "VAULT_MASTER_KEY": "",
        # Former master keys, still accepted to unwrap while
        # ``rewrap_workspace_keys`` moves every key to the current one.
        "VAULT_PREVIOUS_MASTER_KEYS": (),
    }
)
