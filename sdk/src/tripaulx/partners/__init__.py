"""Partners: a workspace that creates and operates other workspaces.

A partner is itself a workspace (an agency, an accounting office). Its owners
and admins create client workspaces and hand out **seats**: a personal account
of a partner member inside a client workspace. The seat holds the same
password record as the member's own account, so one password opens every
client, and it is revoked when the member leaves. See ``docs/partners.md``.
"""
