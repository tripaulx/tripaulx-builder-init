# Backlog of requests (`tripaulx.backlog`)

Requests sent from any screen of the application, with a crop of that screen:

- right click on an empty area, drag a rectangle over the frozen screen, pick a kind (bug, fix, suggestion or question) and describe it;
- workspace admins handle every request on a timeline: status, reply, soft delete;
- whoever sent a request follows only their own, read-only;
- e-mails are a **signal** (number, kind and link). The description, the page, the reply and the crop never leave the application;
- the crop is stored **encrypted**, or not at all.

It ships an API **and** the page: two web components served from the package's static files, with no build step and no Node in your project.

Portuguese version: [pt-BR/backlog.md](pt-BR/backlog.md).

## Install and wire

`tripaulx.settings.apps` installs `tripaulx.backlog` in every workspace schema. The project template already mounts the routes:

```python
# config/urls.py (workspaces)
urlpatterns += [
    path("api/v1/backlog/", include("tripaulx.backlog.api.urls")),
]
if settings.DEBUG:
    # Playground of the components (404 unless DEBUG).
    urlpatterns += [path("backlog/", include("tripaulx.backlog.urls"))]
```

Run `migrate_schemas` after upgrading. The migration only creates the three tables of the app.

Screen crops need `tripaulx.storage` with a bucket **and** `FILE_ENCRYPTION_KEY` (see [storage](storage.md)). Without them a request with a crop is refused with 503 and nothing is stored; a text-only request still goes through.

## Web components

```html
<script type="module" src="/static/tripaulx/backlog/backlog.js"></script>

<!-- once, in the signed-in layout: turns on the right click -->
<tripaulx-backlog-capture></tripaulx-backlog-capture>

<!-- on the route of BACKLOG_PAGE_PATH (default /backlog) -->
<tripaulx-backlog-page></tripaulx-backlog-page>
```

The components call the API with the access token of your application:

```js
import { configure } from "/static/tripaulx/backlog/backlog.js";

configure({
  apiBase: "/api/v1/backlog/",                       // default
  getToken: async (forceRefresh) => accessToken,     // called again with true after a 401
  locale: "pt-BR",                                   // default: the page language
});
```

`getToken` may also be set on one element (`element.getToken = ...`).

| Element | Attributes | Methods |
|---|---|---|
| `<tripaulx-backlog-capture>` | `api-base`, `lang`, `theme` | `start({ fullScreen })` opens the flow from your own button; `refresh()` re-reads the permission; `permission` holds the last one |
| `<tripaulx-backlog-page>` | `api-base`, `lang`, `theme` | `reload()` |

- **Menu item and badge.** `fetchPermission()` (exported by `backlog.js`) returns `{ can_report, is_admin, new_count }`: show your "Requests" menu item when `can_report` or `is_admin` is true, and `new_count` as its badge. The capture element also fires `tripaulx-backlog:permission` on `document` every time it reads the permission, and every component fires `tripaulx-backlog:changed` after a request is sent, handled or deleted.
- **Where the browser menu stays.** On fields, links, media, selected text, with Shift + right click, and wherever your application already handles `contextmenu` (call `preventDefault`). Mark any other area with `data-backlog-native-menu`.
- **Deep link.** `?item=<id>` opens that request. The e-mails link to `<origin><BACKLOG_PAGE_PATH>?item=<id>`.
- **Languages.** English and pt-BR, chosen from `lang`, `configure({ locale })` or the page language.

### Theme

The components render in a shadow root and inherit the font of the page. Colours come from CSS custom properties, set anywhere above the elements:

```css
tripaulx-backlog-page, tripaulx-backlog-capture {
  --tripaulx-backlog-accent: #4f46e5;
  --tripaulx-backlog-accent-text: #ffffff;
  --tripaulx-backlog-radius: 8px;
}
```

Available: `--tripaulx-backlog-bg`, `-surface`, `-text`, `-muted`, `-border`, `-accent`, `-accent-text`, `-radius`, `-overlay` and `-font`. `theme="dark"` switches the defaults to a dark palette and `theme="auto"` follows the operating system.

### Playground

While `DEBUG` is on, `/backlog/` on a workspace shows both components on a sample screen. It requires a staff session of the workspace admin and gives the page a short-lived token of that user. It is a development tool and answers 404 in production, where `/backlog` belongs to your own front end.

## Who can do what

