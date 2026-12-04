# Contas, cadastro e e-mail

`tripaulx.accounts` cobre o cadastro de workspace, o cadastro de conta dentro
de um workspace, o login com segundo fator (obrigatório por padrão), o aplicativo autenticador (TOTP), passkeys, códigos de
recuperação, dispositivos confiáveis, redefinição e troca de senha, membros
do workspace e convites. `tripaulx.mail` envia os e-mails pelo Mailgun. Apps
nativos de iOS e Android usam os mesmos fluxos em `/api/native/v1/`: veja
[mobile](mobile.md).

Versão em inglês (a fonte): [../accounts.md](../accounts.md).

## Ligação

O template do projeto já faz tudo isto.

```python
# config/settings/base_parts/rest.py
from tripaulx.settings.rest import rest_framework, simple_jwt, spectacular

REST_FRAMEWORK = rest_framework()  # TenantJWTAuthentication, throttles
SIMPLE_JWT = simple_jwt(get_env("JWT_SIGNING_KEY", ""))  # vazio: SECRET_KEY
SPECTACULAR_SETTINGS = spectacular("Acme API")  # docs só para admins
```

```python
# config/urls.py (workspaces)
(path("api/auth/", include("tripaulx.accounts.api.urls")),)
(path("api/workspace/", include("tripaulx.accounts.api.urls_workspace")),)
(path("api/native/v1/auth/", include("tripaulx.accounts.api.urls_native")),)

# config/urls_public.py (domínio raiz)
(path("api/auth/", include("tripaulx.accounts.api.urls_public")),)  # cadastro
(path("api/auth/", include("tripaulx.accounts.api.urls")),)
(path("api/native/v1/auth/", include("tripaulx.accounts.api.urls_native")),)
```

`tripaulx.settings.apps` instala `rest_framework`, `drf_spectacular`,
`corsheaders`, `rest_framework_simplejwt.token_blacklist` (em todo schema,
junto dos usuários) e `tripaulx.mail` (só no schema public).

## Fluxos

### Cadastro (schema public)

1. `POST /api/auth/signup/` com
   `{email, full_name, password, password_confirm, workspace_name, slug?}`.
   O nome completo vira `first_name` (primeira palavra) e `last_name` (o resto).
   Sem `slug`, ele sai do nome (`Acme Ltda` → `acme_ltda`).
2. O SDK valida o slug (palavras reservadas, formato, disponibilidade) e a
   senha, e cria o `Workspace`, o schema (todas as migrations de tenant) e o
   `Domain` `<slug>.<BASE_DOMAIN>` numa única transação.
3. Dentro do schema novo, cria o owner (`role=owner`, `email_verified=False`)
   e envia o código de confirmação por e-mail.
4. A resposta é `201` com `workspace_slug`, `workspace_name`,
   `workspace_domain`, `workspace_url`, `api_url`, `email`,
   `email_verification_required` e `session` (`null` enquanto o e-mail
   precisa ser confirmado).
5. Signals: `tripaulx.tenants.signals.workspace_created` (após o commit) e
   `tripaulx.accounts.signals.user_signed_up`.

Criar um schema leva cerca de um segundo com as apps do SDK; o tempo cresce
com as migrations de tenant do projeto. O cadastro é protegido por
`SIGNUP_ENABLED` e pelo throttle `auth_register`.

`GET /api/auth/workspaces/<slug>/` (schema public, anônimo, throttle
`auth_lookup`) responde às telas "qual workspace?" e "este endereço está
livre?": `{slug, exists, available, name, reason, workspace_url, api_url}`.

### Cadastro de conta (dentro de um workspace)

O signup cria um workspace. O cadastro de conta adiciona uma pessoa ao
workspace visitado, sem convite: serve para produtos de consumidor (um portal
cujos visitantes criam conta) e vem **desligado por padrão**.

1. `POST /api/auth/register/` com
   `{email, full_name, password, password_confirm, profile?, ...campos extras}`.
2. O SDK valida a pessoa e a senha, o perfil e os campos extras dele, cria o
   usuário com `role=member` e envia o código de confirmação por e-mail.
3. A resposta é `201` com `email`, `profile`, `email_verification_required`
   e `session`. A pessoa confirma o código em `email/verify/`, que já faz o
   login.
4. Um e-mail que já tem conta responde `400` com `field: "email"`. Se essa
   conta ainda não foi confirmada, um código novo é enviado e a resposta traz
   `email_verification_required: true`, para o cliente abrir a tela do
   código. A primeira senha nunca é substituída.
5. Signal: `tripaulx.accounts.signals.user_registered` (`user`, `profile`,
   `extra`).

**Perfis** são os tipos de conta entre os quais a pessoa escolhe. Os campos
extras são campos do model `User` do projeto e são validados pelo próprio
campo do model (tipo, tamanho, validadores), então a regra fica num lugar só:

```python
# users/models.py
from tripaulx.vault.pii.fields import PersonalTextField


class User(AbstractTripaulxUser):
    phone = PersonalTextField(max_length=20, blank=True, validators=[validate_phone])
    account_type = models.CharField(max_length=16, blank=True)


# config/settings/base_parts/tripaulx.py
TRIPAULX = {
    "REGISTRATION_ENABLED": True,
    "REGISTRATION_PROFILES": {
        "buyer": {},
        "owner": {"required": ("phone",)},
        "broker": {"required": ("phone",), "fields": ("license",)},
    },
    "REGISTRATION_FIELDS": ("phone",),  # opcional em todo perfil
    "REGISTRATION_PROFILE_FIELD": "account_type",  # onde a chave é gravada
}
```

Um campo com dado pessoal (telefone, documento) é um `PersonalTextField`,
cifrado em repouso; veja [privacidade](privacy.md).

Com perfis configurados, `profile` é obrigatório e precisa ser uma das
chaves. Campos que o perfil não lista são ignorados. O cadastro nunca grava
`role`, `is_staff`, `is_superuser`, `email_verified` nem os outros campos de
acesso: citar um deles nas configurações levanta `ImproperlyConfigured`.

