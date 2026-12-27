# Notification center (`tripaulx.notifications`)

What happened, for each person of a workspace: a list inside the application, and the same notice by e-mail and as a push message on their phone.

- your code calls `notify(user, kind, title, ...)`; the app stores it, and the e-mail and the push message leave from the worker, after the commit;
- each project declares its **kinds** of notification and the channels of each one;
- each person turns channels off (or on) kind by kind; the in-app list is always on;
- e-mails and push messages are a **signal** by default: the name of the kind and a link. Title and text only leave the application for kinds that say so;
- the web kit has the bell ready (`useNotifications`); native apps use the same API.

Portuguese version: [pt-BR/notifications.md](pt-BR/notifications.md).

## Install and wire

`tripaulx.settings.apps` installs the app in every workspace schema (not in `public`). The project template already mounts the routes:

```python
# config/urls.py (workspaces)
urlpatterns += [
    path("api/v1/notifications/", include("tripaulx.notifications.api.urls")),
    path(
        "api/native/v1/notifications/",
        include("tripaulx.notifications.api.urls_native"),
    ),
]
```

Run `migrate_schemas` after upgrading: the migration only creates three tables. Its app label is `tpsdk_notifications`, so a project may keep an app of its own called `notifications`.

E-mail and push run as `django.tasks`: in production use the `database` backend with the worker running.

## Declaring kinds

```python
# orders/apps.py
class OrdersConfig(AppConfig):
    def ready(self):
        from tripaulx.notifications.services import NotificationKind, register_kind

        register_kind(
            NotificationKind(
                "order_shipped",
                _("Order shipped"),
                description=_("When an order leaves the warehouse."),
                tone="success",
                channels=("email", "push"),
            )
        )
```

| Option | Default | What it does |
|---|---|---|
| `slug` | | Stable id. Clients pick the icon from it; never rename it |
| `label` | | Name in the preferences, and the text that leaves without `preview` |
| `description` | `""` | One line under the label, in the preferences |
| `tone` | `"info"` | `info`, `success`, `warning` or `danger` |
| `channels` | `()` | `email` and/or `push`, besides the in-app list |
| `opt_in` | `()` | Channels that stay off until the person turns them on |
| `locked` | `()` | Channels the person cannot turn off (security notices) |
| `preview` | `False` | Send title and text by e-mail and push. Leave it off when they may name a person or quote a message: mailboxes and lock screens are read by others |

Kinds live in code: adding one needs no migration.

## Notifying

```python
from tripaulx.notifications.services import mark_read, notify, notify_many

notify(
    order.customer,
    "order_shipped",
    _("Order %(number)s shipped") % {"number": order.number},
    body=_("It arrives in three days."),
    url=f"/orders/{order.pk}",
    key=f"order:{order.pk}:shipped",
    data={"order": str(order.pk)},
)
notify_many(team, "order_shipped", "...")  # each person once
mark_read(user, url=f"/orders/{order.pk}")  # they opened the page by another way
```

- **`key`** is the id of the event. The same key for the same person returns the notification that exists and sends nothing: signals and retries may call `notify` twice.
- **`url`** is a path of the application (`/orders/1`) or an `https` address; anything else raises `ValueError`.
- **`data`** is stored in clear: ids and numbers, never personal data. `title` and `body` are encrypted.
- **`channels`** narrows the channels for this one. It never overrides what the person turned off.
- An inactive user is not notified (`None`). A kind nobody registered raises `UnknownKind`.
- An e-mail or push message is not sent when the person already read the notification.

## API

Always the caller's own list: no route takes a user.

