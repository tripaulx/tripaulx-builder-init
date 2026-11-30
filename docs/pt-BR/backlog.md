# Backlog de solicitações (`tripaulx.backlog`)

Solicitações enviadas de qualquer tela da aplicação, com um recorte dessa tela:

- botão direito numa área vazia, arraste um retângulo sobre a tela congelada, escolha o tipo (erro, correção, sugestão ou dúvida) e descreva;
- os administradores do workspace tratam todas numa timeline: status, resposta e exclusão lógica;
- quem enviou acompanha só as próprias, em modo leitura;
- os e-mails são **só um sinal** (número, tipo e link). A descrição, a página, a resposta e o recorte nunca saem da aplicação;
- o recorte é guardado **cifrado**, ou não é guardado.

O app entrega a API **e** a página: dois web components servidos como static do próprio pacote, sem build e sem Node no seu projeto.

English version: [../backlog.md](../backlog.md).

## Instalação e rotas

`tripaulx.settings.apps` instala `tripaulx.backlog` em todo schema de workspace. O template de projeto já monta as rotas:

```python
# config/urls.py (workspaces)
urlpatterns += [
    path("api/v1/backlog/", include("tripaulx.backlog.api.urls")),
]
if settings.DEBUG:
    # Playground dos componentes (404 fora de DEBUG).
    urlpatterns += [path("backlog/", include("tripaulx.backlog.urls"))]
```

Rode `migrate_schemas` depois de atualizar. A migration só cria as três tabelas do app.

O recorte de tela precisa do `tripaulx.storage` com um bucket **e** com `FILE_ENCRYPTION_KEY` (veja [storage](storage.md)). Sem isso, a solicitação com recorte é recusada com 503 e nada é gravado; a solicitação só com texto continua funcionando.

## Web components

```html
<script type="module" src="/static/tripaulx/backlog/backlog.js"></script>

<!-- uma vez, no layout logado: liga o botão direito -->
<tripaulx-backlog-capture></tripaulx-backlog-capture>

<!-- na rota de BACKLOG_PAGE_PATH (padrão /backlog) -->
<tripaulx-backlog-page></tripaulx-backlog-page>
```

Os componentes chamam a API com o token de acesso da sua aplicação:

```js
import { configure } from "/static/tripaulx/backlog/backlog.js";

configure({
  apiBase: "/api/v1/backlog/",                       // padrão
  getToken: async (forceRefresh) => accessToken,     // chamado de novo com true depois de um 401
  locale: "pt-BR",                                   // padrão: o idioma da página
});
```

`getToken` também pode ser definido num elemento só (`elemento.getToken = ...`).

| Elemento | Atributos | Métodos |
|---|---|---|
| `<tripaulx-backlog-capture>` | `api-base`, `lang`, `theme` | `start({ fullScreen })` abre o fluxo a partir de um botão seu; `refresh()` relê a permissão; `permission` guarda a última |
| `<tripaulx-backlog-page>` | `api-base`, `lang`, `theme` | `reload()` |

- **Item de menu e contador.** `fetchPermission()` (exportada por `backlog.js`) devolve `{ can_report, is_admin, new_count }`: mostre o item "Solicitações" do seu menu quando `can_report` ou `is_admin` for verdadeiro, e `new_count` como contador. O elemento de captura também dispara `tripaulx-backlog:permission` no `document` sempre que lê a permissão, e todo componente dispara `tripaulx-backlog:changed` depois que uma solicitação é enviada, tratada ou excluída.
- **Onde o menu do navegador continua.** Em campos, links, mídia, texto selecionado, com Shift + botão direito e onde a sua aplicação já trata `contextmenu` (com `preventDefault`). Marque qualquer outra área com `data-backlog-native-menu`.
- **Link direto.** `?item=<id>` abre aquela solicitação. Os e-mails apontam para `<origem><BACKLOG_PAGE_PATH>?item=<id>`.
- **Idiomas.** Inglês e pt-BR, escolhidos por `lang`, `configure({ locale })` ou pelo idioma da página.

### Tema

Os componentes renderizam num shadow root e herdam a fonte da página. As cores vêm de propriedades CSS, definidas em qualquer ponto acima dos elementos:

```css
tripaulx-backlog-page, tripaulx-backlog-capture {
  --tripaulx-backlog-accent: #4f46e5;
  --tripaulx-backlog-accent-text: #ffffff;
  --tripaulx-backlog-radius: 8px;
}
```

Disponíveis: `--tripaulx-backlog-bg`, `-surface`, `-text`, `-muted`, `-border`, `-accent`, `-accent-text`, `-radius`, `-overlay` e `-font`. `theme="dark"` troca os padrões por uma paleta escura e `theme="auto"` segue o sistema operacional.

### Playground

Com `DEBUG` ligado, `/backlog/` num workspace mostra os dois componentes numa tela de exemplo. Exige sessão de staff no admin do workspace e entrega à página um token de curta duração desse usuário. É uma ferramenta de desenvolvimento e responde 404 em produção, onde `/backlog` pertence ao seu front-end.