Papel e perfil são coisas diferentes. O papel (`owner`, `admin`, `member`) é
a permissão dentro do workspace; o perfil é o tipo de cliente que a pessoa é.
Quem se cadastra é sempre `member`.

### O que o cliente precisa saber antes

`GET /api/auth/config/` (anônimo, em todo schema) devolve o que o cliente lê
antes de desenhar as telas: `signup_enabled`, `registration_enabled`,
`registration_profiles` (chave, campos obrigatórios e opcionais),
`registration_fields`, `email_verification_required`, `email_available` (se
o e-mail enviado chega a alguém), `mfa_policy`, `base_domain`,
`workspace_origin_template` (`https://{subdomain}.example.com`),
`workspace_routing`, `workspace_url_template` e como um front end de navegador
guarda as sessões: `central_login_enabled`, `central_session_cookie` e
`refresh_cookie`; e `native_api_enabled` (as rotas nativas respondem).

### Erros

Todo erro responde `{detail, code, ...}`. `detail` é a mensagem traduzida;
`code` é estável e é nele que o cliente decide o que fazer. O
`EXCEPTION_HANDLER` do SDK (`tripaulx.core.api.exception_handler`, ligado por
`rest_framework()`) dá um `code` a todo erro de toda view, só acrescentando
chaves, nunca removendo:

| Código | Status | Quando |
|---|---|---|
| `invalid` | 400 | validação de serializer, ou recusa genérica de um serviço |
| `parse_error`, `unsupported_media_type` | 400, 415 | corpo que não é JSON (ou não é do tipo declarado) |
| `installation_id_required` | 400 | rota nativa sem um `X-Installation-Id` válido ([mobile](mobile.md)) |
| `ticket_expired`, `invalid_code`, `totp_failed`, `passkey_failed`, `passkey_unavailable`, `password_rejected` (com `field`), `membership_rejected` | 400 | os fluxos de conta |
| `not_authenticated` | 401 | sem bearer onde ele é exigido |
| `authentication_failed`, `token_not_valid` | 401 | bearer ruim; token malformado, vencido ou de outro workspace (SimpleJWT) |
| `invalid_credentials`, `pass_refused`, `invalid_password` | 401 | o login e o login central |
| `session_revoked` | 401 | a sessão terminou (saída, revogação, troca de senha, refresh token reutilizado, usuário inativo); também no access token dessa sessão |
| `session_expired` | 401 | a sessão chegou à idade máxima ou o refresh token expirou; a sessão central terminou |
| `permission_denied` | 403 | uma classe de permissão recusou |
| `browser_not_allowed` | 403 | um navegador (`Origin` ou `Sec-Fetch-*`) chamou uma rota nativa |
| `passkey_required`, `email_verification_required`, `login_forbidden`, `password_required`, `forbidden` | 403 | os fluxos de conta |
| `not_found` | 404 | objeto desconhecido, ou endpoint que não existe aqui (uma rota nativa com `NATIVE_API_ENABLED` desligado) |
| `method_not_allowed`, `not_acceptable` | 405, 406 | |
| `throttled` | 429 | throttle do DRF, com `retry_after` (segundos) e `Retry-After` |
| `locked`, `too_many_codes`, `code_locked` | 429 | bloqueios, com `retry_after` e `Retry-After` |
| `server_error` | 500 | erro inesperado com `DEBUG` desligado |

Erros de validação mantêm as chaves de campo do DRF no topo e ganham `code`
(`invalid`), `detail` (a primeira mensagem) e `fields`
(`{campo: [mensagens]}`). Um campo chamado `code`, `detail` ou `fields` só
aparece dentro de `fields`, então leia as mensagens ali. Um erro inesperado vai
para o log (com mascaramento) e ainda é enviado a `got_request_exception`, para
os rastreadores de erro o verem; com `DEBUG` ligado ele se propaga como antes.
Um projeto que define o próprio `EXCEPTION_HANDLER` mantém `{detail, code}` nos
erros do SDK (as views de conta fazem isso sozinhas).

As rotas anônimas (login e seus passos, login por passkey, confirmação de
e-mail, redefinição de senha, cadastro de conta, cadastro de workspace, aceite
de convite, a consulta de workspace e a configuração) não usam bearer: um
`Authorization` vencido é ignorado ali em vez de responder 401.

### OpenAPI

Todo endpoint de autenticação e do login central documenta a requisição, a
resposta 2xx (com `oneOf` quando um passo responde um desafio ou uma sessão) e
os erros (o componente `Error`, com os códigos de cada status na descrição). A
suíte de testes do SDK gera os dois URLconfs com
`manage.py spectacular --validate --fail-on-warn`, então um cliente gerado dos
fluxos de login e do login central bate com o servidor. No modo cookie, os
campos `refresh`, `session` e `device_token` não vêm no corpo (são opcionais no
schema).

### Confirmação de e-mail

`POST /api/auth/email/verify/` com `{email, code}` marca o endereço como
confirmado e devolve os tokens (o código prova o acesso à caixa).
`POST /api/auth/email/resend/` envia um código novo; a resposta é sempre a
mesma, exista a conta ou não.

Com `EMAIL_VERIFICATION_REQUIRED` desligado (por exemplo, enquanto não há
provedor de e-mail), o signup e o cadastro de conta criam a conta já
confirmada, não enviam código e respondem com `session` (`access`, `refresh`,
`user`); o login deixa de pedir o código às contas não confirmadas.

### Login e o segundo fator

1. `POST /api/auth/login/` com `{email, password, device_token?}`.
   - Credenciais erradas: `401`.
   - Conta "somente passkey" (senha certa): `403` com `passkey_required`.
   - E-mail não confirmado: `403` com `email_verification_required` (um
     código é enviado).
   - Um `device_token` válido (dispositivo confiável) pula o segundo fator e
     devolve os tokens.
   - Senão: `{mfa_required, ticket, mfa_method}`. `mfa_method` é `totp` quando
     o aplicativo está confirmado (nenhum e-mail é enviado), senão `email`
     (com `masked_email`).