| Route | What it does |
|---|---|
| `GET /api/v1/notifications/` | Newest first, `{next, previous, results}` with a cursor. `?unread=true`, `?page_size=` (30, up to 100) |
| `GET /api/v1/notifications/unread/` | `{"count": 3}` |
| `POST /api/v1/notifications/read/` | `{"ids": [...]}` (up to 200), or `{}` for all. Answers `{"updated": 2}` |
| `GET /api/v1/notifications/preferences/` | The channels this project delivers and, per kind, `{channel, enabled, locked}` |
| `PATCH /api/v1/notifications/preferences/` | `{"kind", "channel", "enabled"}`; answers like `GET`. Codes: `unknown_kind`, `unknown_channel`, `channel_locked` |
| `PUT /api/native/v1/notifications/device/` | Native apps: `{"token", "environment"}` of this session, 204 |
| `DELETE /api/native/v1/notifications/device/` | Stop push messages on this phone, 204 |

A notification: `id`, `kind`, `tone`, `title`, `body`, `url`, `data`, `read`, `created_at`. Clients must accept a `kind` they do not know (a default icon).

The list, the badge and "mark as read" share the `notifications` throttle (120 per minute per person), so polling does not use up the `user` bucket.

## Web

With the [web kit](frontend.md#the-web-kit):

```tsx
const { session, status } = useWorkspaceSession(id);
const bell = useNotifications(session, {
  enabled: status === "signed-in",
  onNew: (items) => toast(items[0].title),
});
// bell.unread, bell.items, bell.hasMore, bell.loading, bell.error
// bell.load(), bell.loadMore(), bell.markRead(ids?), bell.api.preferences()
```

Call it once, in the signed-in layout. It checks the badge every minute while the tab is visible, and when the tab is back.

## Push messages

Install `tripaulx-sdk[push]` and set the credentials of the platforms you ship. Without them push is simply not offered in the preferences.

| Option (env in the template) | Platform | Value |
|---|---|---|
| `FCM_CREDENTIALS` (`APP_FCM_CREDENTIALS`) | Android | Firebase service account: the JSON, or a path |
| `APNS_KEY` (`APP_APNS_KEY`) | iOS | APNs authentication key: the `.p8` text, or a path |
| `APNS_KEY_ID`, `APNS_TEAM_ID` | iOS | Ids of the key and of the team |
| `APNS_TOPIC` | iOS | Bundle id of the app |

iOS goes straight to Apple, so the app needs no third-party SDK. The system check `tripaulx.E009` reports credentials that could never work.

In the app, after the person allows notifications:

1. get the token (`FirebaseMessaging.getInstance().token` on Android; `registerForRemoteNotifications()` on iOS, in hex);
2. `PUT` it with the bearer and the [native headers](mobile.md#headers), on every start and whenever it changes. A development build of iOS sends `"environment": "sandbox"`;
3. when a message is opened, read `notification_id`, `kind` and `url` from it (Android `data`, iOS `userInfo`), mark it as read and open the link.

On Android, create the notification channel `default`.

A token belongs to a session: signing out, or revoking the session from another device, stops the messages. A token the service reports as dead is deleted. If another account signs in on the same phone, the token moves to it. `session_required` (400) means the access token has no native session: sign in again.

To use another service, point `PUSH_PROVIDERS` (`{"ios": ..., "android": ...}`) at a class with `configured()` and `send(device, message)`.

## Options

| Option | Default | What it does |
|---|---|---|
| `NOTIFICATIONS_BASE_URL` | `""` | Origin of the links in e-mails, for a front end on another host. Empty: the workspace's address |
| `NOTIFICATIONS_PREFERENCES_PATH` | `""` | Page of the preferences, linked from the e-mails |
| `NOTIFICATIONS_RETENTION_DAYS` | `180` | `purge_personal_data` deletes older ones. `0` keeps them |

The e-mail is the template `tripaulx/mail/notification.html` and `.txt`; override them like any other.

## Moving from an app of your own

1. Register your kinds and replace your calls by `notify`.
2. Copy the rows in a data migration that depends on `("tpsdk_notifications", "0001_initial")`. Create them through the model, so the text is encrypted, and set `created_at` with an `update()` afterwards. Keep the ids: clients may hold them.
3. Point `api/v1/notifications/` at `tripaulx.notifications.api.urls`. If you erase accounts by hand, erase `Notification` and `NotificationPreference` too.
4. Drop your old table in a later release.
