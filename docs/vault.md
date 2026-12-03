# Vault: a key per workspace

`tripaulx.vault` gives every workspace its own key to encrypt sensitive fields
(documents, bank details, certificates) and its own pepper for blind indexes.
A leak of one workspace's key exposes that workspace only, and one key can be
rotated without touching the others.

Portuguese version: [pt-BR/vault.md](pt-BR/vault.md).

## How the keys are kept

- Each workspace has a **data key** and a **search pepper**, 32 random bytes
  each, created with the workspace.
- They are stored in the public schema **wrapped** (AES-256-GCM) by
  `VAULT_MASTER_KEY`. The master key lives only in the environment, never in
  the database. The workspace and the version are the associated data of the
  wrap: a wrapped key moved to another row does not unwrap.
- Without `VAULT_MASTER_KEY` a key is derived from `SECRET_KEY`, for
  development only. The template's `prod.py` refuses to start without a real
  one, and `./start setup` generates it locally.

## Encrypting a field

```python
from tripaulx.vault.fields import EncryptedTextField
from tripaulx.vault.services import blind_index


class Company(BaseModel):
    tax_id = EncryptedTextField(blank=True, default="")
    tax_id_index = models.CharField(max_length=64, blank=True, db_index=True)

    def save(self, *args, **kwargs):
        digits = "".join(ch for ch in self.tax_id if ch.isdigit())
        self.tax_id_index = blind_index(digits)
        super().save(*args, **kwargs)


Company.objects.filter(tax_id_index=blind_index("12345678000190"))
```

- The field encrypts on save and decrypts on read with the key of the schema
  the connection is on. Use it in apps installed in the workspace schemas; the
  public schema has no workspace key and refuses. For personal data use the
  fields of `tripaulx.vault.pii` instead: they also work in the public schema
  (platform key) and compare lookups through their index ([privacy](privacy.md)).
- The stored value is `tv1.<version>.<base64>`: AES-256-GCM with the workspace
  schema as associated data. It only decrypts in the workspace that wrote it.
  With `context=` (`encrypt(value, context="table|column")`) the value is
  `tv2` and the context joins the associated data: it only decrypts with the
  same context. Personal fields bind every value to their table and column.
- An encrypted column cannot be filtered on. Keep a blind index next to it:
  an HMAC-SHA256 of the **normalized** value under the workspace's pepper.
  Equal values match inside one workspace; nothing matches across workspaces.
- A value that does not decrypt (another workspace, a forged value, a missing
  key) raises `VaultError`. It never becomes an empty value.

The same functions work without a model field:
`encrypt(value)`, `decrypt(token)` and `blind_index(value)`, each with an
optional `schema=`.

## Rotating a workspace key

```bash
uv run python manage.py rotate_workspace_key --schema acme
```

A new version encrypts new values; older versions stay to decrypt what they
encrypted. The pepper is kept, so blind indexes stay valid.
`manage.py encrypt_personal_data --reencrypt --schema acme` rewrites the
personal data of that schema under the new version, to retire a leaked key.

The public schema's personal data uses a key of the reserved scope
`@platform` (`@` is never valid in a schema name): rotate it with
`rotate_workspace_key --schema @platform`.

## Changing the master key

1. `manage.py generate_vault_key` prints a new key.
2. Move the current key to `VAULT_PREVIOUS_MASTER_KEYS` and set the new one in
   `VAULT_MASTER_KEY`.
3. `manage.py rewrap_workspace_keys` wraps every workspace key with the new
   master key.
4. Remove the former key from `VAULT_PREVIOUS_MASTER_KEYS`.

Keep the master key outside the server too (a password manager). Losing it
loses every value encrypted with a workspace key.

## Admin

The admin of the public schema lists the key versions of each workspace,
read-only, without the key material. Keys cannot be added, changed or deleted
by hand: deleting one would destroy every value it encrypted.

## Fields encrypted before 0.7

`tripaulx.core.crypto` (one key for the whole deploy, `FIELD_ENCRYPTION_KEY`)
still encrypts the SDK's own secrets (TOTP, provider API keys, Mailgun). Use
the vault for data that belongs to a workspace.
