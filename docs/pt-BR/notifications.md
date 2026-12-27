# Central de notificações (`tripaulx.notifications`)

O que aconteceu, para cada pessoa de um workspace: uma lista dentro da aplicação e o mesmo aviso por e-mail e como push no celular.

- seu código chama `notify(user, kind, title, ...)`; o app grava o aviso, e o e-mail e o push saem pelo worker, depois do commit;
- cada projeto declara os seus **tipos** de notificação e os canais de cada um;
- cada pessoa desliga (ou liga) os canais, tipo por tipo; a lista dentro do app fica sempre ligada;
- por padrão, e-mail e push são só um **sinal**: o nome do tipo e um link. Título e texto só saem da aplicação nos tipos que dizem isso;
- o kit web traz o sino pronto (`useNotifications`); os apps nativos usam a mesma API.

Versão em inglês: [../notifications.md](../notifications.md).

## Instalar e ligar

`tripaulx.settings.apps` instala o app em todo schema de workspace (não no `public`). O template do projeto já monta as rotas:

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

Rode `migrate_schemas` depois de atualizar: a migration só cria três tabelas. O label do app é `tpsdk_notifications`, então o projeto pode manter um app próprio chamado `notifications`.

E-mail e push rodam como `django.tasks`: em produção, use o backend `database` com o worker ligado.

## Declarar os tipos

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

| Opção | Padrão | O que faz |
|---|---|---|
| `slug` | | Id estável. Os clientes escolhem o ícone por ele; nunca renomeie |
| `label` | | Nome nas preferências, e o texto que sai quando não há `preview` |
| `description` | `""` | Uma linha abaixo do nome, nas preferências |
| `tone` | `"info"` | `info`, `success`, `warning` ou `danger` |
| `channels` | `()` | `email` e/ou `push`, além da lista dentro do app |
| `opt_in` | `()` | Canais desligados até a pessoa ligar |
| `locked` | `()` | Canais que a pessoa não pode desligar (avisos de segurança) |
| `preview` | `False` | Manda título e texto por e-mail e push. Deixe desligado quando puderem citar uma pessoa ou uma mensagem: outras pessoas leem caixas de e-mail e telas bloqueadas |

Os tipos ficam no código: criar um não pede migration.

