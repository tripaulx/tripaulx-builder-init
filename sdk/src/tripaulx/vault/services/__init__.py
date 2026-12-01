"""Public API of the vault: encrypt, decrypt and blind-index per workspace."""

from .cipher import blind_index, decrypt, encrypt
from .errors import VaultError

__all__ = ["VaultError", "blind_index", "decrypt", "encrypt"]
