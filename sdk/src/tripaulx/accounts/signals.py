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
  purpose of the code typed, ``invitation``, or ``operator`` when the operator
  of the server vouched for it with ``create_workspace_admin --email-proven``).
  Otherwise sent only for something that travelled by e-mail; a flag set by an
  administrator of the workspace never sends it.
- ``password_changed``: ``user`` got a new password by reset or by change, in
  the current schema (``user``). Their sessions were already ended.
- ``member_deactivated`` / ``member_reactivated``: an owner or admin turned a
  member of the current schema off or on again (``user``, ``actor``).
"""

from django.dispatch import Signal

user_signed_up = Signal()
user_registered = Signal()
user_logged_in_2fa = Signal()
email_proven = Signal()
password_changed = Signal()
member_deactivated = Signal()
member_reactivated = Signal()
