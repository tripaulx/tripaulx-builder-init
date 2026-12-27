"""Defaults of the notifications app, overridable through ``settings.TRIPAULX``."""

from tripaulx.core.conf import AppSettings

app_settings = AppSettings(
    {
        # Origin of the links in e-mails and push messages, for a front end on
        # another host. Empty: the address of the workspace.
        "NOTIFICATIONS_BASE_URL": "",
        # Path (or https URL) of the screen where a person picks the channels;
        # e-mails link to it. Empty: no link.
        "NOTIFICATIONS_PREFERENCES_PATH": "",
        # Days a notification is kept before ``purge_personal_data`` deletes
        # it, read or not. 0 keeps them.
        "NOTIFICATIONS_RETENTION_DAYS": 180,
        # Push provider of each platform (dotted path of a class with
        # ``configured()`` and ``send(device, message)``).
        "PUSH_PROVIDERS": {
            "ios": "tripaulx.notifications.services.push.apns.ApnsProvider",
            "android": "tripaulx.notifications.services.push.fcm.FcmProvider",
        },
        # Android: service account (the JSON, or the path of its file) allowed
        # to send Firebase Cloud Messaging messages. Empty: no Android push.
        "FCM_CREDENTIALS": "",
        # iOS: APNs authentication key (the .p8 text, or the path of its
        # file), its id, the team id and the app's bundle id.
        "APNS_KEY": "",
        "APNS_KEY_ID": "",
        "APNS_TEAM_ID": "",
        "APNS_TOPIC": "",
    }
)
