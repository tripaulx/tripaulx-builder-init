# Design: personal data encrypted at rest

Portuguese version: [../pt-BR/design/pii-encryption.md](../pt-BR/design/pii-encryption.md).

Status: stages A, B and C implemented (unreleased). Scope:
`tripaulx-sdk` (`sdk/src/tripaulx`), the template and the example project.
Goal: **no personal data of a person is stored in clear text by the SDK**.
Lookups go through blind indexes, clients keep receiving clear values through
the same API shapes.

Personal data here means: e-mail addresses, names, document numbers (tax ids),
birth dates, IP addresses, user agents, device labels and free text a person
typed (which may hold any of the former).

## 1. Decisions

| # | Decision |
|---|---|
| D1 | One new package, `tripaulx.vault.pii`, holds the primitives: normalization, indexes, model fields, lookups, an admin mixin. Logic that walks tables (backfill, reindex, purge) lives in `tripaulx.vault.services.personal_data`. Nothing new outside the vault holds crypto code. |
| D2 | **Workspace schemas** encrypt with the workspace data key of the vault and index with the workspace pepper (both exist today). |
| D3 | **Public schema** encrypts with a vault key of a reserved scope `@platform` (a `WorkspaceKey` row, wrapped by `VAULT_MASTER_KEY`). `@` is never valid in a schema name, so it cannot collide. Not `FIELD_ENCRYPTION_KEY`: its `decrypt` returns `""` on failure (right for secrets, wrong for an e-mail: a blanked value can be saved back or create a duplicate account), it has no versions and no associated data. The vault gives versions, rotation, re-wrapping and one ciphertext format (`tv1`, and `tv2` when bound to a column). |
| D4 | **Public schema** indexes with a **global pepper** from the environment, `APP_PII_INDEX_PEPPER` (32 random bytes, url-safe base64), plus `APP_PII_PREVIOUS_INDEX_PEPPERS` for rotation. It is the only key that correlates one person across workspaces. It is never the pepper of a workspace, and a workspace pepper never indexes public data. Env instead of a vault row: the central login reads it on every request (no DB read), and it rotates independently of the master key. |
| D5 | Model fields keep their names. `PersonalTextField(index="email_index")` encrypts on save, decrypts on read, and **rewrites `exact`, `iexact` and `in` lookups into a comparison on the index column**. So `get_by_natural_key`, `ModelBackend`, `validate_unique`, `createsuperuser` and `PasswordResetForm` keep working unchanged. Any other lookup (`icontains`, `startswith`, ...) raises `FieldError`: it fails loudly, never with silently empty results. |
| D6 | `email` keeps `unique=True` (required by `auth.E003` for `USERNAME_FIELD` with the default backend). The constraint on the ciphertext column is redundant. The real guarantee is a partial `UniqueConstraint` on `email_index`. No settings change in existing projects. |
| D7 | Data only needed for correlation is stored as an **index only**: the central login never needs the clear address after the code is sent. Data shown to someone (seat lists, audit actor, device list) is stored as an **encrypted copy + index** (or encrypted only, when nobody searches it). |
| D8 | IPs and user agents are **encrypted** (not truncated) and bounded by **retention**. A truncated IP loses its value for abuse investigation and is still personal data under the LGPD. Encryption plus a short retention keeps the value while it is useful, then removes it. |
| D9 | Invitations stay in the **workspace scope** (key and pepper of the workspace), even though the platform creates owner invitations. Every read happens inside `schema_context`, and the central directory lists only proven accounts, never invitations. A global index can be added later without a data change. |
| D10 | Ordering by a personal field happens in Python after decryption. Admin searches by a personal field are exact matches through the index (`PersonalDataAdminMixin`). |
| D11 | Stored values do not change form. The e-mail keeps Django's `normalize_email` result (typed local part, lowercase domain). Only the index uses the strict normalization of §4. A migration encrypts the existing bytes as they are. |
| D12 | A column that becomes index-only is **emptied, not dropped**. Dropping a field needs explicit confirmation (CLAUDE.md), and is proposed for the next minor release. |
| D13 | No release between stages A, B and C. C carries the data migrations without which existing projects would have unindexed users. |

## 2. Key hierarchy

| Key | Lives in | Protects | Rotation |
|---|---|---|---|
| `VAULT_MASTER_KEY` | env | wraps every `WorkspaceKey` row, `@platform` included | `rewrap_workspace_keys` (exists) |
| Workspace data key (versioned) | `public.tpsdk_vault_workspacekey`, wrapped | personal data in that workspace schema | `rotate_workspace_key --schema <s>` (exists) |
| Workspace pepper | same row | blind indexes in that schema | kept across rotations (vault rule) |
| Platform data key `@platform` (versioned) | same table, `workspace_schema="@platform"` | personal data in public tables (users of the public schema included) | `rotate_workspace_key --schema @platform` |
| Global index pepper | env `APP_PII_INDEX_PEPPER` (+ previous) | indexes in public tables | §9 procedure |
| `FIELD_ENCRYPTION_KEY` (Fernet) | env | secrets only (Mailgun key, AI keys, TOTP). Unchanged. | — |
| `FILE_ENCRYPTION_KEY` | env | stored files. Unchanged. | — |

