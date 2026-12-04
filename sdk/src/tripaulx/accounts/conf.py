"""Defaults for the accounts app, overridable through ``settings.TRIPAULX``."""

from tripaulx.core.conf import AppSettings

DAY = 24 * 60 * 60

app_settings = AppSettings(
    {
        # --- E-mail codes (verification, login 2FA, password reset) ---
        "OTP_LENGTH": 6,
        "OTP_TTL_SECONDS": 600,
        "OTP_MAX_ATTEMPTS": 5,
        # Minimum seconds between two codes of the same purpose (anti-spam).
        "OTP_RESEND_COOLDOWN": 60,
        # New accounts confirm their e-mail with a code before the first
        # login. False creates them already verified and answers signup and
        # registration with a session (e.g. while there is no e-mail provider).
        "EMAIL_VERIFICATION_REQUIRED": True,
        # Who must pass a second factor on login:
        # - "always": everyone (authenticator app, or a code by e-mail);
        # - "privileged": staff, owners and admins; other users only when
        #   they turned an authenticator app on;
        # - "optional": only users with an authenticator app.
        "MFA_POLICY": "always",
        # Signed ticket linking the password step to the second-factor step.
        "LOGIN_TICKET_TTL_SECONDS": 600,
        # --- Refresh token in an HttpOnly cookie instead of the JSON body ---
        # For browser front ends: scripts can no longer read the refresh
        # token. See ``services.cookies``.
        "REFRESH_COOKIE": False,
        "REFRESH_COOKIE_NAME": "tpsdk_refresh",
        # --- Sessions (one per signed-in device; see ``services.sessions``) ---
        # Absolute maximum age of a web session: refreshing never renews it
        # past this. Access and idle lifetimes stay in ``SIMPLE_JWT``.
        "SESSION_WEB_MAX_AGE": 30 * DAY,
        # Seconds the previous refresh token still answers (with the current
        # generation) after a rotation: two tabs or a retried request. Past
        # it, presenting an old refresh token revokes the whole session.
        "SESSION_REUSE_GRACE_SECONDS": {"web": 30, "native": 60},
        # How long a request trusts the cached state of its session. A
        # revocation is immediate with a shared cache; this bounds the delay
        # when the cache write fails.
        "SESSION_STATE_CACHE_SECONDS": 60,
        # Days an ended session (revoked or expired) is kept before
        # ``purge_personal_data`` deletes it (encrypted IPs and user agent).
        "SESSION_RETENTION_DAYS": 30,
        # Accept tokens issued before sessions existed (no ``sid``) until they
        # expire, and adopt their refresh tokens into a session. Off since
        # 0.13.0; turn it on only to upgrade from 0.10.x or older without a
        # mass logout, and off again once those tokens expired.
        "SESSION_LEGACY_TOKENS": False,
        # --- Native apps (iOS/Android) under ``/api/native/v1/`` ---
        # Off answers every native route with 404 (see ``docs/mobile.md``).
        "NATIVE_API_ENABLED": False,
        # Oldest app version still served, per platform ({"ios": "2.1",
        # "android": "2.1"}): older apps get 426 ``client_update_required``.
        "NATIVE_MIN_VERSIONS": {},
        # Device keys (docs: mobile): "optional" binds a session to the key the
        # app sends in X-Device-Key, then every refresh must be signed by it;
        # "required" refuses a native sign-in without a key.
        "NATIVE_DEVICE_KEY": "optional",
        # Seconds a refresh proof's timestamp may differ from the server clock.
        "NATIVE_DEVICE_PROOF_SKEW": 300,
        # App attestation of every native sign-in: "off", "report" (record and
        # signal, never refuse) or "enforce" (refuse without a valid one).
        "ATTESTATION_MODE": "off",
        # Verifier per platform (dotted path to a class with ``verify``).
        "ATTESTATION_VERIFIERS": {
            "ios": "tripaulx.accounts.services.attestation.apple.AppAttestVerifier",
            "android": (
                "tripaulx.accounts.services.attestation.google.PlayIntegrityVerifier"
            ),
        },
        "ATTESTATION_CHALLENGE_TTL": 300,
        # App Attest: "production" or "development" (debug builds).
        "APP_ATTEST_ENVIRONMENT": "production",
        # Play Integrity: service account JSON (the text, or a path to it) that
        # may call the decode API; the device verdicts accepted (any of them);
        # the oldest token accepted, in seconds.
        "PLAY_INTEGRITY_CREDENTIALS": "",
        "PLAY_INTEGRITY_DEVICE_VERDICTS": (
            "MEETS_DEVICE_INTEGRITY",
            "MEETS_STRONG_INTEGRITY",
        ),
        "PLAY_INTEGRITY_MAX_AGE": 300,
        # Lifetimes of native sessions: access token, refresh token (a
        # session unused this long ends) and absolute maximum age.
        "SESSION_NATIVE_ACCESS_SECONDS": 15 * 60,
        "SESSION_NATIVE_IDLE_SECONDS": 30 * DAY,
        "SESSION_NATIVE_MAX_AGE": 90 * DAY,
        # --- Trusted devices ("trust this device" skips the 2FA) ---
        "TRUSTED_DEVICE_MAX_AGE": 30 * DAY,
        # Days an expired or removed trusted device (encrypted label, IP and
        # user agent) is kept before ``purge_personal_data`` deletes it.
        "TRUSTED_DEVICE_RETENTION_DAYS": 30,
        # Days an accepted, revoked or expired invitation (encrypted e-mail
        # and name) is kept before ``purge_personal_data`` deletes it.
        "INVITATION_RETENTION_DAYS": 90,
        # --- Recovery codes ---
        "RECOVERY_CODES_QUANTITY": 9,
        # --- Authenticator app (TOTP); empty issuer means APP_NAME ---
        "TOTP_ISSUER": "",
        # --- Passkeys (WebAuthn) ---
        # Empty RP ID means the request host (each workspace subdomain). Set
        # it only to pin a parent domain shared by every subdomain.
        "WEBAUTHN_RP_ID": "",
        # Empty means APP_NAME.
        "WEBAUTHN_RP_NAME": "",
        # Extra accepted origins besides the request's own (e.g. a frontend
        # served from another origin).
        "WEBAUTHN_ORIGINS": (),
        "WEBAUTHN_CHALLENGE_TTL": 300,
        # Demand user verification (biometrics or device PIN) in every passkey
        # ceremony instead of only asking for it.
        "WEBAUTHN_REQUIRE_UV": False,
        # --- Workspace signup (public schema) ---
        "SIGNUP_ENABLED": True,
        # --- Account registration (inside the current schema) ---
        # ``POST /api/auth/register/`` creates a member without an invitation
        # (consumer products). Off by default: workspaces are invite-only.
        "REGISTRATION_ENABLED": False,
        # Kinds of account the person chooses from, by key. Each one may name
        # user-model fields it accepts (``fields``) or demands (``required``):
        # {"broker": {"required": ("phone",), "fields": ("license",)}}.
        # Empty means a single kind of account and no ``profile`` input.
        "REGISTRATION_PROFILES": {},
        # User-model fields accepted (optional) whatever the profile.
        "REGISTRATION_FIELDS": (),
        # User-model field that stores the chosen profile key ("" = none; the
        # ``user_registered`` signal still carries it).
        "REGISTRATION_PROFILE_FIELD": "",
        # --- Invitations ---
        "INVITATION_TTL_SECONDS": 7 * DAY,
        # How an invitation reaches the person:
        # - "link": the e-mail carries a single-use link that creates the
        #   account (``invitations/accept/``);
        # - "informative": the e-mail only says who invited, where, with which
        #   role and until when, and names the central login page. No token
        #   leaves the server: the person proves the e-mail with a code there
        #   and creates the password (docs: accounts, central).
        "INVITATION_MODE": "link",
        # Link mode: link sent by e-mail. ``{origin}`` is the scheme and host
        # of the request that created the invitation; ``{token}`` the token.
        "INVITATION_ACCEPT_URL": "{origin}/accept-invitation?token={token}",
        # Informative mode: the central login page named in the e-mail.
        # ``{origin}`` is the public host (APP_HOST, else BASE_DOMAIN).
        "INVITATION_ENTRY_URL": "{origin}/",
        # Informative mode: user-model fields the person fills on first
        # access besides the name and the password, validated by the model
        # like REGISTRATION_FIELDS: {"required": (...), "fields": (...)}.
        "INVITATION_FIELDS": {},
    }
)
