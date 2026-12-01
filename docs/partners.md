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
