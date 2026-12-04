"""Shapes of the attestation routes of native apps."""

from __future__ import annotations

from rest_framework import serializers


class AttestChallengeResponse(serializers.Serializer):
    """A one-time challenge for this installation."""

    challenge = serializers.CharField()
    expires_in = serializers.IntegerField(help_text="Seconds.")


class AttestKeySerializer(serializers.Serializer):
    """An App Attest key and Apple's attestation of it."""

    challenge = serializers.CharField(max_length=128)
    key_id = serializers.CharField(
        max_length=64, help_text="As `DCAppAttestService.generateKey` gives it."
    )
    attestation = serializers.CharField(
        max_length=32768,
        help_text="Base64 of `attestKey(keyId, clientDataHash: sha256(challenge))`.",
    )


class AttestKeyResponse(serializers.Serializer):
    """The registered key, as later headers name it."""

    key_id = serializers.CharField()
