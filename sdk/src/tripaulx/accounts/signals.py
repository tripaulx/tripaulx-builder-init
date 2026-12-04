"""Signals sent by the accounts app.

- ``user_signed_up``: a workspace owner signed up (``user``, ``workspace``).
- ``user_registered``: a person registered an account in the current schema
  (``user``, ``profile``: the chosen profile key or ``""``, ``extra``: the
  accepted extra fields).
- ``user_logged_in_2fa``: a login completed and received tokens (``user``,
  ``request``, ``method``: ``totp``, ``email``, ``recovery_code``,
  ``trusted_device``, ``passkey``, ``email_verify``, ``invitation``,
  ``central`` (an entry pass of the central login), or
  ``password``, ``signup`` and ``registration`` when no second factor was
  due).
- ``email_proven``: the person behind ``user`` showed, in the current schema,
  that they read the mailbox of the account's e-mail (``user``, ``via``: the
  purpose of the code typed, ``invitation`` (a link accepted),
  ``central_invitation`` (an invitation accepted in the central login, after
  its e-mail code), or ``operator`` when the operator
  of the server vouched for it with ``create_workspace_admin --email-proven``).
  Otherwise sent only for something that travelled by e-mail; a flag set by an
  administrator of the workspace never sends it.
- ``invitation_issued``: an invitation was stored in the current schema
  (``invitation``), inside the transaction that stores it.
- ``invitation_closed``: a pending invitation of the current schema stopped
  being pending (``invitation``, ``reason``: ``accepted``, ``revoked`` or
  ``replaced``), inside the transaction that closes it.
- ``password_changed``: ``user`` got a new password by reset or by change, in
  the current schema (``user``). Their sessions were already ended.
- ``member_deactivated`` / ``member_reactivated``: an owner or admin turned a
  member of the current schema off or on again (``user``, ``actor``).
- ``session_revoked``: sessions of one user ended in the current schema
  (``user_id``, ``session_ids``, ``reason``: ``logout``, ``revoked``,
  ``password_changed``, ``reuse``...). Their access tokens stop working.
- ``refresh_reuse_detected``: a refresh token older than the current one was
  presented; its session was revoked (``user_id``, ``session_id``). Someone
  may hold a copy of the token: worth telling the person.
- ``attestation_failed``: a native sign-in came without valid app
  attestation (``platform``, ``reason``, ``enforced``: whether it was refused).
  Sent in ``report`` mode too, to measure before enforcing.
- ``device_proof_failed``: a refresh of a device-bound session came without a
  valid proof (``user_id``, ``session_id``, ``reason``). The refresh token may
  have left the device.
"""

from django.dispatch import Signal

user_signed_up = Signal()
user_registered = Signal()
user_logged_in_2fa = Signal()
email_proven = Signal()
invitation_issued = Signal()
invitation_closed = Signal()
password_changed = Signal()
member_deactivated = Signal()
member_reactivated = Signal()
session_revoked = Signal()
refresh_reuse_detected = Signal()
attestation_failed = Signal()
device_proof_failed = Signal()
