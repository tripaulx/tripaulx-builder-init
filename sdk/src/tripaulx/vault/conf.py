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
        # Global pepper of the blind indexes of personal data in the public
        # schema (``manage.py generate_pii_pepper``): the only key that
        # matches one person across workspaces. 32 bytes, url-safe base64.
        # Empty derives one from SECRET_KEY, for development only.
        "PII_INDEX_PEPPER": "",
        # Former global peppers: lookups still try them while
        # ``reindex_personal_data --global`` moves every index to the new one.
        "PII_PREVIOUS_INDEX_PEPPERS": (),
        # Dotted paths of callables ``(normalized_tax_id) -> None`` raising
        # ``ValidationError``, e.g. "tripaulx.vault.pii.validators.br_cpf".
        # Empty accepts any document of 3 to 32 letters or digits.
        "PII_TAX_ID_VALIDATORS": (),
    }
)
