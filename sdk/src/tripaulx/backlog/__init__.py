"""Backlog of requests: a screen crop, a short description and a timeline.

Any authorized user sends a request from any screen (right click, crop,
describe); workspace admins handle them; e-mails only signal that something
happened. The API lives in :mod:`tripaulx.backlog.api` and the page is a pair
of web components served from this app's static files.
"""