2. `POST /api/auth/login/verify/` com `{ticket, code, trust_device?,
   device_label?}`. O campo `code` aceita o código do aplicativo, o do e-mail
   ou um código de recuperação. Com `trust_device`, a resposta traz
   `device_token` e `device_token_max_age`.
3. `POST /api/auth/login/resend/` com `{ticket}` envia um novo código por
   e-mail (nunca para quem usa o aplicativo; mesma resposta em todo caso).

O ticket é assinado, expira em `LOGIN_TICKET_TTL_SECONDS` e é preso ao
schema. Contas privilegiadas (owner, admin, staff) sem aplicativo nem passkey
recebem `mfa_setup_required: true` no usuário, para o cliente pedir um fator
forte.

`MFA_POLICY` decide quem passa pela segunda etapa:

| Valor | Quem precisa do segundo fator |
|---|---|
| `always` (padrão) | Todos |
| `privileged` | Staff, owners e admins; os demais entram só com a senha |
| `optional` | Ninguém |

Qualquer que seja a política, quem ligou o aplicativo autenticador sempre é
cobrado, e um valor desconhecido vale como `always`. Quando não há segundo
fator a cobrar, `login/` já responde com os tokens e o signal
`user_logged_in_2fa` informa `method="password"`.

### Tokens presos ao workspace

Todo JWT carrega o claim `schema`. A `TenantJWTAuthentication` recusa token
emitido em outro schema (os ids de usuário se repetem entre schemas), e o
refresh e o logout também (`TenantRefreshToken`). O refresh tem throttle
próprio (`auth_refresh`).

### Sessões

Todo login abre uma `AuthSession` (no schema onde a conta mora): uma por
dispositivo, a **família** dos refresh tokens dele. Cada token leva o id da
sessão (`sid`) e o refresh token, a geração dele (`gen`).

| | Web | App nativo ([mobile](mobile.md)) |
|---|---|---|
| Access token | 30 minutos (`SIMPLE_JWT["ACCESS_TOKEN_LIFETIME"]`) | 15 minutos (`SESSION_NATIVE_ACCESS_SECONDS`, template: `APP_NATIVE_ACCESS_MINUTES`) |
| Refresh token: a sessão acaba se ficar esse tempo sem uso | 12 horas (`SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"]`) | 30 dias (`SESSION_NATIVE_IDLE_SECONDS`, `APP_NATIVE_REFRESH_DAYS`) |
| Sessão: máximo absoluto, nunca renovada além dele | 30 dias (`SESSION_WEB_MAX_AGE`, template: `APP_WEB_SESSION_MAX_DAYS`) | 90 dias (`SESSION_NATIVE_MAX_AGE`, `APP_NATIVE_SESSION_MAX_DAYS`) |
| Tolerância do refresh token anterior | 30 segundos (`SESSION_REUSE_GRACE_SECONDS["web"]`) | 60 segundos (`["native"]`) |

Uma sessão pertence ao seu canal: um refresh token web apresentado numa rota
nativa, ou um nativo numa rota web, revoga a sessão (`cross_channel`), e um
refresh token nativo apresentado por outra instalação também
(`installation_mismatch`). Access tokens valem em toda rota com bearer,
qualquer que seja o canal.

Antes das sessões, uma sessão web se renovava para sempre enquanto houvesse
refresh a cada 12 horas; agora o navegador entra de novo depois de 30 dias.
Aumente `APP_WEB_SESSION_MAX_DAYS` para sessões mais longas. O `exp` do
refresh token e o `Max-Age` do cookie de refresh nunca passam do máximo da
sessão.

O **refresh** (`POST token/refresh/`) trava a linha da sessão e:

- gira a geração atual (`gen + 1`) e responde o par novo;
- responde à geração anterior, dentro da tolerância, com o par *atual* de novo
  (duas abas, uma requisição repetida): as duas convergem num token só;
- revoga a sessão inteira para qualquer geração mais antiga, uma cópia que
  alguém guardou, e responde 401 `session_revoked`. O sinal
  `refresh_reuse_detected` dispara e a trilha de auditoria do workspace
  registra `auth.refresh_reuse`.

O cliente guarda só o último refresh token que recebeu e nunca repete um
refresh com um token velho depois da tolerância.

**A revogação é imediata.** A `TenantJWTAuthentication` também recusa o access
token de uma sessão encerrada (401 `session_revoked`). O estado da sessão fica
em cache (`SESSION_STATE_CACHE_SECONDS`, 60): a revogação o apaga na hora e,
no commit, grava "revogada" pelo tempo de vida de um access token. Com cache
compartilhado (Redis), todo processo recusa o token na hora; com cache por
processo (`LocMemCache`), os outros descobrem em até 60 segundos, e o
`check --deploy` registra isso: uma nota (`tripaulx.I002`), ou um aviso
(`tripaulx.W002`) quando a API nativa está ligada. Se o cache falhar, o banco
responde.
O `CHECK_REVOKE_TOKEN` do SimpleJWT fica desligado: a checagem da sessão cobre
a troca de senha e todo outro encerramento.

| O que encerra sessões | Quais | `revoked_reason` |
|---|---|---|
| `POST logout/` | a sessão do bearer e a família do refresh token enviado (corpo ou cookie) | `logout` |
| `POST logout/` com `{"everywhere": true}` | todas do usuário | `logout_everywhere` |
| `POST logout/` nativo | a família do refresh token enviado e a do bearer, se houver (um token mais velho que a geração atual, fora da tolerância, é reuso: `reuse`, reportado como no refresh) | `logout` |
| `DELETE sessions/<id>/` | aquela, do próprio usuário (a atual = logout) | `revoked` |
| `POST sessions/revoke-others/` | todas menos a do bearer | `revoked_others` |
| Troca de senha | todas menos a atual, que gira | `password_changed` |
| Redefinição de senha | todas | `password_reset` |
| Membro desativado, assento de parceiro revogado | todas | `deactivated` |
| Refresh token reutilizado (uma geração velha, ou um token antigo de novo depois da tolerância) | aquela sessão | `reuse` |
| Refresh token do outro canal, ou de outra instalação | aquela sessão | `cross_channel`, `installation_mismatch` |
| Refresh de usuário inativo | aquela sessão | `inactive` |
| Ação do admin "Encerrar as sessões selecionadas", ou excluir uma sessão no admin | as selecionadas | `admin` |