Scope resolution (`tripaulx.vault.pii.scope`):

| Field option | Connection on a workspace schema | Connection on `public` |
|---|---|---|
| `scope="auto"` (default; models in both lists, e.g. `User`) | workspace key + workspace pepper | `@platform` key + global pepper |
| `scope="platform"` (public-only models) | `@platform` key + global pepper (also when read from inside a workspace, e.g. `EntryPass` redeemed there) | same |

## 3. Primitives (`tripaulx.vault.pii`)

| Module | Content |
|---|---|
| `normalize.py` | `normalize_email`, `email_domain`, `normalize_name`, `normalize_tax_id` (the one rule set; `central.services.emails.normalize_email` delegates here) |
| `peppers.py` | `generate_pepper`, `validate_index_pepper` (prod settings), `current()`, `candidates()`; dev fallback derived from `SECRET_KEY`, as the vault does |
| `scope.py` | `PLATFORM = "@platform"`, `resolve(scope, connection)` |
| `index.py` | `index(value, purpose, scope)` → `HMAC-SHA256(pepper, purpose ‖ 0x1F ‖ normalized)` hex (64), `""` for empty; `candidates(...)` returns current and previous peppers for lookups |
| `crypto.py` | `encrypt(value, scope, context=)` / `decrypt(value, scope, context=)`: the vault cipher with the scope resolved from the connection, bound to `context` (`"<table>|<column>"`, format `tv2`); a value that is not a ciphertext is returned as is, a `tv1` one raises |
| `fields/` (package, imported as `tripaulx.vault.pii.fields`, the path migrations use) | `base.py`: `PersonalTextField(index=, scope=, normalize=)` and `PersonalEmailField` (e-mail validator and form field, `max_length=254`). `typed.py`: `PersonalDateField` (ISO text, Python `date`), `PersonalJSONField` (JSON → ciphertext). `blind.py`: `BlindIndexField(source=, purpose=, scope=)` (`CharField(64)`, `editable=False`, computed in `pre_save` from its source, so field order does not matter) and `index_update_fields(model, update_fields)` |
| `lookups.py` | `IndexedExact`, `IndexedIExact`, `IndexedIn` (compile to `<alias>.<index_col> IN (%s, ...)` over `candidates()`, index computed in `as_sql` with the connection's schema, so a lazy queryset evaluated in another schema is still right), `IsClear` (`__is_clear=True` → `<> '' AND !~ '<tv2 shape>'`, for backfill). `PersonalTextField.get_lookup` returns them (no registration in `apps.py`) |
| `validators.py` | tax-id validators loaded from `PII_TAX_ID_VALIDATORS`; ships an optional `br_cpf` check-digit validator, off by default |
| `admin.py` | `PersonalDataAdminMixin`: `pii_search = {"email": "email"}` (query path → purpose; an `email*` purpose skips terms without `@`) → exact search through the index; `sortable_by` without personal columns; `LogEntry.object_repr` written as `"<verbose name> #<pk>"` |
| `migration_ops/` | `encrypt_model(app, model)` / `decrypt_model(...)`, `index_only_model`, `strip_ip_masks` for `RunPython`; row walkers (§8) |

Reading a value that is **not** a ciphertext returns it as is (a legacy clear
value), so migrations and a rolling deploy never crash. Writing always encrypts.
`encrypt_personal_data --check` reports the remaining clear values.

Details fixed while implementing stage A:

- `exact`/`iexact` with `""` compare the column itself (an empty value is
  never encrypted nor indexed). A personal field without `index=` accepts only
  that and `isnull`; any other value raises `FieldError`.
- `save(update_fields=[...])` naming a source must name its index too:
  `AbstractTripaulxUser.save()` adds it through `index_update_fields`.
- `PersonalTextField(normalize="tax_id")` stores the normalized form (letters
  and digits). This only applies to the new `tax_id`; e-mails keep D11.
- Registration profiles (`accounts/services/profiles.py`) refuse writing
  `email_index`/`tax_id_index`, and refuse a value of an indexed field that
  another account of the schema already holds.
- `encrypt_model` scans every row of a model with a unique index before
  writing anything (`check_unique`), so a conflict aborts before any change.

Details fixed while implementing stage B:

- Index-only columns (`CentralCode`, `CentralSession`, `CentralDevice`,
  `EmailProof`, `EntryPass`) get a plain `email_index` `CharField(64)` written
  by the services (`central.services.emails.email_index`), not a
  `BlindIndexField` (which would recompute it from the emptied source). The
  old `email` column is kept, `blank=True`, no longer written and no longer
  indexed (D12).
- The central session holds the index only, so `directory`, `sessions`,
  `devices.trust` and `limits` take the index. Account e-mails are decrypted
  in their workspace and compared with `emails.matches(index, email)` (every
  live pepper). Proof rows are found by the session's current index only: a
  global pepper rotation needs `reindex_personal_data --global` right after
  the deploy (stage C), or proven workspaces disappear from the list until a
  new proof is written.
- `PersonalIPField` (`fields/network.py`) replaces `GenericIPAddressField`:
  validated and normalized clear value, `NULL` when empty. `AlterField` casts
  `inet::text`, which appends `/32`; each migration runs
  `migration_ops.strip_ip_masks`, and reads drop a mask anyway.
- `vault/pii/network.py` holds `clean_ip`, `client_ip` (used by audit,
  central and trusted devices; a forged `X-Forwarded-For` gives no address)
  and `ip_key`. `core/throttling.py` overrides DRF's `get_ident` with it.
- `PersonalDataAdminMixin.pii_index_search` (index column -> purpose, scope)
  searches index-only tables by exact address.
- New unique indexes are partial (`<> ''`) so rows not indexed before the
  backfill never collide: `PartnerSeat (client, email_index)` while active,
  `NoticeEmail (email_index)`. `Invitation.email_index` is covered by the
  composite index `(email_index, accepted_at)`.
- `WorkspaceEvent.detail` is `PersonalJSONField`: `detail__key` queries raise
  `FieldError`; read it in Python.
- Serializers declare `context`/`raw_response` (`JSONField`), the trusted
  device's `ip_address` (`IPAddressField`), its label and agent, the
  passkey's `name` and the invitation's `email`, so API types do not change.
- The AI events API drops `error_message` from its search fields; the admin
  drops `user_label`. Backlog admin searches by `=number` only.
- Storage keys: `<prefix>/<uuid4 hex>.<ext>` (decided: "take everything").
- Log redaction lives in `core/logs/patterns.py` (credentials, personal) and
  `redaction.py` (filter, exception and stack). `tests/pii_helpers.py` reads
  rows as stored for the per-app tests.

Details fixed while implementing stage C:

- `migration_ops` is a package (`rows`, `unique`, `index_only`, `reverse`,
  `masks`); the import path and names are unchanged. `index_only_model` copies
  a clear e-mail into its global index (`index(value, "email", "platform")`,
  the same as `central.services.emails.email_index`) and empties it; its
  reverse is a no-op (irreversible, documented).
- Data migrations are `atomic = False`; `encrypt_rows` writes each batch in its
  own transaction, so a large table never holds one transaction and a stopped
  migration resumes. They depend on `tpsdk_vault.0001`.
- `check_unique` covers every unique constraint that contains a blind index,
  multi-column and conditional ones included (`PartnerSeat (client,
  email_index)` while active): the condition is applied without its terms on
  index columns, and an empty computed index is skipped.
- `vault/services/personal_data/` holds `specs` (`IndexOnly`, `Purge`,
  `Reindex`, `delete_rows`, `clear_fields`), `registry` (models found by their
  fields; rules from each app's `personal_data.py`: `INDEX_ONLY`, `PURGES`,
  `REINDEX`), `schemas`, `admin_log`, `backfill`, `reindex`, `purge`. The
  commands are thin loops over `plan()` (public first, then each workspace).
- `encrypt_personal_data --pending` also redacts old `django_admin_log` rows of
  models with personal data (`object_repr` → `"<verbose name> #<object_id>"`,
  one `UPDATE` per content type). `--check` counts clear values, missing and
  stale indexes (a full decrypting scan) and fails when any is left.
- `reindex_personal_data` recomputes every `BlindIndexField` of a schema;
  central adds `reindex_proofs` (from the account each proof points at,
  decrypted in its workspace).
- `CENTRAL_RETENTION_DAYS` defaults to **0**, not 30: the login already
  deleted expired sessions and browsers at expiry; both cleanups now honour the
  setting, so raising it keeps them longer for investigation.
- The audit actor purge reads `actor_email`/`detail` in Python (they cannot
  be queried) and empties both; the IP purge is one `UPDATE`.
- `vault/tasks/purge.py` exposes the purge as a `django.tasks` task.
- Pepper rotation and unique global indexes: lookups and existence checks go
  through `IndexedExact`, which tries every candidate pepper, so creation paths
  that check first (`by_email`, seat grant) see rows indexed under the old
  pepper. Nothing at the database level enforces it during the window; the
  `reindex_personal_data --global` right after the deploy closes it.

Details fixed after the security review:

- **Ciphertexts are bound to their column.** Personal values use the vault
  format `tv2`: AES-GCM associated data `"<schema>|<table>|<column>"`. A value
  copied by SQL to another column, table or workspace does not decrypt, and a
  `tv1` value (bound to the schema only: the secrets of
  `EncryptedTextField`) is refused in a personal column. Renaming the table or the
  column of a personal field needs its values decrypted and encrypted again.
- **Writing always encrypts.** The model attribute is always clear (reads
  decrypt), so `get_db_prep_value` never passes a value through because it
  looks like a ciphertext: an e-mail like `tv1.x@example.com` is encrypted.
  A ciphertext is recognised by its whole shape (prefix, version, base64url
  body), so such a legacy clear value still reads and is still backfilled.
- **Rolling deploy.** Every new index column has a database default
  (`db_default=""`: `BlindIndexField`, the central `email_index` columns, the
  user's `display_name` and `tax_id`), so the previous release can still
  insert rows while the new one migrates; `--pending` indexes them.
- `BlindIndexField(keep_without_source=True)` keeps the stored index when its
  source is empty (save, backfill, check, reindex): the audit actor's index
  outlives the purged e-mail.
- `encrypt_personal_data --schema @platform` visits the public schema, whose
  vault key is `@platform`.
- The user's `validate_unique` refuses a tax id another user of the schema
  holds (the admin form included); registration reuses the same check.
- Throttles key a client by one address (DRF's `NUM_PROXIES`, 1 by default,
  or the last valid hop of the chain), never by a constant shared by every
  client whose `X-Forwarded-For` is not one address.
- `validate_index_pepper(current, previous)` also checks
  `APP_PII_PREVIOUS_INDEX_PEPPERS` at startup.

## 4. Normalization and uniqueness

| Purpose | Normalized form (index pre-image) | Unique where |
|---|---|---|
| `email` | NFKC, trim, `casefold()` of the local part; the domain as mail is delivered to it (IDNA, lower case: a soft hyphen or a zero-width space is dropped) | `User.email_index` per schema (partial, `<> ''`); `NoticeEmail.email_index` per schema; `PartnerSeat (client, email_index)` while active |
| `email_domain` | part after the last `@`, same rules | — (removal by domain) |
| `tax_id` | NFKC, keep `[0-9A-Za-z]`, uppercase (digits for a CPF; future-proof for alphanumeric ids) | `User.tax_id_index` per schema (partial, `<> ''`, active or not, so reactivating never collides) |
| names | trim, collapse spaces; **no index** (names are not looked up) | — |
| `birth_date` | ISO `YYYY-MM-DD`; validators: not future, year ≥ 1900 | — |

The `purpose` prefix keeps namespaces apart: the same string indexed as an
e-mail and as a tax id gives unrelated values. A dictionary built for one
namespace must be rebuilt for the other. Since the index is case-insensitive,
uniqueness becomes case-insensitive. The migration refuses to continue when one
schema holds two users whose e-mails differ only by case (§8).

During a global pepper rotation, the creation paths of rows with a unique
global index (public `User`, `PartnerSeat`) check `candidates()` before
inserting, so no duplicate slips in under the new pepper.

## 5. Inventory and treatment

Schema: **P** public, **W** each workspace, **P+W** both (`tripaulx.accounts` is
shared and tenant). Key: *scope* = workspace key in W, `@platform` in P. *G-idx* =
global index; *S-idx* = scope index (workspace pepper in W, global in P).

| App / model.field | Schema | Why it exists | How it is queried | Treatment |
|---|---|---|---|---|
| accounts `User.email` | P+W | login, contact | `iexact` (10 sites), unique, `order_by`, admin search | encrypted (scope) + `email_index` (S-idx), unique |
| `User.first_name`, `last_name` | P+W | display, labels | `order_by` (backlog), admin search | encrypted; sort in memory; no search |
| `User.display_name`, `birth_date`, `tax_id` (new, optional) | P+W | common profile fields | `tax_id` unique / lookup | encrypted; `tax_id_index` (S-idx), unique |
| `Invitation.email` | P+W | invitee | `iexact`, `exclude(email__in=)`, index `(email, accepted_at)`, admin search | encrypted + `email_index` (S-idx); index `(email_index, accepted_at)` |
| `Invitation.full_name` | P+W | name given by inviter | none | encrypted |
| `TrustedDevice.device_label`, `ip_address`, `user_agent` | P+W | the owner's device list (API) | admin search on label | encrypted; label search dropped; rows purged after expiry/deactivation + retention |
| `WebAuthnCredential.name` | P+W | passkey label typed by the person | admin search | encrypted; search dropped |
| `RecoveryCode.label` | P+W | label typed by staff | admin search | encrypted; search by `prefix` only |
| `EmailCode`, `TOTPDevice`, recovery `code_hash` | P+W | — | — | already hashed / Fernet: unchanged |
| `django_admin_log.object_repr` | P+W | admin history (`str(user)` = e-mail) | none | new rows via mixin: `"user #12"`; existing rows scrubbed by `encrypt_personal_data` |
| central `CentralCode.email` | P | rate limit per address, code HMAC input, `verify` returns it | `filter(email=)` + time window | `email_index` (G-idx) only; `email` emptied; `hash_code(index, code)`; `verify` returns the index |
| `CentralSession.email` | P | address proven in this client | directory, limits | index only |
| `CentralSession.issued_ip`, `user_agent` | P | abuse investigation | admin display | encrypted (`@platform`); rows purged at expiry + retention |
| `CentralSession.unlocked` | P | schema → uid, password fingerprint, passkey id | — | no personal data: unchanged |
| `CentralDevice.email` | P | binds the browser to an address | `token_hash` + `email` | index only; lookup with `candidates()` |
| `CentralDevice.issued_ip`, `user_agent` | P | as above | admin | encrypted; purge |
| `EmailProof.email` | P | directory of workspaces of an address | `filter(email=)`, `(schema, user_id, email)` | index only; reindexable from the user it points at |
| `EntryPass.email` | P | must match on redemption | compare | index only |
| `EntryPass.actor_email` | P | staff actor: JWT claim, `staff_actor` in the response, audit, `still_staff` | `iexact` on public users | encrypted (`@platform`) + `actor_email_index` (G-idx) |
| `EntryPass.issued_ip` | P | abuse | admin | encrypted; existing 24 h purge |
| partners `PartnerClient.created_by_email` | P | who created the client | admin display | encrypted + `created_by_email_index` (G-idx) |
| `PartnerSeat.email` | P | seat list (API), one active seat per client | exact, unique, `ordering`, admin search | encrypted + `email_index` (G-idx); unique `(client, email_index)`; order in memory |
| `PartnerSeat.granted_by_email`, `revoked_by_email` | P | seat list (API) | none | encrypted |
| tenants `WorkspaceEvent.actor_email` | P | audit: who acted | admin search | encrypted + `actor_email_index` (G-idx); exact admin search |
| `WorkspaceEvent.detail` | P | audit detail (`owner`, `email`, `role`, ...) | none | `PersonalJSONField` (`@platform`) |
| `WorkspaceEvent.ip_address` | P | audit | admin | encrypted; emptied after retention, the event stays |
| `Workspace.name` | P | company name, ordering, subdomain list | `order_by` | **kept clear**: an organization, not a person (documented exception) |
| backlog `BacklogItem.description`, `reply`, `page_url`, `page_title`, `created_by_label` | W | the request | admin search | encrypted; admin search by `number` only |
| `BacklogItem.context` | W | viewport, browser, theme | none | `PersonalJSONField` |
| `BacklogItem.screenshot_*` | W | encrypted object in the bucket | — | unchanged |
| `NoticeEmail.email` | W | outside recipient | unique, exact, `iendswith` domain, `ordering`, admin search | encrypted + `email_index` (unique) + `email_domain_index`; order in memory |
| ai `AIEvent.system_prompt`, `input_text`, `output_text`, `error_message`, `error_detail` | W | usage content | none | encrypted; existing per-workspace retention (`ai_purge_content`) |
| `django_tasks_db_dbtaskresult.args_kwargs`, `return_value`, `traceback` (agent runs, database queue) | P | the queued run: input, context, result | by task id | input, context, overlay and result sealed with the workspace key (`tv2`, bound to the run); rows of finished runs deleted after `AI_TASK_RESULT_RETENTION_HOURS` |
| `Agent.description`, `instructions`, `input_template`, `Skill.description`, `instructions`, `SkillVersion.note` | W | configuration written by admins | admin | **kept clear**: configuration, not about a data subject (documented exception) |
| `AIEvent.raw_response` | W | provider response | none | `PersonalJSONField` |
| `AIEvent.user_label`, `AIProviderKey.created_by_label`/`closed_by_label`, `SkillVersion.published_by_label` | W | frozen actor name | admin search on `user_label` | encrypted; search dropped |
| mail `MailgunConfig.default_from_*` | P | system sender | — | unchanged (configuration, not a data subject) |
| mail templates (`greeting`, `invite`, codes, backlog) | — | context in transit only | — | nothing persisted: unchanged |
| storage object keys `…/<uuid>-<file name>` | bucket | readable name in key listings | — | new keys `…/<uuid>.<ext>`; the display name travels in `download_name` from the caller's own (encrypted) column; old keys untouched |
| cache `tpsdk:central:starts:<ip>:…` | Redis | rate limit | key | IP replaced by a truncated global index (`purpose="ip"`) |
| cache DRF throttles (`throttle_anon_<ip>`) | Redis | rate limit | key | SDK throttles override `get_ident` with the same hash; `settings/rest.py` points at them |
| cache `tpsdk:central:pwdfails:<email_key>` | Redis | lockout | key | already an HMAC; derived from the index instead of the address |
| passkey challenges, login tickets | cache / signed | — | — | no personal data (challenge; `schema:pk`): unchanged |
| JWT claim `staff_actor` | access token only, never stored | shows the acting staff | — | unchanged (deliberately visible to the workspace) |
| logs (8 call sites; exceptions of mail backends) | stdout | — | — | §11 |

The SDK has no phone field. The test project's `phone` shows the pattern for
projects: `PersonalTextField` (and a `BlindIndexField` if it is looked up).

## 6. Query rewrites (call sites)

"Transparent" means the indexed lookup handles it. Those sites are still moved
to explicit helpers (`User.objects.by_email(email)`, `pii.index(...)`) for
readability, and the lookup stays as a safety net for Django and project code.

| Call site | Today | After |
|---|---|---|
| `accounts/models/managers.py:22`, `services/admins.py:48`, `services/identity.py:89`, `services/invitations.py:101` | `normalize_email` | `pii.normalize` for indexes; stored value unchanged (D11) |
| `accounts/services/registration.py:55`, `verification.py:26,40`, `passwords.py:31`, `admins.py:50`, `login/flow.py:72,135`, `invitations.py:45`, `management/commands/generate_recovery_codes.py:40` | `filter(email__iexact=)` | `by_email()` (transparent) |
| `accounts/services/invitations.py:69`, `partners/services/owners.py:80` | `Invitation … email__iexact`, `exclude(email__in=joined)` | `email_index` / `in` (transparent) |
| `accounts/services/members.py:27`, `backlog/api/views/common.py:38`, `partners/services/owners.py:74,81` | `order_by("email")`, `order_by("first_name","last_name","email")` | `sorted(..., key=casefold)` in memory; members pagination over the list |
| `accounts/admin/user.py:16` (`ordering`), `partners/models/seat.py:42`, `backlog/models/notice_email.py:45` (Meta `ordering`) | ordering by e-mail | `-created_at` / `pk`; screens sort in memory |
| `accounts/admin/user.py:19`, `admin/security.py:43,53,62,71,81,91`, `central/admin:38,46,55,72`, `partners/admin:62`, `tenants/admin/workspace_event.py:28`, `backlog/admin/settings.py:41`, `backlog/admin/items.py:27`, `ai/admin/readonly.py:75` | `search_fields` on personal columns | `PersonalDataAdminMixin` exact index search; non-personal fields (`prefix`, `credential_id`, `number`, `reference`, `workspace_schema`) stay |
| `backlog/services/trusted_domains.py:51` | `email__iendswith=@domain` | `email_domain_index=index(domain, "email_domain")` |
| `backlog/services/notice_emails.py:60,68`, `recipients.py:36-43` | exact, `values_list("email")` | transparent; `values_list` decrypts |
| `central/services/challenge.py:41,49,72,90,95,119,128` | `CentralCode.email`, `hash_code(email, code)` | `email_index`; `hash_code(index, code)` |
| `central/services/flow.py:54`, `sessions.py:38`, `devices.py:46`, `models/central_device.py:59` | clear address | global index (`candidates()` on device lookup) |
| `central/services/directory.py:53,67` | `EmailProof.email`; `normalize(user.email) == email` | `email_index`; `pii.index(user.email, "email", "platform") == index` (decrypted in the workspace, indexed globally) |
| `central/services/proofs.py:24-40` | e-mail stored and compared | index |
| `central/services/passes.py:63,86,114`, `support.py:45,64,76,88,126-139`, `limits.py:44-94` | e-mail compares, `iexact` on public users, cache keys | index compares; public users through `by_email`; hashed keys |
| `partners/services/seats.py:49,72,104-125,162-169`, `clients.py:71`, `platform.py:74`, `owners.py:33` | normalized e-mails stored and matched | encrypted copy + global index |
| `tenants/services/audit.py:32-57` | `actor_email`, `**detail`, `ip_address` clear | encrypted copy + index, encrypted detail, encrypted IP |

## 7. What clients see

No API shape changes. `email`, names, `ip_address`, `user_agent`,
`device_label`, seat and owner e-mails, `staff_actor` are still strings in the
same keys. Lists keep their order (by e-mail, now case-insensitive). Serializers
declare `email = serializers.EmailField(read_only=True)` explicitly, so the
OpenAPI schema keeps `format: email` after the model field becomes text. The
web kit (`clients/web`) needs no change.

## 8. Migration strategy

**User (concrete model in the project).** The SDK cannot ship it. The template,
the example and `sdk/tests/project` get hand-written migrations, and existing
projects copy them (CHANGELOG lists the file):

1. `0002_personal_data` (stage A): `AlterField email/first_name/last_name` →
   `PersonalTextField` (varchar → text, values kept); `AddField email_index`,
   `display_name`, `birth_date`, `tax_id`, `tax_id_index` (default `""`, in the
   database too); partial
   unique constraints (`<> ''`, so existing rows with an empty index do not collide).
2. `0003_encrypt_personal_data` (stage C): `RunPython(encrypt_model("users",
   "User"), decrypt_model(...))`.

**SDK apps.** The same pair per app: schema migration in A/B, data migration in
C. Public-only apps (`central`, `partners`, `tenants`) run once; tenant apps
(`accounts`, `backlog`, `ai`) run in every schema through `migrate_schemas`,
which sets `connection.schema_name`. So the scope resolves without arguments
(public → `@platform`). Data migrations depend on `tpsdk_vault.0001`.

**`encrypt_model`**, shared by migrations and `encrypt_personal_data`:

- batches of 500 by primary key, one transaction per batch, resumable;
- selects rows with `__is_clear=True` or an empty index; skips ciphertexts
  (idempotent: running it twice changes nothing);
- refreshes indexes explicitly, then `bulk_update` (which skips `pre_save`);
- before writing indexes, groups the computed e-mail indexes. A duplicate aborts
  with schema, model and **ids only** (never addresses), and the command to run
  after the merge is fixed by hand;
- index-only columns (§5) are copied into the index, then emptied;
- reverse: decrypts back to clear with raw `UPDATE`s, before the reverse
  `AlterField` to varchar runs (operations reverse in order).

**Rolling deploy.** Old containers can write clear, unindexed rows while the new
ones migrate: the new columns have a database default, so their inserts
succeed. The entrypoint runs `encrypt_personal_data --pending` right after
`migrate_schemas`. It is cheap: only rows matching `__is_clear` or an empty index.

**Order in production:** set `APP_PII_INDEX_PEPPER` first (prod refuses to start
without it, and migrations compute global indexes), deploy, check
`encrypt_personal_data --check`.

## 9. Rotation

| What | How |
|---|---|
| Master key | unchanged (`generate_vault_key`, previous keys, `rewrap_workspace_keys`) |
| Workspace or `@platform` data key | `rotate_workspace_key --schema <s>`; old values keep decrypting with their version; `encrypt_personal_data --reencrypt --schema <s>` rewrites them under the new version (to retire a leaked key). `--schema @platform` (or `public`) re-encrypts the public schema |
| Global pepper | 1. `generate_pii_pepper`. 2. New value in `APP_PII_INDEX_PEPPER`, old one in `APP_PII_PREVIOUS_INDEX_PEPPERS`, deploy (lookups try both, writes use the new one). 3. `reindex_personal_data --global` recomputes every row that has an encrypted copy or a resolvable source (`EmailProof` and `PartnerSeat` via their user). 4. Index-only short-lived rows (codes, sessions, passes, devices) are not reindexed: they expire. Remove the old pepper after `CENTRAL_DEVICE_MAX_AGE` (30 days). |
| Workspace pepper | not rotatable today (vault keeps it). `reindex_personal_data --schema` already covers it for a future `rotate_workspace_key --pepper`. |

## 10. Retention and purge

`purge_personal_data [--schema …] [--dry-run]` walks a registry. Each app
declares its specs in a `personal_data.py` module, discovered like admin
modules, so the vault imports no app. Public specs run once, tenant specs run in
every active schema. It also calls `ai_purge_content`. Schedule it daily (cron
or the worker). Each setting lives in its app's `conf.py`.

| Data | Setting | Default | Action |
|---|---|---|---|
| expired `CentralSession`, `CentralDevice` | `CENTRAL_RETENTION_DAYS` | 0 (at expiry) | delete |
| `CentralCode`, `EntryPass` | existing purges (1 day / 24 h) | — | delete |
| expired or inactive `TrustedDevice` | `TRUSTED_DEVICE_RETENTION_DAYS` | 30 | delete |
| accepted, revoked or expired `Invitation` | `INVITATION_RETENTION_DAYS` | 90 | delete |
| unconfirmed `NoticeEmail` | `BACKLOG_PENDING_NOTICE_RETENTION_DAYS` | 30 | delete |
| `WorkspaceEvent.ip_address` | `AUDIT_IP_RETENTION_DAYS` | 180 | empty |
| `WorkspaceEvent.actor_email`, `detail` | `AUDIT_ACTOR_RETENTION_DAYS` | 0 (keep) | empty the copy; the index stays (pseudonymized trail; `keep_without_source`, so reindex and `--check` leave it) |
| `AIEvent` content | existing per-workspace retention | — | `ai_purge_content` |
| finished agent runs in `django_tasks_db_dbtaskresult` | `AI_TASK_RESULT_RETENTION_HOURS` | 24 | delete |

Backups made before the migration still hold clear values. `docs/privacy.md`
says to expire them on the same schedule.

## 11. Logging

- `RedactSecretsFilter` also redacts `record.exc_text` / formatted exceptions
  (today only the message: an SMTP or Mailgun error carrying the recipient
  passes), tax ids (`ddd.ddd.ddd-dd`, `dd.ddd.ddd/dddd-dd` and bare 11/14
  digits), and IPv4/IPv6 addresses.
- Names cannot be matched by a pattern. The rule (in CLAUDE.md and
  `docs/privacy.md`) is never to log a user object, a name or a request body.
  A test runs the login, central, invitation, seat and audit flows with
  `caplog` and asserts that no seeded e-mail, name, tax id or token appears.
- After this change, database errors show only ciphertexts or indexes, e.g. the
  unique violation `Key (email_index)=(…)`.
- The e-mail pattern takes every character RFC 5322 allows in a local part
  (`o'brien@…`, `first&last@…`).
- Exceptions of the AI runtime are logged by class and stack frames, without
  their message (it may echo the input or the answer); the detail stays
  encrypted in `AIEvent.error_detail`. A failed queued run logs its class only.
- gunicorn's access log does not go through Django's filter: the template's
  entrypoint gives it a format without the client address, user agent and
  referer, and with the path only (no query string, so no invitation token).

## 12. Performance

AES-GCM and HMAC take about 1 µs per value. Keys are unwrapped once per process.
A member list of 5,000 users decrypts and sorts in milliseconds; in-memory
ordering is fine up to tens of thousands of rows per screen. Ciphertext adds
about 37% (base64 + nonce + tag) to text columns. `AIEvent` is the largest
table, which is why the backfill works in batches and can resume. Lookups stay
B-tree equality on 64-char columns.

## 13. Risks

| Risk | Mitigation |
|---|---|
| `QuerySet.update(email=…)` / `bulk_update` without the index leaves a stale index | documented; helpers; `encrypt_personal_data --check` recomputes and reports mismatches |
| Project code using `email__icontains`, raw SQL, BI tools | `FieldError` at the first run; documented in the CHANGELOG upgrade notes |
| Two users of one schema whose e-mails differ only by case | migration stops with ids; manual merge |
| Losing `VAULT_MASTER_KEY` loses every e-mail, so nobody can log in | `docs/privacy.md` and the deploy docs: keep it outside the server |
| Losing the global pepper | reindex from the encrypted copies; index-only rows expire |
| `migrate_schemas` in a tenant schema reading `WorkspaceKey` (public) | `search_path` includes `public`; a stage A test covers it |
| Sorting moves from DB collation to `casefold` | same order for ASCII; accepted |
| Workspace names may be a person's name (sole proprietor) | documented exception |

Open for the product owner: (a) drop the emptied `email` columns of
`CentralCode`, `CentralSession`, `CentralDevice`, `EmailProof`, `EntryPass` in
the next minor release (D12); (b) storage keys without the file name is a
behaviour change for projects that parse keys; (c) a "forget this person" command
(LGPD erasure by global index across schemas) is out of scope here.

## 14. Stages

Each stage leaves `ruff`, the size check, `makemigrations --check` (SDK,
template, example) and the suite green. Nothing is released before C.

**A. Primitives, User, accounts lookups**
- new: `vault/pii/{__init__,normalize,peppers,scope,index,crypto,lookups,validators,admin,migration_ops}.py`, `vault/pii/fields/{__init__,base,typed,blind}.py`, `vault/management/commands/generate_pii_pepper.py`
- changed: `vault/conf.py` (`PII_INDEX_PEPPER`, `PII_PREVIOUS_INDEX_PEPPERS`, `PII_TAX_ID_VALIDATORS`), `vault/locale/pt_BR/…/django.po` (`vault/apps.py` unchanged: the field returns its lookups)
- accounts: `models/user.py`, `models/managers.py` (`by_email`, `get_by_natural_key`), `admin/user.py`, `services/{registration,verification,passwords,admins,identity,members,profiles}.py`, `services/login/flow.py`, `management/commands/generate_recovery_codes.py`, `api/serializers/user.py`, `locale/pt_BR/…`
- `central/services/emails.py` (delegates normalization)
- moved forward from B because they order or serialize user columns: `backlog/api/views/common.py` (people picker sorted in memory), `backlog/api/serializers/settings.py` (explicit `EmailField`), `partners/services/owners.py` (joined owners sorted in memory), `accounts/admin/security.py` (`user__email` searched through the index; the personal columns of those models stay for B)
- migrations: `template/users/migrations/0002_personal_data.py`, `example/users/migrations/0002_personal_data.py`, `sdk/tests/project/users/migrations/0003_personal_data.py`
- tests: `sdk/tests/vault/test_pii_{normalize,index,fields,lookups,scope,migration_ops}.py`, `sdk/tests/accounts/test_user_{pii,lookup,admin_search}.py`; `sdk/tests/project/sample` gains `Dossier` (JSON, date and a platform-scope indexed field; migration `0003_dossier`)

**B. Public tables, invitations, devices, backlog, AI, caches, logs**
- `vault/pii/network.py` (IP validation, hashed cache ident), `core/throttling.py`, `settings/rest.py`, `core/logs/redaction.py`
- central: `models/{central_code,central_session,central_device,email_proof,entry_pass}.py`, `services/{challenge,flow,sessions,devices,directory,proofs,passes,support,limits}.py`, `admin/__init__.py`, `migrations/000N_personal_data.py`
- partners: `models/{partner,seat}.py`, `services/{seats,owners,clients,platform}.py`, `admin/__init__.py`, migration
- tenants: `models/workspace_event.py`, `services/audit.py`, `admin/workspace_event.py`, migration
- accounts: `models/{invitation,trusted_device,passkey,recovery_code}.py`, `services/{invitations,trusted_devices}.py`, `admin/security.py`, migration
- backlog: `models/{item,notice_email}.py`, `services/{notice_emails,trusted_domains}.py`, `api/views/common.py`, `admin/{items,settings}.py`, migration
- ai: `models/{event,key,skill}.py`, `admin/readonly.py`, migration
- storage: `services/keys.py`
- tests per app (`sdk/tests/{central,partners,tenants,accounts,backlog,ai}/test_*_pii.py`), `sdk/tests/test_redaction.py`, `sdk/tests/test_no_pii_in_logs.py`

**C. Existing data, commands, template, docs**
- `vault/services/personal_data/{__init__,registry,backfill,reindex,purge}.py`; commands `encrypt_personal_data`, `reindex_personal_data`, `purge_personal_data`
- `personal_data.py` specs in `accounts`, `central`, `partners`, `tenants`, `backlog`, `ai`; retention keys in their `conf.py` (new `tenants/conf.py`)
- data migrations `000N_encrypt_personal_data` in the six apps; `template|example/users/migrations/0003_encrypt_personal_data.py`; `sdk/tests/project/users/migrations/0004_…`
- template: `.env.example.jinja`, `.env.prod.example.jinja`, `config/settings/base_parts/tripaulx.py.jinja`, `config/settings/prod.py` (`validate_index_pepper`), `start` (`ensure_pii_pepper`), `Dockerfile` (build-time dummy pepper), `entrypoint.sh` (`encrypt_personal_data --pending`), `CLAUDE.md.jinja`, `docs/deployment.md.jinja` + pt-BR; same files in `example/`
- docs: `docs/privacy.md` + `docs/pt-BR/privacy.md`, `docs/vault.md` + pt-BR, `docs/accounts.md`/`central.md` notes + pt-BR, `docs/pt-BR/design/pii-encryption.md`
- `CHANGELOG.md` (`## [Unreleased]`: upgrade steps, new env, behaviour changes)
- tests: `sdk/tests/vault/test_pii_{backfill,reindex,purge_public,purge_workspace,data_migrations}.py`, `sdk/tests/central/test_central_migration.py`, `sdk/tests/partners/test_seats_backfill.py` (migration round-trips through `MigrationExecutor` on rows written in clear: forward, idempotent re-run, reverse)
