"""Central login and workspace switch.

One login screen for people who belong to several workspaces. The central
side proves the e-mail, lists the workspaces where that e-mail was proven and
hands out a single-use entry pass; **the workspace itself** redeems the pass
and issues its own tokens. The central side never issues a token of a
workspace. See ``docs/central.md``.
"""
