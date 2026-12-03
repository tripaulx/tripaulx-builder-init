"""The native API (iOS/Android apps) under ``/api/native/v1/``.

Every route is the web view's logic behind :class:`~.base.NativeMixin`: no
cookie in or out, browsers refused, an installation id required and both
tokens in the JSON body. See ``docs/mobile.md``.
"""
