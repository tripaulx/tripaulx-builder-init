# tripaulx-sdk

The shared foundation of tripaulx-builders Django projects. It provides:

- multi-tenant Django 6 with **workspaces** (django-tenants, one PostgreSQL schema each);
- accounts with 2FA (mandatory by default), an authenticator app (TOTP) and passkeys;
- self-service registration inside a workspace, with account profiles;
- a central login for people in several workspaces, with a single-use entry pass;
- partner workspaces that create and operate client workspaces, with personal seats;
- a data key per workspace for encrypted fields and blind indexes;
- AI providers, agents and skills with cost tracking;
- governance and legal documents;
- a backlog of requests sent from any screen, with an encrypted screen crop;
- encrypted object storage.

It ships an API and the Django admin. There is no frontend, except the backlog
page: web components served from the package's static files.

> Version **0.8.0**; every release is listed in the
> [changelog](https://github.com/tripaulx/tripaulx-builder-init/blob/main/CHANGELOG.md).
> See the [project repository](https://github.com/tripaulx/tripaulx-builder-init)
> and its Copier template to start a new project.

## Install

```bash
uv add "tripaulx-sdk[storage,ai]"   # extras: storage, openai, anthropic, ai
```

Start new projects from the Copier template instead of wiring settings by hand:

```bash
uvx copier copy --trust gh:tripaulx/tripaulx-builder-init my-project
```

## Maintainer

Flavio Almeida Paulino ([f1@tripaulx.com](mailto:f1@tripaulx.com?subject=%5Btripaulx-sdk%5D)).

## License

MIT
