"""Why an App Attest check failed (internal: the API answers one code)."""


class AppAttestError(Exception):
    """An attestation or assertion that does not hold; the text says why."""