Cada revogação envia `session_revoked` (`user_id`, `session_ids`, `reason`).
Uma sessão já revogada fica com o primeiro motivo: duas revogações disputando
a mesma linha nunca se sobrescrevem, e o sinal sai uma vez só.

`GET sessions/` lista as sessões vivas do usuário (paginado, atividade mais
recente primeiro): `{id, client_kind, device_name, app_version, user_agent,
ip_hint, method, created_at, last_seen_at, expires_at, current}`. Os access
tokens avulsos que o próprio SDK emite (`tokens.access_for`, método
`internal`, como o do playground do backlog) não aparecem: não são um
dispositivo. O `ip_hint` mascara o endereço (`203.0.113.x`, um `/48` de IPv6); `current` marca a
sessão da requisição. `DELETE sessions/<id>/` responde 204, ou 404 para uma
sessão que não é do usuário ou não está viva; `POST sessions/revoke-others/`
responde `{revoked: n, legacy_remaining}`. Os dois usam o throttle
`auth_sessions` (30/min). `legacy_remaining` vem `true` quando o access token
de quem chama é de antes das sessões e o usuário ainda tem refresh tokens
daquela época: um deles é o de quem chama, então nenhum entrou na blacklist.
Faça o refresh (que adota o token numa sessão) e peça de novo.

Código que autentica alguém fora dos fluxos de login também abre sessão:
`tokens.tokens_for(user, request=None)` devolve um par,
`tokens.refresh_for(user)` um refresh token (a propriedade `access_token` dá o
access token), `tokens.access_for(user)` só um access token, cuja sessão
acaba com ele. Não gere tokens direto pelo SimpleJWT: eles não têm sessão e
são recusados (a não ser com `SESSION_LEGACY_TOKENS` ligado).

**Tokens de antes das sessões.** Desde a 0.13.0 um token sem `sid` é
recusado (`401 session_revoked`). Um projeto que sobe da 0.10.x ou anterior pode
ligar `SESSION_LEGACY_TOKENS` para não deslogar todo mundo, e desligar de novo
quando esses tokens tiverem expirado (12 horas, a vida do refresh). Enquanto estiver ligado, um access token
emitido antes das sessões (sem `sid`) vale até expirar, e um refresh token sem
`sid` é adotado no primeiro refresh: uma sessão nova (método `legacy`) guarda o
`jti` dele, o token velho entra na blacklist, e uma segunda requisição com ele
dentro da tolerância recebe a mesma sessão. Depois da tolerância o token é
recusado e a sessão que o adotou é revogada como `reuse` (sinal e auditoria
como no refresh): um dos dois portadores guardou uma cópia. O app de blacklist do SimpleJWT
continua instalado para esses tokens e para o `flushexpiredtokens`.

### Refresh token em cookie

Por padrão o refresh token vai no corpo JSON e o cliente o guarda. Com
`REFRESH_COOKIE` ligado (`APP_REFRESH_COOKIE=1`), toda resposta que levaria um
refresh token o coloca num cookie, e `token/refresh/` e `logout/` o leem de lá.
Num front end de navegador, isso deixa o token fora do alcance de scripts.

- O cookie é `HttpOnly`, `Secure` e `SameSite=Strict`, e dura o mesmo que o
  refresh token dentro dele (`exp - iat`).
- O caminho dele é a raiz do workspace: `/` no hostname próprio do workspace,
  `/w/<id>/` quando os workspaces são roteados por caminho. O navegador só o
  envia àquele workspace.
- O schema público (equipe da plataforma) o chama de
  `<REFRESH_COOKIE_NAME>_public` (`tpsdk_refresh_public` por padrão). No modo
  por caminho o cookie dele (caminho `/`) também vai para todo `/w/<id>/`; com
  um nome só para os dois, o servidor ficaria com um único valor e quem da
  equipe entrou no schema público perderia a sessão do workspace. Um cookie
  público gravado antes desse nome ainda é lido no schema público e trocado
  pelo novo no próximo refresh; e quando um nome chega duas vezes, vale o
  primeiro valor (o caminho mais específico).
- O system check `tripaulx.E001` recusa configurações em que dois cookies do
  SDK tenham o mesmo nome (`REFRESH_COOKIE_NAME`, a forma pública dele,
  `CENTRAL_SESSION_COOKIE_NAME`, `CENTRAL_DEVICE_COOKIE_NAME`).
- Uma requisição com `Origin` precisa vir da mesma origem, ou de uma listada em
  `CORS_ALLOWED_ORIGINS` ou `CSRF_TRUSTED_ORIGINS`. Outras origens são tratadas
  como se não tivessem cookie.
- O access token continua vindo no corpo e sendo enviado como bearer.

### Aplicativo autenticador (TOTP)

RFC 6238 escrito à mão (conferido com os vetores da RFC), 6 dígitos,
intervalos de 30 segundos, um intervalo de tolerância e anti-replay. O
segredo fica cifrado.

- `POST /api/auth/totp/setup/` devolve `secret`, `otpauth_uri` e `qr_svg`
  (só aqui); `DELETE` cancela uma configuração pendente.
- `POST /api/auth/totp/confirm/` com o primeiro código ativa e devolve 9
  códigos de recuperação, exibidos uma única vez.
- `POST /api/auth/totp/disable/` exige um código do aplicativo ou de
  recuperação.
- `GET /api/auth/totp/` devolve o estado.

### Códigos de recuperação

Formato `XXXXX-XXXXX` sem caracteres parecidos, guardados como hash, de uso
único. Uma lista nova invalida a anterior. `GET /api/auth/mfa/recovery-codes/`
conta os restantes e `POST` gera uma lista nova (`quantity` de 1 a 20). Quem
opera o servidor pode rodar
`manage.py generate_recovery_codes --schema acme --user jane@example.com`.

