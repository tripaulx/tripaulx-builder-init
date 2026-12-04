"""Refusals of app attestation and device keys (native routes only)."""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from ..errors import NativeRefused


class AttestationRequired(NativeRefused):
    """``ATTESTATION_MODE`` is ``enforce`` and the sign-in carried no evidence."""

    status_code = 403
    code = "attestation_required"
    default_message = _("Send the attestation of the app (X-Attestation).")


class AttestationFailed(NativeRefused):
    """The evidence did not prove a genuine app on a genuine device."""

    status_code = 403
    code = "attestation_failed"
    default_message = _("The app could not be verified.")


class DeviceKeyRequired(NativeRefused):
    """``NATIVE_DEVICE_KEY`` is ``required`` and the sign-in sent no key."""

    code = "device_key_required"
    default_message = _("Send the public key of this device (X-Device-Key).")


class DeviceKeyInvalid(NativeRefused):
    """``X-Device-Key`` is malformed, or names a key this app does not own."""

    code = "device_key_invalid"
    default_message = _("The device key is not valid.")


class DeviceProofRequired(NativeRefused):
    """A refresh of a device-bound session came without ``X-Device-Proof``."""

    status_code = 401
    code = "device_proof_required"
    default_message = _("Sign the refresh with the key of this device.")


class DeviceProofInvalid(NativeRefused):
    """The proof was not signed by the session's device key, or is too old."""

    status_code = 401
    code = "device_proof_invalid"
    default_message = _("The device proof is not valid.")