| Who | Can |
|---|---|
| Workspace owners and admins | send, see every request, change status and reply, delete, change the settings |
| Users listed in "who may send requests" | send, and see their own requests (read-only) |
| Everyone else | nothing; the right click stays the browser's |

## API (`/api/v1/backlog/`)

| Method and route | Who | What |
|---|---|---|
| `GET permission/` | signed in | `{ can_report, is_admin, new_count }` |
| `GET items/` | owner of the request or admin | paginated (20, `page_size` up to 100); filters `open=1`, `status`, `kind`, `created_by` |
| `POST items/` | reporters | multipart: `kind`, `description`, optional `screenshot`, `page_url` (a path), `page_title`, `context` (JSON string) |
| `GET items/{id}/` | owner or admin | one request; someone else's answers 404 |
| `PATCH items/{id}/` | admin | `status` and/or `reply`; closing notifies the sender |
| `DELETE items/{id}/` | admin | soft delete |
| `GET items/{id}/screenshot/` | owner or admin | the decrypted crop, streamed, `Cache-Control: private, no-store` |
| `GET`, `PATCH settings/` | admin | `notified_users` and `reporters` (never the domains) |
| `POST settings/reauth/passkey/` | admin | a passkey challenge of the signed-in account |
| `POST settings/domains/` | admin | `{ domain, password }` or `{ domain, ticket, credential }` |
| `DELETE settings/domains/{domain}/` | admin | removes the domain and its outside addresses |
| `POST settings/emails/` | admin | `{ email }`: adds a pending address and e-mails its code |
| `POST settings/emails/{id}/confirm/` | admin | `{ code }` (3 digits) |
| `POST settings/emails/{id}/resend/` | admin | a new code, at most one per minute |
| `DELETE settings/emails/{id}/` | admin | removes the address |

Every `settings/` route answers with the whole settings screen. Broken rules answer `{"detail": "..."}` with status 400.

Throttle scopes (in `tripaulx.settings.rest`): `backlog_submit` 30/hour, `backlog_reauth` 20/hour, `backlog_email_code` 20/hour and `backlog_email_confirm` 30/hour.

## Notices outside the application

The new-request e-mail can also go to people who have no account:

1. An admin adds a **trusted domain**, confirming with their password or a passkey of their own account. A passkey-only account cannot use the password here either.
2. The admin adds an address of that domain. A **3-digit code** goes to it, valid for 15 minutes, with at most 5 wrong attempts.
3. The owner of the address passes the code back, the admin types it, and the address starts receiving.

The domain is checked again when each e-mail is sent: removing a domain stops its addresses at once and deletes them. The code is stored only as an HMAC.

## Settings (`TRIPAULX`)

| Key | Default | Meaning |
|---|---|---|
| `BACKLOG_PAGE_PATH` | `"/backlog"` | Path of the page that mounts `<tripaulx-backlog-page>`; the e-mails link to it |
| `BACKLOG_SCREENSHOT_MAX_BYTES` | 10 MiB | Largest crop accepted from the browser |
| `BACKLOG_SCREENSHOT_MAX_INPUT_PIXELS` | 40,000,000 | Decompression-bomb guard on the crop as it arrives |
| `BACKLOG_SCREENSHOT_MAX_SIDE` | `2560` | Longest side of the stored crop |
| `BACKLOG_MAX_TRUSTED_DOMAINS` | `20` | Trusted domains per workspace |
| `BACKLOG_MAX_NOTICE_EMAILS` | `50` | Outside addresses per workspace |

The stored crop also follows the image door of `tripaulx.storage` (`MAX_IMAGE_BYTES` and `MAX_IMAGE_PIXELS`): it is reduced to fit, redrawn without metadata, and kept as PNG unless only a JPEG fits.

The e-mail templates are `tripaulx/mail/backlog_new_item`, `backlog_item_closed` and `backlog_notice_code` (`.html` and `.txt`); override them in your project's `templates/` folder like any other SDK e-mail.

## Third-party code

The screen is drawn with [modern-screenshot](https://github.com/qq15725/modern-screenshot) 4.7.0 (MIT), shipped unchanged under `static/tripaulx/backlog/vendor/` and loaded only when someone starts a request.

## Tests

```bash
cd sdk && uv run pytest tests/backlog
node --test "sdk/tests/backlog/js/*.test.mjs"   # pure functions of the components
```
