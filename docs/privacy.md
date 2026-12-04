# Personal data: encrypted at rest, found by blind indexes

The SDK never stores the personal data of a person in clear text: e-mail
addresses, names, document numbers (tax ids), birth dates, IP addresses, user
agents, device labels and the free text people type. Each value is encrypted
with a key of the vault, and the values that must be looked up get a **blind
index** next to them. API clients see the same fields, in clear, as before.

Portuguese version: [pt-BR/privacy.md](pt-BR/privacy.md). The full design,
with every decision, is in [design/pii-encryption.md](design/pii-encryption.md).

## Which key protects what

| Where the row lives | Encrypted with | Indexed with |
|---|---|---|
| A workspace schema (its users, invitations, devices, backlog, AI usage) | the **workspace data key** of the vault | the **workspace pepper** of the vault |
| The public schema (central login, seats, audit trail, users of the public schema) | the **platform key**: a vault key of the reserved scope `@platform` | the **global pepper**, `APP_PII_INDEX_PEPPER` |

- Both vault keys are stored wrapped by `APP_VAULT_MASTER_KEY` (see
  [vault](vault.md)). A value encrypted in one workspace never decrypts in
  another, nor in the public schema.
- The global pepper is the only key that matches one person across
  workspaces (the central login lists every workspace of an address). It lives
  in the environment, never in the database, and never indexes workspace data.
- Public data is encrypted with the vault, not with `APP_FIELD_ENCRYPTION_KEY`:
  that key returns an empty value when a value does not decrypt (right for a
  secret, wrong for an e-mail, which could be saved back empty or create a
  duplicate account), and it has no versions to rotate. The vault has both.
- `APP_FIELD_ENCRYPTION_KEY` keeps protecting the SDK's secrets (TOTP seeds,
  provider API keys); `APP_FILE_ENCRYPTION_KEY` keeps protecting files.

## What is stored, and how

| Data | Stored as |
|---|---|
| User `email` | encrypted + `email_index`, unique per schema (case-insensitive) |
| User `first_name`, `last_name`, `display_name`, `birth_date` | encrypted, no index |
| User `tax_id` | normalized (letters and digits), encrypted + `tax_id_index`, unique per schema |
| Invitation e-mail and name, trusted device label/IP/agent, session device name/IPs/agent, passkey name, recovery code label | encrypted (the invitation e-mail is indexed) |
| Installation id of a native app (sessions, trusted devices; central sessions, trusted browsers and passes) | a blind index only (`installation`; workspace scope, or platform scope in the central tables): the id itself is never stored |
| Device keys and App Attest keys of native apps (`AuthSession.device_key`, `AttestedKey`) | public keys in clear (not secret, they identify a device only to this server); the App Attest key's installation as a blind index. An attestation challenge is cached with a hash of the installation id, for minutes |
| Central codes, sessions, trusted browsers, e-mail proofs, entry passes | the **global index of the e-mail only**: the address is not kept; IPs and agents encrypted |
| Staff actor of an entry pass, audit actor, partner seat e-mails, who created a client | encrypted + global index |
| Audit `detail` and IP | encrypted |
| Backlog request text, page, context, sender name; outside notice addresses | encrypted (addresses indexed, also by domain) |
| AI prompts, input, output, raw response, errors, actor labels | encrypted |
| Agent runs in the database task queue (`django_tasks_db_dbtaskresult`) | input, context and result sealed with the workspace key; finished rows deleted after `AI_TASK_RESULT_RETENTION_HOURS` |
| Cache keys (throttles, central limits) | a hash of the IP or of the e-mail index, never the value |
| Object storage keys | `<prefix>/<random hex>.<ext>`: the file name is not in the key |

Kept in clear on purpose: workspace names (an organization, not a person;
a sole proprietor's workspace may carry a name, which is the documented
exception), the system sender of e-mails, and AI configuration written by
admins (agent and skill descriptions and instructions, version notes).

Each value is encrypted for **its own column**: the table and the column are
bound into the ciphertext (format `tv2`), so a value copied by SQL to another
column, table or workspace does not decrypt. Renaming the table or the column
of a personal field therefore needs a data migration that decrypts and
encrypts its values again.

## How lookups work

A blind index is `HMAC-SHA256(pepper, purpose ‖ 0x1F ‖ normalized value)`. The
e-mail is normalized with NFKC, trimmed and case-folded, and its domain is
taken as mail is delivered to it (IDNA: invisible characters such as a soft
hyphen are dropped), so the index ignores case; a tax id keeps letters and
digits in upper case.