### Passkeys (WebAuthn)

- Cadastrar (logado): `POST passkey/register/begin/` e depois
  `POST passkey/register/complete/` com `{credential, name}`.
- Login: `POST passkey/login/begin/` com `email` opcional e depois
  `POST passkey/login/complete/` com `{ticket, credential}`. Aqui o e-mail
  também precisa estar confirmado.
- Gerenciar: `GET passkey/credentials/`, `PATCH passkey/credentials/<id>/`
  (renomear), `DELETE passkey/credentials/<id>/`.
- Somente passkey: `POST passkey/password-login/` com `{disabled: true}`.
  Exige uma passkey; só vale enquanto houver uma; a última passkey não pode
  ser removida com o login por senha desligado.

O RP ID é o host da requisição (o subdomínio de cada workspace), a menos que
`WEBAUTHN_RP_ID` fixe um domínio-pai. Os desafios ficam no cache do Django:
**em produção com mais de um worker é obrigatório um cache compartilhado
(Redis, `REDIS_URL`)**, senão o "complete" pode cair num worker que nunca viu
o desafio.

O identificador de usuário do WebAuthn (`user.id`) são 32 bytes aleatórios por
conta (`PasskeyHandle`), nunca a chave primária: as chaves primárias se repetem
em todo schema e, com um RP ID para vários workspaces (roteamento por caminho,
ou `WEBAUTHN_RP_ID` fixo), um autenticador tomaria o "usuário 1" de dois
workspaces pela mesma pessoa e trocaria uma passkey pela outra. Passkeys
cadastradas antes desse identificador trazem o antigo (`str(pk)`) e continuam
funcionando; uma asserção cujo `userHandle` não é nem o identificador da conta
nem o antigo é recusada. Passkeys que um autenticador já substituiu não têm
volta: a pessoa cadastra de novo.

### Dispositivos confiáveis

`GET /api/auth/devices/` lista os ativos (nunca o token);
`DELETE /api/auth/devices/<id>/` revoga um. Um token de dispositivo só vale
onde foi emitido: o de um navegador é ignorado por um app nativo e vice-versa,
e o de um app só vale na mesma instalação. Encerrar uma sessão nativa
(`logout/` nativo, ou `DELETE sessions/<id>/`) também deixa de confiar naquela
instalação.

### Senhas

- `POST /api/auth/password/reset/` com `{email}` envia um código (silencioso
  para endereços desconhecidos).
- `POST /api/auth/password/reset/confirm/` com
  `{email, code, password, password_confirm}`. A
  senha é validada antes de o código ser consumido; toda falha tem a mesma
  mensagem.
- `POST /api/auth/password/change/` com
  `{current_password, new_password, new_password_confirm}` (logado) devolve a
  próxima geração da sessão de quem chamou (mesmo `sid`): guarde o refresh
  token dela, o velho para de valer depois da tolerância.

Redefinir e trocar a senha revogam todos os dispositivos confiáveis e todas as
sessões do usuário (a troca mantém a de quem chamou); os access tokens delas
param na hora.

### Regras de senha

Todo lugar que define uma senha exige a confirmação igual e roda os
`AUTH_PASSWORD_VALIDATORS` do projeto *contra a pessoa*: e-mail, nome e
sobrenome. Assim o `UserAttributeSimilarityValidator` recusa senhas parecidas
com os dados da própria pessoa, inclusive no cadastro, antes de o usuário
existir. Vale para cadastro, reset e troca de senha, aceite de convite e
`create_workspace_admin`.

- Confirmação diferente responde `400` com `field: "password_confirm"`; regra
  violada responde `field: "password"` com as mensagens (traduzidas) dos
  validadores.
- `GET /api/auth/password/rules/` (anônimo) devolve `{"rules": [...]}`, os
  textos de ajuda dos validadores no idioma da requisição, para os formulários
  mostrarem antes.

### O primeiro administrador de um workspace

