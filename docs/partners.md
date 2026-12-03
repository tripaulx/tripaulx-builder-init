# Partners, client workspaces and seats

`tripaulx.partners` lets one workspace create and operate other workspaces: an
agency running its clients' spaces, an accounting office running each
company's books. The partner and every client are ordinary workspaces, each
with its own schema and its own users.

Portuguese version: [pt-BR/partners.md](pt-BR/partners.md).

## Making a workspace a partner

```bash
uv run python manage.py make_partner --schema acme
uv run python manage.py make_partner --schema acme --off
```

The admin of the public schema does the same. Switching a partner off hides
its endpoints; its clients and seats stay as they are.

## Creating partners (platform staff)

Platform staff create a partner in one step: the workspace, its partner row
and an invitation to its owner, with the role owner.

```bash
uv run python manage.py create_partner --name "Acme Accounting" \
  --owner-email ana@example.com --owner-name "Ana Souza" [--slug acme] [--actor ops@example.com]
```

The same service answers on the public schema, for a screen of the product:
`tripaulx.partners.services.platform` (`create_partner`, `list_partners`,
`find_partner`, `set_partner_active`, `resend_owner_invitation`).

| Request (public schema, staff JWT) | Answer |
|---|---|
| `GET /api/platform/partners/` | `{partners: [partner]}` |
| `POST /api/platform/partners/` `{name, slug?, owner_email, owner_name}` | 201 `{...partner, owner_invited: true}` |
| `PATCH /api/platform/partners/<id>/` `{active}` | `partner` |
| `POST /api/platform/partners/<id>/resend-invitation/` | `{email, expires_at, owner_invited: true}` |

`partner` is `{id, name, url, active, created_at, clients, owners: [{email,
accepted}]}`: `id` is the public id of the workspace, `url` its address in the
active routing mode, `clients` how many client workspaces it operates, and
`owners` the owners who joined (`accepted: true`) followed by the owner
invitations still waiting.

Mount it in the URLconf of the public schema (the template does):

```python
path("api/platform/partners/", include("tripaulx.partners.api.urls_platform"))
```

- **Who.** An active `is_staff` user of the public schema, with the JWT of the
  public schema (the regular `/api/auth/login/` + second factor there), the
  same gate as [staff entry](central.md#platform-staff-entering-a-workspace).
  Anonymous gets 401, a workspace token 401 (it belongs to another schema),
  anyone else 403. On a workspace schema every route is a 404. Throttle scope
  `platform_staff`.
- **One transaction.** The schema, the partner row and the invitation are
  created together; if a step fails after the schema exists, PostgreSQL rolls
  the schema back with the rows (DDL is transactional). Nothing is dropped by
  hand, so a schema that existed before is never touched. The e-mail leaves
  only after the commit.
- **The slug** follows the workspace rules and is derived from the name when
  blank (`acme_accounting`, then `acme_accounting_2`...). A slug whose schema
  already exists in the database, workspace or not, is `slug_taken`.
- **The owner** is invited through the system path of the invitations
  (`invitations.create_for_platform`): staff are not users of the new
  workspace, so `invited_by` stays empty and the e-mail names the staff
  member (the CLI names the platform). Accepting the link sets the password
  and records the e-mail proof (`via = invitation`), so the owner is listed at
  the [central login](central.md). The name typed by staff is used unless the
  owner types their own. With
  [informative invitations](accounts.md#informative-invitations) the e-mail
  carries no link: the owner signs in at the central login with the e-mail
  code and accepts there (`via = central_invitation`).
- **Resending** issues a new link and a new deadline; the old link stops
  working. Only the invitation the platform issued is resent. Once any owner
  joined it answers `owner_joined`, even if the owners invited someone else
  as owner (those invitations are theirs); with no invitation at all, 404
  `invitation_not_found`.
- **The link of the command.** Without a request there is no port, and the
  scheme is `https` unless the project runs with `DEBUG` on and
  `SECURE_SSL_REDIRECT` off (then `http`), the rule of the `Secure` flag of
  the SDK cookies (`tenants.services.domains.default_scheme`). A local
  `runserver` on another port gets a link without it.
- **Switching off** (`active: false`) hides the partner endpoints in its
  workspace, like `make_partner --off`; clients and seats stay as they are.
- **Audit**: `partner.created`, `partner.activated`, `partner.deactivated` and
  `partner.invitation_resent` go to the partner's trail with the staff e-mail
  (or the `--actor` of the command, `cli` by default).

Error codes (`{detail, code, field?}`): `slug_taken`, `invalid_slug`,
`reserved_slug`, `invalid_email`, `owner_joined`, `invitation_not_found`,
`not_found`.

## The API (inside the partner workspace)

Owners and admins of the partner only. In any workspace that is not an active
partner every route answers 404.

| Request | What |
|---|---|
| `GET /api/partner/workspaces/` | the clients of this partner |
| `POST /api/partner/workspaces/` `{name, slug?}` | create a client |
| `GET /api/partner/workspaces/<id>/seats/` | who of the partner has access |
| `POST /api/partner/workspaces/<id>/seats/` `{member, role}` | give a member access |
| `DELETE /api/partner/workspaces/<id>/seats/<seat>/` | take it away |

`<id>` is the public id of the client workspace; `member` is the id of a user
of the partner workspace. Creating a client builds its schema in the same
request and gives the creator the first seat, as owner.

## Seats

A seat is the member's **own account inside the client**: a user of the client
schema, with the member's e-mail and role in that client.

- It is created with **the same password record** as the member's account in
  the partner workspace. The password that opens the partner opens every
  client, and at the [central login](central.md) one password unlocks them
  all.
- It gets an e-mail proof derived from the member's: the member already
  proved the mailbox in the partner workspace, and an owner or admin granted
  the seat. This is the one proof not typed by the person, and it is recorded
  with `via = partner_seat`.
- A member must be active, have a password and have proved their e-mail in
  the partner before holding a seat.
- One active seat per person per client. Someone who already joined the
  client on their own is left alone: the partner cannot take over that
  account.

## Seats follow the member

- A new password (change or reset) reaches every seat, and their sessions end:
  the old password stops working everywhere at once.
- Deactivating the member in the partner revokes every seat.
- Reactivating the member does **not** bring seats back: someone who may grant
  them grants them again.

## Revoking

Revoking deactivates the account in the client and ends its sessions. The row
stays, with who revoked it and when. The only owner of a client cannot be
revoked: grant an owner seat to someone else first. Granting a revoked seat
again brings the same account back.

## Scope and audit

- The partner is the schema the request was routed to, never a parameter. A
  partner only reaches clients whose row points at it.
- Creating a client and granting or revoking a seat are written to the client's
  audit trail (`WorkspaceEvent`), with the actor's e-mail and schema.
- The admin of the public schema lists clients and seats read-only.

## Personal data

- Seat e-mails (`email`, `granted_by_email`, `revoked_by_email`) and the
  client's `created_by_email` are encrypted with the platform key. `email`
  and `created_by_email` have a global blind index (`APP_PII_INDEX_PEPPER`):
  one active seat per client is unique on `(client, email_index)`, so two
  addresses that differ only by case are the same seat.
- Seat lists and pending owners are sorted by e-mail in Python; the admin
  finds a seat by the exact address.
- The audit trail keeps the actor's e-mail, the detail and the IP encrypted;
  `purge_personal_data` empties the IP after `AUDIT_IP_RETENTION_DAYS` (180)
  and, when `AUDIT_ACTOR_RETENTION_DAYS` is set, the actor and the detail
  (the actor's index stays). See [privacy](privacy.md).