## Quem pode o quê

| Quem | Pode |
|---|---|
| Proprietários e administradores do workspace | enviar, ver todas as solicitações, mudar status e responder, excluir, alterar as configurações |
| Usuários marcados em "quem pode enviar solicitações" | enviar e ver as próprias solicitações (somente leitura) |
| Os demais | nada; o botão direito continua sendo o do navegador |

## API (`/api/v1/backlog/`)

| Método e rota | Quem | O quê |
|---|---|---|
| `GET permission/` | logado | `{ can_report, is_admin, new_count }` |
| `GET items/` | dono da solicitação ou admin | paginado (20, `page_size` até 100); filtros `open=1`, `status`, `kind`, `created_by` |
| `POST items/` | quem pode enviar | multipart: `kind`, `description`, `screenshot` opcional, `page_url` (um caminho), `page_title`, `context` (string JSON) |
| `GET items/{id}/` | dono ou admin | uma solicitação; a de outra pessoa responde 404 |
| `PATCH items/{id}/` | admin | `status` e/ou `reply`; encerrar avisa quem enviou |
| `DELETE items/{id}/` | admin | exclusão lógica |
| `GET items/{id}/screenshot/` | dono ou admin | o recorte decifrado, em streaming, com `Cache-Control: private, no-store` |
| `GET`, `PATCH settings/` | admin | `notified_users` e `reporters` (nunca os domínios) |
| `POST settings/reauth/passkey/` | admin | um desafio de passkey da conta logada |
| `POST settings/domains/` | admin | `{ domain, password }` ou `{ domain, ticket, credential }` |
| `DELETE settings/domains/{domain}/` | admin | remove o domínio e os e-mails externos dele |
| `POST settings/emails/` | admin | `{ email }`: cadastra um e-mail pendente e envia o código |
| `POST settings/emails/{id}/confirm/` | admin | `{ code }` (3 dígitos) |
| `POST settings/emails/{id}/resend/` | admin | um código novo, no máximo um por minuto |
| `DELETE settings/emails/{id}/` | admin | remove o e-mail |

Toda rota de `settings/` responde com a tela de configurações inteira. Regras violadas respondem `{"detail": "..."}` com status 400.

Escopos de throttle (em `tripaulx.settings.rest`): `backlog_submit` 30/hora, `backlog_reauth` 20/hora, `backlog_email_code` 20/hora e `backlog_email_confirm` 30/hora.

## Avisos para fora da aplicação

O e-mail de nova solicitação também pode ir para pessoas sem conta:

1. Um admin adiciona um **domínio de confiança**, confirmando com a própria senha ou com uma passkey da própria conta. Uma conta que entra só por passkey também não pode usar a senha aqui.
2. O admin cadastra um e-mail desse domínio. Um **código de 3 dígitos** vai para ele, válido por 15 minutos, com no máximo 5 tentativas erradas.
3. O dono do e-mail repassa o código, o admin digita, e o e-mail passa a receber.

O domínio é conferido de novo a cada envio: remover um domínio corta os e-mails dele na hora e os apaga. O código é guardado só como HMAC.

## Configurações (`TRIPAULX`)

| Chave | Padrão | Significado |
|---|---|---|
| `BACKLOG_PAGE_PATH` | `"/backlog"` | Caminho da página que monta `<tripaulx-backlog-page>`; os e-mails apontam para ele |
| `BACKLOG_SCREENSHOT_MAX_BYTES` | 10 MiB | Maior recorte aceito do navegador |
| `BACKLOG_SCREENSHOT_MAX_INPUT_PIXELS` | 40.000.000 | Proteção contra bomba de descompressão no recorte que chega |
| `BACKLOG_SCREENSHOT_MAX_SIDE` | `2560` | Maior lado do recorte guardado |
| `BACKLOG_MAX_TRUSTED_DOMAINS` | `20` | Domínios de confiança por workspace |
| `BACKLOG_MAX_NOTICE_EMAILS` | `50` | E-mails externos por workspace |

O recorte guardado também segue a porta de imagem do `tripaulx.storage` (`MAX_IMAGE_BYTES` e `MAX_IMAGE_PIXELS`): ele é reduzido para caber, redesenhado sem metadados e mantido em PNG, a menos que só um JPEG caiba.

Os templates de e-mail são `tripaulx/mail/backlog_new_item`, `backlog_item_closed` e `backlog_notice_code` (`.html` e `.txt`); sobrescreva-os na pasta `templates/` do projeto como qualquer outro e-mail do SDK.

## Código de terceiros

A tela é desenhada com [modern-screenshot](https://github.com/qq15725/modern-screenshot) 4.7.0 (MIT), incluído sem alterações em `static/tripaulx/backlog/vendor/` e carregado só quando alguém inicia uma solicitação.

## Testes

```bash
cd sdk && uv run pytest tests/backlog
node --test "sdk/tests/backlog/js/*.test.mjs"   # funções puras dos componentes
```