## Notificar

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
notify_many(team, "order_shipped", "...")  # cada pessoa uma vez
mark_read(user, url=f"/orders/{order.pk}")  # abriu a página por outro caminho
```

- **`key`** é o id do evento. A mesma chave para a mesma pessoa devolve a notificação que já existe e não envia nada: signals e novas tentativas podem chamar `notify` duas vezes.
- **`url`** é um caminho da aplicação (`/orders/1`) ou um endereço `https`; qualquer outra coisa gera `ValueError`.
- **`data`** fica gravado sem criptografia: ids e números, nunca dados pessoais. `title` e `body` são criptografados.
- **`channels`** reduz os canais só desta notificação. Nunca passa por cima do que a pessoa desligou.
- Usuário inativo não é notificado (`None`). Um tipo que ninguém registrou gera `UnknownKind`.
- O e-mail ou push não sai se a pessoa já leu a notificação.

## API

Sempre a lista de quem chama: nenhuma rota recebe um usuário.

| Rota | O que faz |
|---|---|
| `GET /api/v1/notifications/` | Da mais nova para a mais antiga, `{next, previous, results}` com cursor. `?unread=true`, `?page_size=` (30, até 100) |
| `GET /api/v1/notifications/unread/` | `{"count": 3}` |
| `POST /api/v1/notifications/read/` | `{"ids": [...]}` (até 200), ou `{}` para todas. Responde `{"updated": 2}` |
| `GET /api/v1/notifications/preferences/` | Os canais que o projeto entrega e, por tipo, `{channel, enabled, locked}` |
| `PATCH /api/v1/notifications/preferences/` | `{"kind", "channel", "enabled"}`; responde como o `GET`. Códigos: `unknown_kind`, `unknown_channel`, `channel_locked` |
| `PUT /api/native/v1/notifications/device/` | Apps nativos: `{"token", "environment"}` desta sessão, 204 |
| `DELETE /api/native/v1/notifications/device/` | Para o push neste celular, 204 |

Uma notificação: `id`, `kind`, `tone`, `title`, `body`, `url`, `data`, `read`, `created_at`. Os clientes precisam aceitar um `kind` que não conhecem (ícone padrão).

A lista, o contador e o "marcar como lida" dividem o limite `notifications` (120 por minuto por pessoa), então a consulta periódica não gasta o limite `user`.

## Web

Com o [kit web](frontend.md):

```tsx
const { session, status } = useWorkspaceSession(id);
const bell = useNotifications(session, {
  enabled: status === "signed-in",
  onNew: (items) => toast(items[0].title),
});
// bell.unread, bell.items, bell.hasMore, bell.loading, bell.error
// bell.load(), bell.loadMore(), bell.markRead(ids?), bell.api.preferences()
```

Chame uma vez só, no layout de quem está logado. Ele confere o contador a cada minuto com a aba visível, e quando a aba volta.

## Push

Instale `tripaulx-sdk[push]` e configure as credenciais das plataformas que você publica. Sem elas, o push simplesmente não aparece nas preferências.

| Opção (env no template) | Plataforma | Valor |
|---|---|---|
| `FCM_CREDENTIALS` (`APP_FCM_CREDENTIALS`) | Android | Conta de serviço do Firebase: o JSON, ou um caminho |
| `APNS_KEY` (`APP_APNS_KEY`) | iOS | Chave de autenticação do APNs: o texto do `.p8`, ou um caminho |
| `APNS_KEY_ID`, `APNS_TEAM_ID` | iOS | Ids da chave e do time |
| `APNS_TOPIC` | iOS | Bundle id do app |

O iOS vai direto para a Apple, então o app não precisa de SDK de terceiros. O system check `tripaulx.E009` aponta credenciais que nunca funcionariam.

No app, depois que a pessoa permite notificações:

1. pegue o token (`FirebaseMessaging.getInstance().token` no Android; `registerForRemoteNotifications()` no iOS, em hexadecimal);
2. envie com `PUT`, com o bearer e os [cabeçalhos nativos](mobile.md), a cada abertura e sempre que mudar. Uma build de desenvolvimento do iOS envia `"environment": "sandbox"`;
3. quando a pessoa abre a mensagem, leia `notification_id`, `kind` e `url` (`data` no Android, `userInfo` no iOS), marque como lida e abra o link.

No Android, crie o canal de notificação `default`.

O token pertence a uma sessão: sair da conta, ou encerrar a sessão por outro aparelho, para as mensagens. Um token que o serviço informa como morto é apagado. Se outra conta entra no mesmo celular, o token passa para ela. `session_required` (400) quer dizer que o access token não tem sessão nativa: entre de novo.

Para usar outro serviço, aponte `PUSH_PROVIDERS` (`{"ios": ..., "android": ...}`) para uma classe com `configured()` e `send(device, message)`.

## Opções

| Opção | Padrão | O que faz |
|---|---|---|
| `NOTIFICATIONS_BASE_URL` | `""` | Origem dos links nos e-mails, para um front end em outro host. Vazio: o endereço do workspace |
| `NOTIFICATIONS_PREFERENCES_PATH` | `""` | Página das preferências, com link nos e-mails |
| `NOTIFICATIONS_RETENTION_DAYS` | `180` | `purge_personal_data` apaga as mais antigas. `0` mantém todas |

O e-mail é o template `tripaulx/mail/notification.html` e `.txt`; sobrescreva como qualquer outro.

## Migrar de um app próprio

1. Registre os seus tipos e troque as suas chamadas por `notify`.
2. Copie as linhas numa migration de dados que dependa de `("tpsdk_notifications", "0001_initial")`. Crie pelo model, para o texto ser criptografado, e ajuste `created_at` com um `update()` depois. Mantenha os ids: os clientes podem ter guardado.
3. Aponte `api/v1/notifications/` para `tripaulx.notifications.api.urls`. Se você apaga contas no seu código, apague também `Notification` e `NotificationPreference`.
4. Apague a tabela antiga numa versão seguinte.
