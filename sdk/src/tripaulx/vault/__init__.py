"""Vault: a data key and a search pepper per workspace.

Each workspace gets its own key to encrypt its sensitive fields and its own
pepper for blind indexes (searching an encrypted value without decrypting
it). Both are stored wrapped by a master key that lives only in the
environment (``VAULT_MASTER_KEY``), never in the database. Ciphertexts are
bound to their workspace: one copied into another workspace does not decrypt
there. See ``docs/vault.md``.
"""