`manage.py create_workspace_admin --schema <slug>` pede e-mail, nome completo e
a senha duas vezes. A senha fica oculta, as regras aparecem antes e a pergunta
se repete quando uma regra falha. O comando cria um owner com e-mail
confirmado e acesso ao admin do Django.
- Opções: `--email`, `--full-name`, `--role owner|admin|member`, `--no-superuser`.
- `--password-stdin` lê a senha do stdin, para scripts.
- `--if-none` não faz nada se o workspace já tiver um owner.
- `--email-proven`: o operador responde pelo e-mail, e a conta aparece no
  login central na hora ([central](central.md#provas)). O `./start` sempre
  passa essa opção.

Nos projetos gerados, o `./start setup` roda o comando com `--if-none` para o
primeiro workspace quando está num terminal (onboarding). O `./start admin`
roda a qualquer momento.

### Membros e convites (owners e admins)

Permissão: `tripaulx.accounts.api.permissions.IsWorkspaceAdmin`.

- `GET /api/workspace/members/` e `GET|PATCH|DELETE
  /api/workspace/members/<id>/` (PATCH `{role}`; DELETE desativa e encerra as
  sessões); `POST /api/workspace/members/<id>/reactivate/` devolve o acesso a
  um membro desativado, com o mesmo papel.
- `GET|POST /api/workspace/invitations/` (`{email, role, full_name?}`; o nome
  pré-preenche o do convidado e aparece na lista), `DELETE
  /api/workspace/invitations/<id>/` revoga e `POST
  /api/workspace/invitations/<id>/resend/` manda de novo com nova validade (modo
  link: link novo, o anterior deixa de valer; só o dono reenvia convite de dono).
- `POST /api/auth/invitations/accept/` (anônimo) com `{token, password,
  password_confirm, full_name?}` (ou `first_name?`/`last_name?`) cria o usuário com e-mail confirmado e o papel do
  convite, e devolve os tokens.

Regras: só um owner altera outro owner ou concede o papel de owner; o
workspace sempre mantém um owner ativo. O link do convite é
`INVITATION_ACCEPT_URL` formatado com o endereço do workspace e o token: o
host da requisição no roteamento por subdomínio, a URL do workspace
(`<app host>/w/<id>`, ou o domínio próprio no modo `both`) no roteamento por
caminho.

A própria plataforma também pode convidar, sem nenhum membro do workspace por
trás: `invitations.create_for_platform(email, role, inviter=..., origin=...,
workspace=..., full_name=...)`. É o caminho de sistema usado quando a equipe
da plataforma [cria um parceiro](partners.md#criando-parceiros-equipe-da-plataforma)
e convida o primeiro dono. `invited_by` fica vazio, `inviter` é o texto que o
e-mail mostra, e o e-mail sai depois do commit da transação. É só uma chamada
de serviço, nunca alcançável por uma view do workspace, então a regra dos
membros ("só um owner concede owner") não muda. Um convite pode levar o
`full_name` dado por quem convidou; ele nomeia a conta, a menos que a pessoa
convidada digite um nome ao aceitar.

### Convites informativos

Com o padrão `INVITATION_MODE = "link"`, quem lê a caixa de e-mail convidada
pode abrir o link e criar a conta: o e-mail é uma chave. Com
`INVITATION_MODE = "informative"` ele nunca é:

- o e-mail (template `invite_notice`) diz quem convidou, para qual workspace,
  com qual papel e por quantos dias vale, e indica a página do login central,
  `INVITATION_ENTRY_URL` (`{origin}` é o host público, `APP_HOST` ou então
  `BASE_DOMAIN`, com o esquema e a porta da requisição). Sem token, sem link
  com token, sem código. A linha do convite ainda guarda o sha256 de um token
  aleatório (a coluna é única e obrigatória), mas esse token nunca é enviado
  a lugar nenhum, então nada pode ser resgatado com ele;
- `POST /api/auth/invitations/accept/` responde 403 `invitation_link_disabled`
  para qualquer token, inclusive links enviados antes da troca de modo;
- a pessoa vai ao login central, comprova o e-mail com um código lá e vê o
  convite na lista de workspaces (uma entrada com `invitation`);
  `POST /api/central/invitations/accept/` recebe o nome completo (obrigatório;
  o nome digitado por quem convidou é oferecido como preenchimento), a nova
  senha duas vezes e os campos de `INVITATION_FIELDS`. A conta é criada com o
  e-mail verificado e o papel do convite, e o login central entra nela. Veja
  o [login central](central.md#convites-informativos).

Vale para `create` e para `create_for_platform` (o primeiro dono de um
workspace parceiro).

`INVITATION_FIELDS` lista os campos do model de usuário pedidos nesse primeiro
acesso, com as mesmas regras do
[cadastro de conta](#cadastro-de-conta-dentro-de-um-workspace): cada valor é
validado pelo campo do model, campos que dão acesso (`PROTECTED_FIELDS`: o
papel, as flags de staff, o e-mail...) nunca são gravados, o que não está na
lista é ignorado, e um documento (tax id) que outra conta do workspace já tem
responde `field: "tax_id"`, "Este valor já está em uso.", exatamente como o
cadastro (então revela o mesmo que o cadastro já revela), e no login central
cada resposta dessas conta para o bloqueio de desbloqueio, o que limita
sondagens. Aceitar exige uma sessão central aberta por um código digitado
para ela, não por um dispositivo confiável (`code_required`). Os campos cifrados
do usuário base são os esperados:

```python
TRIPAULX = {
    "INVITATION_MODE": "informative",
    "INVITATION_ENTRY_URL": "{origin}/sign-in",
    "INVITATION_FIELDS": {
        "required": ("tax_id",),
        "fields": ("display_name", "birth_date"),
    },
}
```

`GET /api/auth/config/` informa aos front ends `invitation_mode` e
`invitation_fields` (`{required, optional}`). Um system check
(`tripaulx.E003`) recusa um modo desconhecido e um campo protegido ou
inexistente. Os sinais `invitation_issued` e `invitation_closed` (`reason`:
`accepted`, `revoked`, `replaced`) são enviados dentro da transação que grava
ou encerra um convite; o login central mantém o seu índice com eles.

## Resumo dos endpoints

| Método | Caminho (`/api/auth/` salvo indicação) | Autenticação |
|---|---|---|
| GET | `config/` | anônimo |
| POST | `signup/` (schema public) | anônimo |
| GET | `workspaces/<slug>/` (schema public) | anônimo |
| POST | `register/` (`REGISTRATION_ENABLED`) | anônimo |
| POST | `email/verify/`, `email/resend/` | anônimo |
| POST | `login/`, `login/verify/`, `login/resend/` | anônimo |
| POST | `token/refresh/` | refresh token |
| POST | `logout/` (`{refresh?, everywhere?}`) | JWT |
| GET | `me/` | JWT |
| GET | `sessions/` | JWT |
| DELETE | `sessions/<id>/` | JWT |
| POST | `sessions/revoke-others/` | JWT |
| POST | `password/reset/`, `password/reset/confirm/` | anônimo |
| POST | `password/change/` | JWT |
| GET | `password/rules/` | anônimo |
| GET, POST | `mfa/recovery-codes/` | JWT |
| GET / POST, DELETE / POST / POST | `totp/`, `totp/setup/`, `totp/confirm/`, `totp/disable/` | JWT |
| GET / DELETE | `devices/`, `devices/<id>/` | JWT |
| | `/api/native/v1/auth/`: `login/`, `login/verify/`, `login/resend/`, `email/verify/`, `email/resend/`, `register/`, `password/change/`, `token/refresh/`, `logout/`, `sessions/...`, `enter/` | como acima; veja [mobile](mobile.md) |
| POST | `passkey/register/begin/`, `passkey/register/complete/` | JWT |
| GET / PATCH, DELETE | `passkey/credentials/`, `passkey/credentials/<id>/` | JWT |
| POST | `passkey/password-login/` | JWT |
| POST | `passkey/login/begin/`, `passkey/login/complete/` | anônimo |
| POST | `invitations/accept/` (modo link; 403 `invitation_link_disabled` no modo informativo) | anônimo |
| GET / GET, PATCH, DELETE / POST | `/api/workspace/members/`, `.../<id>/`, `.../<id>/reactivate/` | owner/admin |
| GET, POST / DELETE / POST | `/api/workspace/invitations/`, `.../<id>/`, `.../<id>/resend/` | owner/admin |

## Configurações (`TRIPAULX`)

| Chave | Padrão | Significado |
|---|---|---|
| `APP_NAME` | `"App"` | Marca nos e-mails, issuer do TOTP e nome do RP das passkeys |
| `FIELD_ENCRYPTION_KEY` | `""` | Chave Fernet; vazia deriva uma do `SECRET_KEY` (só em dev) |
| `EMAIL_LOGO_URL` | `""` | Logo no topo dos e-mails HTML (PNG; a maioria dos clientes não mostra SVG) |
| `EMAIL_LOGO_WIDTH` / `EMAIL_LOGO_HEIGHT` | `46` / `46` | Tamanho do logo, em px; logo quadrado ganha cantos arredondados |
| `EMAIL_ACCENT_COLOR` | `"#0f172a"` | Botões e links dos e-mails (`#rrggbb`) |
| `EMAIL_ACCENT_TEXT_COLOR` | `"#ffffff"` | Texto sobre os botões; cor ou tamanho inválido reprova o `check` (`tripaulx.E004`) |
| `OTP_LENGTH` | `6` | Dígitos dos códigos por e-mail |
| `OTP_TTL_SECONDS` | `600` | Validade dos códigos por e-mail |
| `OTP_MAX_ATTEMPTS` | `5` | Erros antes de o código morrer |
| `OTP_RESEND_COOLDOWN` | `60` | Segundos entre dois códigos da mesma finalidade |
| `LOGIN_TICKET_TTL_SECONDS` | `600` | Validade do ticket de login |
| `TRUSTED_DEVICE_MAX_AGE` | 30 dias | Validade de um dispositivo confiável |
| `TRUSTED_DEVICE_RETENTION_DAYS` | `30` | Dias que um dispositivo confiável expirado, desligado ou removido fica guardado até o `purge_personal_data` apagá-lo |
| `REFRESH_COOKIE` | `False` | Refresh token num cookie `HttpOnly` em vez do corpo |
| `REFRESH_COOKIE_NAME` | `"tpsdk_refresh"` | Nome desse cookie; o schema público acrescenta `_public` |
| `SESSION_WEB_MAX_AGE` | 30 dias | Idade máxima absoluta de uma sessão web (segundos) |
| `SESSION_REUSE_GRACE_SECONDS` | `{"web": 30, "native": 60}` | Janela em que o refresh token anterior ainda recebe o par atual |
| `SESSION_STATE_CACHE_SECONDS` | `60` | Quanto tempo uma requisição confia no estado em cache da sessão |
| `SESSION_RETENTION_DAYS` | `30` | Dias que uma sessão encerrada fica guardada até o `purge_personal_data` apagá-la |
| `SESSION_LEGACY_TOKENS` | `False` | Aceita tokens emitidos antes das sessões (sem `sid`); só para subir da 0.10.x ou anterior (padrão `True` na 0.11 e na 0.12) |
| `NATIVE_API_ENABLED` | `False` | As rotas nativas (`/api/native/v1/`) respondem; desligado: 404 |
| `NATIVE_DEVICE_KEY` | `"optional"` | Prende as sessões nativas à chave que o app envia (`required`: recusa entradas sem chave); veja [mobile](mobile.md#chaves-do-aparelho) |
| `NATIVE_DEVICE_PROOF_SKEW` | `300` | Segundos que o horário de uma prova de refresh pode diferir do servidor |
| `ATTESTATION_MODE` | `"off"` | Atestação do app nas entradas nativas: `off`, `report`, `enforce` ([mobile](mobile.md#atestação-do-app)) |
| `ATTESTATION_VERIFIERS` | App Attest, Play Integrity | Classe verificadora por plataforma |
| `ATTESTATION_CHALLENGE_TTL` | `300` | Segundos de vida de um desafio de atestação |
| `APP_ATTEST_ENVIRONMENT` | `"production"` | Ambiente do App Attest dos builds (`development` para debug) |
| `PLAY_INTEGRITY_CREDENTIALS`, `PLAY_INTEGRITY_DEVICE_VERDICTS`, `PLAY_INTEGRITY_MAX_AGE` | `""`, integridade de aparelho ou forte, `300` | Play Integrity: conta de serviço, vereditos de aparelho aceitos, token mais antigo |
| `NATIVE_MIN_VERSIONS` | `{}` | Versão mais antiga do app atendida por plataforma (`{"ios": "2.1"}`); mais antiga: 426 `client_update_required` ([mobile](mobile.md#versão-mínima-do-app)) |
| `SESSION_NATIVE_ACCESS_SECONDS` | `900` | Vida de um access token nativo |
| `SESSION_NATIVE_IDLE_SECONDS` | 30 dias | Uma sessão nativa sem uso por esse tempo acaba |
| `SESSION_NATIVE_MAX_AGE` | 90 dias | Idade máxima absoluta de uma sessão nativa |
| `RECOVERY_CODES_QUANTITY` | `9` | Tamanho padrão da lista de recuperação |
| `TOTP_ISSUER` | `""` | Issuer no aplicativo; vazio usa `APP_NAME` |
| `WEBAUTHN_RP_ID` | `""` | Vazio usa o host da requisição |
| `WEBAUTHN_RP_NAME` | `""` | Vazio usa `APP_NAME` |
| `WEBAUTHN_ORIGINS` | `()` | Origens extras aceitas (rotas web; as rotas nativas aceitam as origens dos apps, veja [mobile](mobile.md#domínios-associados-e-passkeys)) |
| `WEBAUTHN_REQUIRE_UV` | `False` | Exige verificação do usuário (biometria, PIN do aparelho) em toda cerimônia de passkey |
| `WEBAUTHN_CHALLENGE_TTL` | `300` | Segundos que um desafio fica no cache |
| `SIGNUP_ENABLED` | `True` | Liga/desliga o cadastro público |
| `EMAIL_VERIFICATION_REQUIRED` | `True` | Contas novas confirmam o e-mail por código; desligado responde com sessão |
| `MFA_POLICY` | `"always"` | Quem precisa do segundo fator: `always`, `privileged` ou `optional` |
| `REGISTRATION_ENABLED` | `False` | Cadastro de conta dentro de um workspace |
| `REGISTRATION_PROFILES` | `{}` | Tipos de conta: `{chave: {"required": (...), "fields": (...)}}` |
| `REGISTRATION_FIELDS` | `()` | Campos do model de usuário aceitos em todo perfil |
| `REGISTRATION_PROFILE_FIELD` | `""` | Campo do model de usuário que guarda a chave do perfil |
| `INVITATION_TTL_SECONDS` | 7 dias | Validade de um convite |
| `INVITATION_MODE` | `"link"` | `link`: o e-mail leva um link de uso único; `informative`: só indica a página do login central (sem token) |
| `INVITATION_ACCEPT_URL` | `"{origin}/accept-invitation?token={token}"` | Link no e-mail de convite (modo link) |
| `INVITATION_ENTRY_URL` | `"{origin}/"` | Página do login central indicada no e-mail (modo informativo); `{origin}` é o host público |
| `INVITATION_FIELDS` | `{}` | Modo informativo: campos do model de usuário pedidos no primeiro acesso, `{"required": (...), "fields": (...)}` |
| `INVITATION_RETENTION_DAYS` | `90` | Dias que um convite aceito, revogado ou expirado fica guardado até o `purge_personal_data` apagá-lo |

Escopos de throttle (`rest_framework()`): `anon` 100/hora, `user` 1000/hora,
`auth_login` 10/min, `auth_register` 5/min, `auth_otp` 10/min,
`auth_lookup` 60/min, `auth_refresh` 60/min, `auth_sessions` 30/min,
`native_refresh` 600/min (por IP) e `native_installation` 60/min (por
instalação do app, em toda rota nativa). Para
trocar um:
`rest_framework(DEFAULT_THROTTLE_RATES={"anon": "50/hour"})`.

## E-mail

Os templates ficam em `templates/tripaulx/mail/`: `base.html`, `code_base.*`,
`email_verify.*`, `login_2fa.*`, `password_reset.*`, `invite.*` e
`invite_notice.*` (o convite informativo) (`.html` e `.txt`). O projeto sobrescreve qualquer um criando o mesmo caminho na própria
pasta `templates/`. O contexto traz `app_name` e `logo_url`.

O backend do Mailgun lê a configuração do singleton `MailgunConfig` (admin do
schema public; a API key é cifrada com `core.crypto`). Enquanto ele não está
ligado, com chave e domínio, as mensagens vão para o backend de fallback.

```python
MAILERS = {
    "default": {
        "BACKEND": "tripaulx.mail.backends.MailgunEmailBackend",
        "OPTIONS": {
            "fallback_backend": "django.core.mail.backends.smtp.EmailBackend",
            "fallback_options": {"host": "smtp.example.com", "port": 587},
            "timeout": 10,
        },
    },
}
```

Cada chave de `OPTIONS` é um argumento nomeado do backend; o Django recusa as
desconhecidas.

Ferramentas para conferir a configuração:

- `tripaulx.mail.services.email_available()` diz se o e-mail enviado chega a
  alguém: Mailgun pronto, um host SMTP ou um backend local (console, locmem,
  arquivo). `GET /api/auth/config/` expõe isso em `email_available`.
- `manage.py send_test_mail --to voce@example.com [--template invite]
  [--lang pt-br]` envia um dos e-mails com dados de exemplo.
- `path("__mail/", include("tripaulx.mail.urls"))` no URLconf public mostra
  um e-mail no navegador em `/__mail/<nome>/?lang=pt-br&format=txt` (404 sem
  `DEBUG`).
- O projeto registra exemplos dos próprios e-mails com
  `tripaulx.mail.services.register_sample("monthly_report", lambda: {...})`.

## Dados pessoais

O `email`, `first_name`, `last_name`, `display_name`, `birth_date` e `tax_id`
do usuário ficam cifrados em repouso, assim como o e-mail e o nome do convite,
o nome, o IP e o user agent do dispositivo confiável, o nome do dispositivo,
os IPs e o user agent da sessão, o nome da passkey e o rótulo do código de
recuperação. A API responde com os mesmos valores em
claro.

- `User.objects.by_email(endereco)`, `filter(email=...)` e `email__iexact`
  passam pelo `email_index`: o e-mail é único por schema **sem diferenciar
  maiúsculas**. Outros lookups nesses campos (`icontains`, `startswith`)
  levantam `FieldError`; ordene usuários em Python, não com
  `order_by("email")`.
- O `tax_id` é guardado como letras e dígitos e é único por schema pelo
  `tax_id_index`. Um perfil de cadastro pode aceitar `display_name`,
  `birth_date` e `tax_id` (`REGISTRATION_FIELDS`); um documento já usado é
  recusado. Conferências extras: `PII_TAX_ID_VALIDATORS`.
- O admin encontra um usuário pelo e-mail ou documento exatos, e o histórico
  não guarda mais o e-mail.
- Projetos existentes: `users/migrations/0002_personal_data.py` e
  `0003_encrypt_personal_data.py` do template. Ver [privacidade](privacy.md).

## Campos cifrados

`tripaulx.core.crypto.encrypt()` / `decrypt()` usam Fernet com a
`FIELD_ENCRYPTION_KEY`. `decrypt()` registra o erro no log e devolve `""`
quando a chave está errada. O `prod.py` do template chama
`validate_field_key()`, então a produção não sobe sem uma chave válida; o
`./start` gera uma no `.env.local`.

## Testes

`tripaulx.core.testing.TenantAPITestCase` oferece `api_client(user=None)`
(cliente DRF no domínio do tenant com JWT preso ao schema) e
`anon_api_client()`.