```python
User.objects.get(email="Ana@Example.com")  # compares email_index
User.objects.filter(email__iexact=address)  # same
User.objects.filter(email__in=[a, b])  # same, one index per value
User.objects.by_email(address)  # the explicit helper
```

- `exact`, `iexact` and `in` on a personal field with an index compare on the
  index column, so `authenticate`, `get_by_natural_key`, unique validation,
  `createsuperuser` and the password reset form keep working.
- Every other lookup (`icontains`, `startswith`, `gt`...) on a personal field
  raises `FieldError`: it fails loudly, never with silently empty results.
- Ordering by a personal field in the database orders ciphertexts: sort in
  Python after reading. The SDK's lists (members, seats, the people picker) do.
- The admin finds rows by the **exact** value (`PersonalDataAdminMixin`),
  never by a fragment, and never sorts personal columns. Its history stores
  `"<verbose name> #<pk>"` instead of `str(obj)`.
- During a rotation of the global pepper, lookups try the current and the
  previous peppers.

## Personal fields in your project

```python
from tripaulx.vault.pii.fields import (
    BlindIndexField,
    PersonalEmailField,
    PersonalTextField,
)


class Contact(BaseModel):
    email = PersonalEmailField(index="email_index")
    email_index = BlindIndexField(source="email", purpose="email")
    phone = PersonalTextField(max_length=32, blank=True)
```

- Fields: `PersonalTextField`, `PersonalEmailField`, `PersonalDateField`,
  `PersonalIPField`, `PersonalJSONField`, and `BlindIndexField` (computed on
  save from its source). `scope="platform"` keeps a field of a public-only
  model on the platform key even when read from a workspace.
- `QuerySet.update()` and `bulk_update()` skip `save()`: when they change a
  personal field, set its index too. `save(update_fields=[...])` naming a
  source must name its index (`index_update_fields` does it).
- An index that must outlive its value (a retention rule empties the value,
  the index stays) takes `BlindIndexField(..., keep_without_source=True)`.
- New index columns have a database default (`db_default=""`), so the
  previous release keeps inserting rows during a rolling deploy.
- A migration that turns existing columns into personal fields adds a data
  migration after it:
  `RunPython(encrypt_model("app", "Model"), decrypt_model("app", "Model"))`
  from `tripaulx.vault.pii.migration_ops` (batches, idempotent, reversible).
- Tax ids are checked by the callables listed in `PII_TAX_ID_VALIDATORS`
  (`APP_PII_TAX_ID_VALIDATORS`), e.g. `tripaulx.vault.pii.validators.br_cpf`.
- Never log a user object, a name or a request body: names cannot be caught
  by a pattern.

## Existing data

Each SDK app has a data migration named `encrypt_personal_data`
(`tpsdk_central 0006`, `tpsdk_tenants 0005`, `tpsdk_partners 0003`,
`tpsdk_accounts 0004`, `tpsdk_backlog 0003`, `tpsdk_ai 0003`), and the
project's `users` app gets `0003_encrypt_personal_data` from the template.
`migrate_schemas` runs them in the public schema and in every workspace.

- They work in batches of 500 rows, each in its own transaction, and skip
  what is already encrypted: a stopped migration resumes, and running one
  twice changes nothing.
- Two rows that would share a unique index (two users of one schema whose
  e-mails differ only by case, two active seats of one client) stop the
  migration **before** anything is written, with the ids of the rows (never
  the values). Merge them, then migrate again.
- Reversible, except one part: the e-mails of the central tables become their
  index and the address is emptied. The reverse leaves them as they are; those
  rows expire anyway, and a person proves the e-mail again at the next login.

`manage.py encrypt_personal_data`:

| Option | What it does |
|---|---|
| `--pending` (default) | encrypt what is still clear, fill missing indexes, move central e-mails to their index and redact old admin history, in every schema. The template's entrypoint runs it after `migrate_schemas`, for rows the previous release wrote during a rolling deploy |
| `--check` | count clear values, missing and stale indexes; fail if there is any |
| `--reencrypt` | write every value again under the active key version (after `rotate_workspace_key`) |
| `--schema <s>` | only that schema (repeatable; `public` is the public schema) |

Backups taken before the upgrade still hold clear values: let them expire on
the schedule below, or delete them.

## Rotation

