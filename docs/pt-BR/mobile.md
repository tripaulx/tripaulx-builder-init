# Apps nativos (iOS e Android)

Um app nativo entra pelas suas próprias rotas, em `/api/native/v1/`. Elas
rodam os mesmos fluxos da web (login e segundo fator, confirmação de e-mail,
cadastro, login central, sessões), com três diferenças: **nenhum cookie** entra
ou sai, **navegadores são recusados** e **toda requisição diz qual é a
instalação do app**. Os dois tokens vão no corpo JSON e o app os guarda no
Keychain ou no Keystore.

English version: [../mobile.md](../mobile.md). Sessões, famílias de refresh e
revogação são as mesmas da web: veja [accounts](accounts.md#sessões). O login
central: [central](central.md).

## Como ligar

A API nativa vem desligada: toda rota nativa responde 404.

```dotenv
APP_NATIVE_API=1               # NATIVE_API_ENABLED
APP_NATIVE_ACCESS_MINUTES=15   # SESSION_NATIVE_ACCESS_SECONDS
APP_NATIVE_REFRESH_DAYS=30     # SESSION_NATIVE_IDLE_SECONDS
APP_NATIVE_SESSION_MAX_DAYS=90 # SESSION_NATIVE_MAX_AGE
APP_IOS_APP_IDS=ABCDE12345.com.example.app        # MOBILE_APPS["ios"]
APP_ANDROID_PACKAGE=com.example.app               # MOBILE_APPS["android"]
APP_ANDROID_CERT_FINGERPRINTS=AB:CD:…:EF          # SHA-256 dos certificados de assinatura
APP_NATIVE_MIN_IOS=                               # NATIVE_MIN_VERSIONS["ios"]
APP_NATIVE_MIN_ANDROID=                           # NATIVE_MIN_VERSIONS["android"]
```

Os apps em si (`MOBILE_APPS`) só são necessários para passkeys e universal
links: veja [domínios associados](#domínios-associados-e-passkeys).

Ligue só com um **cache compartilhado** (Redis, `REDIS_URL`): encerrar um
dispositivo derruba o access token dele em todos os processos na hora só
quando eles dividem o cache (o `check --deploy` avisa, `tripaulx.W002`).

O template monta as rotas (projetos novos; para um projeto existente, veja o
CHANGELOG):

```python
# config/urls.py (workspaces)
urlpatterns += [
    path("api/native/v1/auth/", include("tripaulx.accounts.api.urls_native")),
    path("api/native/v1/auth/", include("tripaulx.central.api.urls_native_workspace")),
]

# config/urls_public.py (hosts públicos)
urlpatterns += [
    path("api/native/v1/auth/", include("tripaulx.accounts.api.urls_native")),
    path("api/native/v1/central/", include("tripaulx.central.api.urls_native")),
]
```

Apps nativos **não precisam de CORS**: o `CORS_URLS_REGEX` do template deixa
`/api/native/` de fora, então um navegador nunca recebe um
`Access-Control-Allow-Origin` para elas.

## Por que rotas separadas

As rotas web põem o refresh token e a sessão central em cookies `HttpOnly`
(`APP_REFRESH_COOKIE`, `APP_CENTRAL_SESSION_COOKIE`) e aceitam requisição sem
`Origin`. Um cabeçalho de modo nas mesmas rotas deixaria um script numa página
trocar o modo e ler os tokens. Rotas separadas fazem do comportamento uma
propriedade da rota: uma rota nativa nunca lê nem grava cookie, digam o que
disserem as flags, e um navegador não consegue chamá-la.

Apps híbridos (WebViews, Capacitor, Ionic) enviam `Origin`: são navegadores e
usam as rotas web e o kit web.

## Cabeçalhos

| Cabeçalho | Obrigatório | Uso |
|---|---|---|
| `X-Installation-Id` | sim | um UUID que o app gera na primeira execução e guarda no Keychain/Keystore junto com os tokens. Ausente, malformado ou o UUID nulo: 400 `installation_id_required` |
| `X-Client-Platform` | não | `ios` ou `android` (qualquer outro valor registra `unknown`) |
| `X-Client-Version` | não | a versão do app, até 40 caracteres, mostrada na lista de sessões |
| `X-Device-Name` | não | UTF-8 com percent-encoding, até 120 caracteres: o rótulo da sessão ("iPhone da Jane") e de um dispositivo confiável |
| `X-Central-Session` | etapas 3 a 5 do login central | a sessão central; nas rotas nativas é o único lugar onde ela é lida |
| `Authorization: Bearer <access>` | onde é preciso um usuário | `password/change/`, `sessions/...`; opcional em `logout/` |
| `Accept-Language` | não | traduz o `detail` (`en`, `pt-br`) |
| `X-Device-Key` | não | na entrada: prende a sessão a uma chave do aparelho ([chaves do aparelho](#chaves-do-aparelho)) |
| `X-Device-Proof` | no refresh de uma sessão presa | a assinatura do aparelho ([chaves do aparelho](#chaves-do-aparelho)) |
| `X-Attestation` | com `ATTESTATION_MODE` ligado | na entrada: a evidência do app ([atestação](#atestação-do-app)) |

Toda rota nativa recusa, antes de qualquer outra coisa:

| Verificação | Resposta |
|---|---|
| `NATIVE_API_ENABLED` desligado | 404 `not_found` |
| um cabeçalho `Origin` (qualquer valor, `null` também) ou qualquer cabeçalho `Sec-Fetch-*` | 403 `browser_not_allowed` |
| sem um `X-Installation-Id` válido | 400 `installation_id_required` |
| um app mais antigo que `NATIVE_MIN_VERSIONS` para a plataforma dele | 426 `client_update_required` (veja [versão mínima](#versão-mínima-do-app)) |

Navegadores enviam `Origin` e `Sec-Fetch-*` sozinhos e nenhum script consegue
tirá-los; `URLSession`, OkHttp, Ktor, `http` do Dart e o `fetch` do React
Native não enviam nenhum dos dois. Um cookie que a pilha HTTP envie mesmo assim
é ignorado.

O id de instalação é um **identificador, não um segredo**. Ele prende a sessão
a uma instalação, então um refresh token copiado para outra instalação falha
de forma visível (e encerra a sessão); ele não prova que o app é legítimo
(isso é a etapa 3, abaixo). É guardado só como índice cego, nunca em claro.

## Rotas

As rotas de workspace ficam na URL base do workspace (`url` de um workspace do
login central, ou `workspace_url_template` de `GET /api/auth/config/`):
`<workspace>/api/native/v1/auth/...`. A equipe da plataforma usa as mesmas
rotas `auth/` no host do app. As rotas centrais ficam no host do app:
`<host do app>/api/native/v1/central/...`. Veja
[routing](routing.md#apps-nativos).

| Método | Caminho | Corpo | 2xx |
|---|---|---|---|
| POST | `auth/login/` | `{email, password, device_token?}` | `MfaChallenge`, ou `NativeSession` (dispositivo confiável, sem segundo fator devido) |
| POST | `auth/login/verify/` | `{ticket, code, trust_device?, device_label?}` | `NativeSession` (+ `device_token`, `device_token_max_age`) |
| POST | `auth/login/resend/` | `{ticket}` | `{detail}` |
| POST | `auth/email/verify/` | `{email, code}` | `NativeSession` |
| POST | `auth/email/resend/` | `{email}` | `{detail}` |
| POST | `auth/attest/challenge/` | — | `{challenge, expires_in}` (404 com a atestação desligada) |
| POST | `auth/attest/key/` | `{challenge, key_id, attestation}` (iOS) | 201 `{key_id}` |
| POST | `auth/register/` | como na web | 201 `{email, profile, email_verification_required, session}` (`session`: `NativeSession` ou `null`) |
| POST | `auth/password/reset/` | `{email}` | `{detail}` (mesma resposta para qualquer endereço) |
| POST | `auth/password/reset/confirm/` | `{email, code, password, password_confirm}` | `{detail}` |
| POST | `auth/passkey/login/begin/` | `{email?}` | `{ticket, options}` |
| POST | `auth/passkey/login/complete/` | `{ticket, credential}` | `NativeSession` |
| POST | `auth/passkey/register/begin/` | bearer | as opções de criação |
| POST | `auth/passkey/register/complete/` | bearer + `{credential, name?}` | 201 `{passkeys}` |
| POST | `auth/invitations/accept/` | `{token, password, password_confirm, full_name?}` (convites por link) | 201 `NativeSession` |
| POST | `auth/signup/` (host do app) | como na web | 201 `{workspace_…, session}` (`session`: `NativeSession` ou `null`) |
| POST | `auth/password/change/` | bearer + `{current_password, new_password, new_password_confirm}` | `{detail}` + os próximos tokens da sessão |
| POST | `auth/token/refresh/` | `{refresh}` | `NativeTokens` |
| POST | `auth/logout/` | `{refresh?, everywhere?}`, bearer opcional | 204 |
| GET | `auth/sessions/` | bearer | as sessões do usuário, paginadas |
| DELETE | `auth/sessions/{id}/` | bearer | 204 ("sair deste dispositivo") |
| POST | `auth/sessions/revoke-others/` | bearer | `{revoked, legacy_remaining}` |
| POST | `auth/enter/` | `{entry_pass}` | `NativeSession`, ou `MfaChallenge` (aplicativo autenticador) |
| POST | `central/start/` | `{email, device_token?, require_code?}` | `{ticket, expires_in, resend_in}`, ou a sessão aberta (como em `central/code/`) |
| POST | `central/code/` | `{ticket, code, trust_device?}` | `{session, expires_in, workspaces}` (+ `device_token`) |
| GET | `central/workspaces/` | `X-Central-Session` | `{workspaces}` |
| POST | `central/password/` | `X-Central-Session`, `{workspace, password}` | `{workspaces}` |
| POST | `central/passkey/options/` | `X-Central-Session`, `{workspace}` | `{options, expires_in}` |
| POST | `central/passkey/verify/` | `X-Central-Session`, `{workspace, credential}` | `{workspaces}` |
| POST | `central/invitations/accept/` | `X-Central-Session`, `{workspace, full_name, password, password_confirm, ...campos}` | `{workspaces}` (convites informativos; 404 no modo link) |
| POST | `central/enter/` | `X-Central-Session`, `{workspace}` | `{entry_pass, enter_url, expires_in}` |
| POST | `central/forget/` | `X-Central-Session` | 204 |
| POST | `central/devices/forget/` | `{device_token}` | 204 |

Todo o resto (`/api/auth/me/`, `/api/v1/...`, a API do próprio projeto) é rota
de bearer: o app a chama com o access token, igual à web.

Passkeys precisam dos apps em `MOBILE_APPS` (veja
[domínios associados](#domínios-associados-e-passkeys)); sem eles toda
cerimônia de passkey de um app é recusada e `central/workspaces/` diz
`passkey: false`. Um link de convite (`INVITATION_MODE = "link"`) abre o app
como universal link: o app lê o `token` da URL e o envia para
`auth/invitations/accept/` no workspace daquele endereço. Um app também
aceita convites pelo login central quando o projeto usa convites
informativos (`INVITATION_MODE = "informative"`, veja
[central](central.md#convites-informativos)): uma entrada de
`central/workspaces/` com `invitation` é aceita em
`central/invitations/accept/` com o nome, a nova senha duas vezes e os campos
de `invitation_fields` (`GET /api/auth/config/`), e depois entra por
`central/enter/` como sempre. Nenhum link é aberto, então nenhum universal
link é necessário. Uma sessão central que o app abriu com o token de
dispositivo confiável responde 403 `code_required` ali: chame
`central/start/` com `require_code: true` (o token do dispositivo é ignorado
e um código é enviado por e-mail), depois `central/code/`, e aceite de novo.

### Respostas

```json
// NativeSession: login concluído, passe resgatado, sessão de cadastro
{
  "access": "eyJ…",
  "refresh": "eyJ…",
  "token_type": "Bearer",
  "access_expires_in": 900,
  "refresh_expires_in": 2592000,
  "session": {"id": "6c0e…", "expires_at": "2027-03-02T12:00:00Z"},
  "user": {"id": 7, "email": "jane@example.com", "…": "…"},
  "device_token": "…",          // com trust_device
  "device_token_max_age": 2592000
}

// NativeTokens: a resposta de token/refresh/ (sem "user", sem extras)
// MfaChallenge: {"mfa_required": true, "ticket": "…", "mfa_method": "totp" | "email", "masked_email": "j***e@example.com"}
```

Os `*_expires_in` são segundos. Agende o próximo refresh a partir do momento
em que a resposta chegou, num relógio monotônico, um pouco antes de
`access_expires_in`; nunca decodifique um token nem confie no relógio do
aparelho.

## Domínios associados e passkeys

`MOBILE_APPS` nomeia os apps do projeto; a partir dele todo host serve os dois
arquivos que as plataformas buscam, em JSON e sem redirecionamento (404 sem
um app daquela plataforma):

```json
// GET /.well-known/apple-app-site-association
{"applinks": {"details": [{"appIDs": ["ABCDE12345.com.example.app"],
   "components": [{"/": "/accept-invitation"}, {"/": "/w/*/accept-invitation"}]}]},
 "webcredentials": {"apps": ["ABCDE12345.com.example.app"]}}

// GET /.well-known/assetlinks.json
[{"relation": ["delegate_permission/common.handle_all_urls",
               "delegate_permission/common.get_login_creds"],
  "target": {"namespace": "android_app", "package_name": "com.example.app",
             "sha256_cert_fingerprints": ["AB:CD:…:EF"]}}]
```

`MOBILE_LINK_PATHS` lista os caminhos que abrem o app (sintaxe do AASA, `*`
casa com qualquer coisa); `GET /api/auth/config/` os repete em
`mobile_link_paths`. O `check` recusa app id ou fingerprint malformado
(`tripaulx.E005`).

- **iOS:** acrescente `webcredentials:<rp id>` e `applinks:<host>` ao
  entitlement de Associated Domains (`?mode=developer` em desenvolvimento
  evita a CDN da Apple). O RP ID é o host do workspace, ou `WEBAUTHN_RP_ID`
  quando o projeto fixa o domínio pai: o arquivo precisa ser servido lá
  também.
- **Android:** liste o certificado do **Play App Signing** (e o de upload para
  builds internos); declare os App Links com `autoVerify`. Nunca leve um token
  num scheme próprio (`myapp://`): qualquer app pode registrá-lo.

**Passkeys.** As cerimônias são as da web em `auth/passkey/…` e
`central/passkey/…`; o app passa `options` ao `ASAuthorizationController`
(iOS) ou ao Credential Manager (Android) e envia de volta o JSON da
`credential`. Uma rota nativa aceita só as origens que os apps assinam:
`https://<rp id>` (iOS) e `android:apk-key-hash:<base64url do SHA-256 do
certificado>` (Android, uma por fingerprint). `WEBAUTHN_REQUIRE_UV`
(`APP_WEBAUTHN_REQUIRE_UV`) exige biometria ou o PIN do aparelho em toda
cerimônia, na web e no app.

## Versão mínima do app

`NATIVE_MIN_VERSIONS` (`{"ios": "2.1", "android": "2.1"}`) diz a versão mais
antiga ainda atendida por plataforma. Um `X-Client-Version` mais antigo, ou
nenhum, recebe 426 `client_update_required` com `min_version` em toda rota
nativa, inclusive o refresh: mostre uma tela de "atualize o app" com link para
a loja. As versões se comparam pelos números iniciais separados por ponto
(`2.10` > `2.9`; `2.4.0 (311)` é `2.4.0`). `GET /api/auth/config/` informa os
mínimos em `native_min_versions`, para o app conferir antes de entrar.

## Chaves do aparelho

Um refresh token copiado do celular (um backup, um depurador, um malware) não
deve servir para nada. Prenda a sessão a uma chave que não sai do aparelho:

1. Na primeira execução, crie uma chave P-256 no **Secure Enclave** (iOS,
   `kSecAttrTokenIDSecureEnclave`) ou no **Android Keystore**
   (`KeyGenParameterSpec`, `PURPOSE_SIGN`, `DIGEST_SHA256`, StrongBox quando
   houver).
2. Em toda requisição que pode abrir uma sessão (`login/`, `login/verify/`,
   `passkey/login/complete/`, `register/`, `email/verify/`, `enter/`,
   `invitations/accept/`, `signup/`) envie
   `X-Device-Key: es256:<chave pública em base64url>`: SubjectPublicKeyInfo DER
   (`getEncoded()` no Android) ou o ponto bruto de 65 bytes
   (`SecKeyCopyExternalRepresentation` no iOS). A sessão fica presa a ela
   (`device_bound: true` na lista de sessões).
3. Todo `token/refresh/` dessa sessão envia
   `X-Device-Proof: <segundos unix>.<assinatura em base64url>`, a assinatura
   ECDSA-SHA256 (DER) de
   `tpsdk-refresh:<segundos unix>:<SHA-256 do refresh token em hex minúsculo>`.
   O horário pode diferir do servidor em até `NATIVE_DEVICE_PROOF_SKEW`
   segundos (300).

Um refresh sem prova válida responde 401 `device_proof_required` ou
`device_proof_invalid` e **não muda nada**: o token continua valendo para o
app que tem a chave, e `device_proof_failed` é emitido.
`NATIVE_DEVICE_KEY = "required"` (`APP_NATIVE_DEVICE_KEY`) recusa uma entrada
sem chave (400 `device_key_required`); o padrão `"optional"` só prende quando o
app envia uma. No iOS, com a atestação ligada, a chave do App Attest pode ser
a chave do aparelho: `X-Device-Key: appattest:<key id>`, e a prova leva a
asserção (CBOR em base64url) de `generateAssertion(keyId, sha256(mensagem))`
no lugar de uma assinatura.

## Atestação do app

A atestação prova que uma entrada vem do **seu** app, sem modificação, num
aparelho genuíno: App Attest (iOS) e Play Integrity (Android).
`ATTESTATION_MODE` (`APP_ATTESTATION_MODE`) vem `off`; `report` confere e
registra (`attestation` na lista de sessões: `passed`, `failed`, `missing`) e
emite `attestation_failed`, mas deixa todo mundo entrar: rode antes, para ver
quantos usuários genuínos falham (simuladores, celulares de teste com root).
`enforce` recusa: 403 `attestation_required` sem evidência, 403
`attestation_failed` com uma ruim (um verificador que quebra falha fechado).

A checagem roda onde toda sessão nativa nasce, então cobre todas as rotas de
entrada. Para cada uma:

1. `POST auth/attest/challenge/` → `{challenge, expires_in}` (uso único, só
   desta instalação, no mesmo endereço base da entrada).
2. Envie `X-Attestation: <base64url de um JSON>` no passo que abre a sessão:
   - **iOS:** `{"challenge", "key_id", "assertion"}`, a asserção (base64) de
     `generateAssertion(keyId, clientDataHash: sha256(challenge))`;
   - **Android:** `{"challenge", "token"}`, um token do Play Integrity pedido
     com `requestHash = challenge` (pedido padrão) ou `nonce = challenge`
     (pedido clássico).

**Chaves do iOS** são registradas uma vez por endereço base:
`DCAppAttestService.generateKey()`, um desafio, depois
`POST auth/attest/key/` com `{challenge, key_id, attestation}` (base64 de
`attestKey(keyId, clientDataHash: sha256(challenge))`): 201 `{key_id}`. O SDK
confere a cadeia da Apple (raiz embutida), o nonce, o App ID
(`MOBILE_APPS["ios"]`), o ambiente (`APP_ATTEST_ENVIRONMENT`: `production`, ou
`development` para builds de debug) e guarda a chave; toda asserção precisa
aumentar o contador dela. Uma chave pertence à instalação que a registrou.

**Android** precisa de `tripaulx-sdk[attest-google]` e de uma conta de serviço
do Google Cloud autorizada a decodificar tokens (`PLAY_INTEGRITY_CREDENTIALS`:
o JSON ou o caminho dele). O veredito precisa nomear o app de
`MOBILE_APPS["android"]`, assinado por um dos certificados dele,
`PLAY_RECOGNIZED`, num aparelho com um de `PLAY_INTEGRITY_DEVICE_VERDICTS`
(`MEETS_DEVICE_INTEGRITY` ou `MEETS_STRONG_INTEGRITY`), para este desafio,
emitido há no máximo `PLAY_INTEGRITY_MAX_AGE` segundos.

Outro fornecedor (Firebase App Check, ...) entra por `ATTESTATION_VERIFIERS`:
`{plataforma: "caminho.pontuado.Classe"}`, uma classe cujo
`verify(evidence, *, client)` devolve um `Verdict`. O `check` avisa
(`tripaulx.W003`) quando a atestação está ligada e uma plataforma não consegue
passar. `GET /api/auth/config/` informa `attestation_mode` e
`native_device_key`.

## Entrando

**Num workspace** (o app sabe o endereço):

1. `POST auth/login/`. Um `MfaChallenge` pede o código: `mfa_method` `totp`
   (aplicativo autenticador) ou `email` (um código foi enviado por e-mail).
2. `POST auth/login/verify/` com o ticket e o código (um código de
   recuperação vale no mesmo campo). `trust_device: true` devolve um
   `device_token`; envie-o no próximo `login/` **desta instalação** para pular
   o segundo fator (ele não serve em nenhum outro lugar).
3. Guarde `refresh` e `device_token` no Keychain/Keystore e o `access` em
   memória.

**Pelo login central** (um e-mail, vários workspaces):

1. `POST central/start/` com o e-mail; `POST central/code/` com o ticket e o
   código do e-mail. A resposta traz `session`: envie-o como
   `X-Central-Session` nas próximas etapas.
2. `GET central/workspaces/`; `POST central/password/` desbloqueia um deles.
3. `POST central/enter/` gera um passe de uso único (60 segundos). Envie-o
   para `enter_url` (`<workspace>/api/native/v1/auth/enter/`) com o mesmo
   `X-Installation-Id`. A resposta é uma `NativeSession`, ou um
   `MfaChallenge` para terminar em `auth/login/verify/` quando a conta tem
   aplicativo autenticador.

Uma sessão central, um dispositivo confiável central e um passe só valem para
a instalação que os recebeu: outra instalação, ou a web, recebe
`session_expired` ou `pass_refused`.

## Renovando

`POST auth/token/refresh/` com `{refresh}`. Cada resposta traz um refresh
token **novo**: grave-o antes de usar o access token e, dali em diante, use só
ele.

- Repita um refresh que falhou na hora, com backoff, por até um minuto: dentro
  da janela de tolerância (`SESSION_REUSE_GRACE_SECONDS["native"]`, 60
  segundos) o token anterior recebe o par atual de novo.
- Depois da janela, apresentar um refresh token mais antigo significa que
  alguém guardou uma cópia: a **sessão inteira é revogada** (401
  `session_revoked`) para o app e para quem tem a cópia. Entre de novo.
- Serialize os refreshes no app (um em andamento; os outros esperam por ele).
- Um refresh token apresentado por outra instalação também encerra a sessão.
- `session_expired` (401): a sessão ficou 30 dias sem uso ou chegou aos 90
  dias. Entre de novo.

## Saindo

| O quê | Chamada | Efeito |
|---|---|---|
| Sair (deste app) | `POST auth/logout/` `{refresh}` (bearer opcional: funciona com o access token expirado) | encerra a sessão; esta instalação deixa de ser confiável para pular o segundo fator |
| Sair de todos os lugares | `POST auth/logout/` `{refresh, "everywhere": true}` ou com o bearer | encerra todas as sessões da conta, a web inclusive; 401 `not_authenticated` sem uma credencial válida. Só vale o refresh token atual (ou o anterior, dentro da tolerância): um mais velho é reuso e encerra só a própria sessão |
| Onde estou conectado | `GET auth/sessions/` | paginado `{count, next, previous, results: [{id, client_kind, device_name, app_version, user_agent, ip_hint, method, created_at, last_seen_at, expires_at, current}]}` |
| Sair de outro dispositivo | `DELETE auth/sessions/{id}/` | encerra a sessão (o access token dela morre na hora); uma nativa também perde o dispositivo confiável |
| Sair dos outros | `POST auth/sessions/revoke-others/` | `{revoked: n, legacy_remaining}` (sempre `false` num app) |

Sair sempre funciona: um refresh token desconhecido ou expirado responde 204.
Depois de um logout, apague os tokens do aparelho, seja qual for a resposta.

A web pode tirar o app (e o contrário): toda sessão da conta aparece nos dois,
e o access token de uma sessão revogada recebe 401 `session_revoked` na
próxima requisição.

## Erros

Todo erro responde `{detail, code, ...}`: decida pelo `code`, mostre o
`detail` (já traduzido pelo `Accept-Language`). Erros de validação trazem
`fields` (`{campo: [mensagens]}`); uma etapa que recusa um dado traz `field`
(o nome do dado a corrigir, por exemplo `password` com `password_rejected`);
o 429 traz `retry_after` e `Retry-After`.

| Código | Status | O que o app faz |
|---|---|---|
| `installation_id_required` | 400 | um bug: envie o `X-Installation-Id` |
| `parse_error` | 400 | um bug: o corpo não é um JSON válido |
| `invalid` | 400 | mostre `fields` |
| `ticket_expired`, `invalid_code`, `totp_failed`, `password_rejected` | 400 | pergunte de novo |
| `invalid_credentials` | 401 | e-mail ou senha errados |
| `not_authenticated`, `token_not_valid`, `authentication_failed` | 401 | renove, ou entre de novo |
| `session_revoked` | 401 | a sessão acabou (saída em outro lugar, senha trocada, reuso detectado): apague os tokens, entre de novo |
| `session_expired` | 401 | entre de novo (ou comprove o e-mail de novo, nas etapas do login central) |
| `pass_refused`, `invalid_password` | 401 | comece a entrada pelo login central de novo / senha errada |
| `browser_not_allowed` | 403 | um bug: uma pilha de navegador chamou uma rota nativa |
| `permission_denied` | 403 | não permitido aqui (por exemplo `register/` com o cadastro desligado) |
| `passkey_required`, `email_verification_required`, `login_forbidden`, `password_required` | 403 | as regras da conta (veja [accounts](accounts.md#erros)) |
| `not_found` | 404 | a API nativa está desligada, ou o objeto não existe mais |
| `client_update_required` | 426 | o app é mais antigo que `min_version`: peça para a pessoa atualizar |
| `device_key_required`, `device_key_invalid` | 400 | envie um `X-Device-Key` válido |
| `device_proof_required`, `device_proof_invalid` | 401 | assine o refresh com a chave do aparelho; se a chave sumiu, entre de novo |
| `attestation_required`, `attestation_failed` | 403 | pegue um desafio novo e ateste; se continuar falhando, o aparelho ou o build não é confiável |
| `throttled`, `locked`, `too_many_codes`, `code_locked` | 429 | espere `retry_after` segundos |
| `method_not_allowed`, `unsupported_media_type` | 405, 415 | um bug: método errado, ou um corpo que não é `application/json` |

As rotas nativas também contam requisições por instalação
(`native_installation`, 60/min). O refresh tem um balde de IP folgado próprio
(`native_refresh`, 600/min: celulares atrás de um NAT de operadora dividem o
endereço); as verificações de credencial dividem os baldes de IP da web, então
trocar de canal não dá tentativas extras.

## Guardando os tokens no aparelho

- **iOS:** Keychain, `kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly` (sem
  backup, sem migrar para outro aparelho). Opcionalmente, proteja o refresh
  token com biometria (`SecAccessControl`).
- **Android:** Android Keystore (StrongBox quando houver) cifrando os tokens
  guardados (Tink, ou `EncryptedSharedPreferences`); exclua o arquivo dos
  backups (`android:allowBackup`/`dataExtractionRules`).
- O access token vive só em memória. O id de instalação fica junto com o
  refresh token; reinstalar gera um novo (e as sessões antigas simplesmente
  expiram).
- Nunca registre em log um token, um ticket, um passe, uma sessão central ou
  um token de dispositivo.
- Certificate pinning é escolha do app. Se fixar, fixe o SPKI do
  intermediário ou da raiz (no Let's Encrypt, ISRG Root X1/X2) com um pin
  reserva e uma data de expiração (`NSPinnedDomains` no iOS,
  `network_security_config` com `<pin-set expiration>` no Android), nunca o
  certificado folha: a chave dele muda na renovação. O servidor não precisa de
  nada.
- O servidor não confia em sinais de root ou jailbreak enviados pelo app; a
  atestação do app (etapa 3) é o sinal verificável.

## Paginação

As listas vêm em três formatos; confira cada endpoint no schema OpenAPI:

- paginada, `{count, next, previous, results}` (`sessions/`, a maioria das
  listas): `next` é uma URL absoluta que já traz `/w/<id>/` no roteamento por
  caminho;
- um array (algumas listas de IA);
- um objeto com um array (`{workspaces: [...]}`, `{rules: [...]}`).

## OpenAPI para geração de código

Um schema reúne todas as rotas nativas:

```bash
DJANGO_SETTINGS_MODULE=config.settings.local uv run python manage.py spectacular \
  --urlconf tripaulx.accounts.api.native.schema_urls \
  --file native.yml --validate --fail-on-warn
```

A tag de cada operação diz a URL base: `native-auth` (o workspace; o host do
app para a equipe da plataforma) e `native-central` (o host do app). Os
cabeçalhos estão documentados como parâmetros (`X-Installation-Id`
obrigatório) e toda operação lista os seus códigos de erro.

Dentro da `v1` as mudanças são só aditivas: rotas novas, campos opcionais
novos nas respostas, valores novos de um enum (`ClientKindEnum`,
`MfaMethodEnum`, `WorkspaceRoleEnum`, ...) e `code`s de erro novos; nunca um
campo removido, um campo que passa a ser obrigatório numa requisição ou um
significado alterado. Então um cliente precisa:

- ignorar as chaves que não conhece;
- decodificar um valor de enum desconhecido sem falhar (gere os enums com um
  caso `unknown`, por exemplo `@unknown default` no Swift, um caso padrão no
  serializador do Kotlin);
- tratar um `code` de erro desconhecido pelo status HTTP.

Uma mudança incompatível sai como `/api/native/v2/`, servida ao lado da `v1`;
a `v1` continua respondendo por um período de descontinuação anunciado no
changelog (no mínimo uma versão minor do SDK).

## Push

Registre o token de push da sessão em
`PUT /api/native/v1/notifications/device/`; sair da conta apaga o token. Veja
[notificações](notifications.md#push).

## O que vem depois

- Atestação de hardware da chave no Android (hoje uma chave `es256` é aceita
  como o app a envia), e entrada da equipe da plataforma
  pelos apps.