| What | How |
|---|---|
| Master key | `generate_vault_key`, previous keys, `rewrap_workspace_keys` ([vault](vault.md)) |
| A workspace key, or the platform key | `rotate_workspace_key --schema <s>` (`--schema @platform` for the platform key). Old values keep decrypting with their version; `encrypt_personal_data --reencrypt --schema <s>` rewrites them (to retire a leaked key; for the platform key, `--schema @platform` or `--schema public`: both visit the public schema) |
| Global pepper | 1. `generate_pii_pepper`. 2. Move the current value to `APP_PII_PREVIOUS_INDEX_PEPPERS`, set the new one in `APP_PII_INDEX_PEPPER`, deploy (lookups try both, writes use the new one). 3. Right after it, `reindex_personal_data --global`: every index with an encrypted copy is recomputed, and e-mail proofs from the account they point at. 4. Codes, sessions, passes and trusted browsers keep only an index: they expire. Remove the previous pepper after `CENTRAL_DEVICE_MAX_AGE` (30 days) |
| A workspace pepper | kept across rotations by the vault; `reindex_personal_data --schema <s>` recomputes a schema's indexes |

Losing `APP_VAULT_MASTER_KEY` loses every e-mail, so nobody can log in again:
keep it, and the pepper, outside the server too (a password manager). Losing
the pepper alone is recoverable: set a new one and run `reindex_personal_data`.
Production refuses to start when a previous pepper is malformed or repeats
the current one.

## Retention and purge

`manage.py purge_personal_data [--dry-run] [--schema <s>]` applies the rules
each app declares in its `personal_data.py`. Schedule it daily (the template's
deployment guide has a cron line); the task
`tripaulx.vault.tasks.purge.purge_personal_data` does the same.

| Data | Setting (`TRIPAULX`) | Default | Action |
|---|---|---|---|
| Expired central sessions and trusted browsers | `CENTRAL_RETENTION_DAYS` | 0 | deleted that many days after expiry (the login also deletes them) |
| Central codes, entry passes | — | 1 day after expiry | deleted |
| Expired, switched off or removed trusted devices | `TRUSTED_DEVICE_RETENTION_DAYS` | 30 | deleted |
| Sessions revoked, past their maximum age or idle-expired | `SESSION_RETENTION_DAYS` | 30 | deleted (`accounts.auth_sessions`) |
| Accepted, revoked or expired invitations | `INVITATION_RETENTION_DAYS` | 90 | deleted |
| Pending-invitation hints of the central login (global e-mail index only) | — | at expiry (removed at once on accept, revoke or replace) | deleted (`central.invitations`) |
| Outside notice addresses never confirmed | `BACKLOG_PENDING_NOTICE_RETENTION_DAYS` | 30 | deleted |
| IP of an audit event | `AUDIT_IP_RETENTION_DAYS` | 180 | emptied; the event stays |
| Actor e-mail and detail of an audit event | `AUDIT_ACTOR_RETENTION_DAYS` | 0 (keep) | emptied; the actor's index stays, so the trail is still attributable to an exact address without showing it |
| AI usage content | each workspace's AI retention days | — | cleared (`ai_purge_content`) |
| Finished agent runs in the database task queue | `AI_TASK_RESULT_RETENTION_HOURS` | 24 | deleted (their content was sealed) |

IP addresses are encrypted, not truncated: a truncated address loses its use
for abuse investigation and is still personal data under the LGPD. The
retention removes them once that use is over.

## Logs

`tripaulx.core.logs.redaction.RedactSecretsFilter` masks credentials, e-mail
addresses (the domain stays, useful for investigation), CPF/CNPJ (formatted or bare), IPv4/IPv6 addresses and tokens in `key=value`
pairs, in the message **and** in the formatted exception and stack (an SMTP
error carrying the recipient). A test runs the login, central, invitation and
audit flows and checks that no seeded e-mail, name, tax id or token reaches
the logs. Database errors only show ciphertexts or indexes. The AI runtime
logs a failure by its class and stack frames, never its message, which may
echo the input or the answer.

gunicorn's access log does not pass through Django's logging. The template's
entrypoint gives it a format without the client address, the user agent and
the referer, with the path but not the query string (an invitation link
carries a token): `%(t)s "%(m)s %(U)s" %(s)s %(b)s %(L)s`. Keep it that way
if you change the command.

## LGPD notes

- **Minimization:** the central login keeps an index, not the address; cache
  keys hold hashes; file names stay out of object keys.
- **Retention:** the table above, plus your backup policy.
- **Security:** encryption at rest per workspace, keys outside the database,
  rotation without downtime, redacted logs.
- **Out of scope:** a "forget this person" command that erases one address
  across every schema; today the workspace removes the account, and the
  retention rules remove the rest.
