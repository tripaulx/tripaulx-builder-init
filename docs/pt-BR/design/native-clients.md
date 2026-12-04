# Design: clientes nativos (iOS/Android) e famílias de sessão

Versão em inglês: [../../design/native-clients.md](../../design/native-clients.md).

Status: etapas A, B e C implementadas (não lançadas, veja "Como foi
implementado" na §14). Escopo: `tripaulx-sdk` (`sdk/src/tripaulx`), o
template e o web kit (`clients/web`, só onde um formato de erro muda). Objetivo:
apps nativos iOS/Android usam a API com segurança, com os tokens guardados no
Keychain ou no Keystore, e sessões web e nativas compartilham um modelo com
detecção de reuso e revogação imediata. Atestação de app (etapa 3) e domínios
associados, origens WebAuthn nativas e links universais (etapa 2) **não** fazem
parte deste design, exceto o user handle opaco das passkeys.

As referências de arquivo são ao código lançado na 0.10.0. Já corrigido na 0.10.0
e não repetido aqui: `NUM_PROXIES` tem default 1 e `client_ip` o segue
(`settings/rest.py:90`, `vault/pii/network.py`).

## 1. Decisões

| # | Decisão |
|---|---|
| D1 | Clientes nativos têm **rotas próprias** em `/api/native/v1/`. Cada uma nunca lê nem grava cookie, recusa qualquer requisição com `Origin` ou um header `Sec-Fetch-*` (403 `browser_not_allowed`), exige `X-Installation-Id` e devolve os tokens no corpo JSON. As rotas web mantêm o comportamento; não há header de modo nelas. A propriedade "nenhum cookie entra, nenhum cookie sai" é estática por rota e testada com um laço sobre o URLconf nativo. |
| D2 | **Um modelo de sessão**, `AuthSession`, para web e nativo, no app `accounts`: uma tabela por schema (workspaces e o schema público, onde a equipe da plataforma entra). Uma sessão é uma família de refresh tokens. |
| D3 | Detecção de reuso por **contador de geração** (claim `gen`), não por `jti` guardados. A geração atual rotaciona; a anterior, dentro de uma janela curta, recebe a geração *atual* de novo (sem bifurcar); qualquer outra revoga a família. |
| D4 | Todo access token leva `sid`. O `TenantJWTAuthentication` recusa um access token cuja sessão foi revogada ou expirou, por um estado de sessão em cache com fallback no banco. É o "equivalente" ao `CHECK_REVOKE_TOKEN` do SimpleJWT, que fica **desligado**: ver §4.4. |
| D5 | Lifetimes por tipo de cliente: nativo access 15 min, refresh ocioso 30 dias, absoluto 90 dias. A web mantém 30 min / 12 h e ganha um máximo absoluto de **30 dias** (configurável). |
| D6 | `client_kind` é um campo só: `web`, `ios`, `android`, `unknown`. A **rota** decide o canal (rota web sempre grava `web`); nas rotas nativas `X-Client-Platform` escolhe `ios`/`android`, qualquer outro valor vira `unknown`. Canal = `web` se `client_kind == "web"`, senão `native`. |
| D7 | O id de instalação é guardado só como **índice cego** (`tripaulx.vault.pii.index`, finalidade `installation`): escopo do workspace nas tabelas do workspace, escopo da plataforma nas tabelas centrais. Nunca em claro, nunca cifrado (ninguém precisa lê-lo de volta). |
| D8 | Access tokens **não dependem do canal** nas rotas com bearer: um app nativo chama `/api/auth/me/`, `/api/v1/ai/...` e toda outra API com bearer usando seu access token. Só as rotas que emitem, renovam ou encerram sessões (e o login central) são presas ao canal. |
| D9 | O user handle da passkey vira 32 bytes aleatórios por conta, guardados num modelo novo do SDK, `PasskeyHandle` (só migração do SDK: nada muda no modelo de usuário do projeto). Passkeys antigas continuam valendo; o `userHandle` de uma asserção, quando presente, precisa ser o handle novo ou o legado `str(pk)`. |
| D10 | Um passe de entrada emitido por rota web no modo cookie do browser fica vinculado a um cookie `HttpOnly` com um nonce; um passe nativo fica vinculado ao `client_kind` e à instalação. O resgate recusa passe cujo vínculo não confere. |
| D11 | Um `EXCEPTION_HANDLER` do SDK (default em `rest_framework()`) dá a **todo** erro um `code` estável, de forma aditiva: as chaves atuais continuam. |
| D12 | OpenAPI: serializers explícitos de requisição **e** de resposta em todo endpoint de auth e do login central, um componente de envelope de erro, views anônimas de auth sem classes de autenticação, e `spectacular --validate --fail-on-warn` nos testes do SDK para os dois URLconfs e para um URLconf só com as rotas nativas. |
| D13 | **Ninguém é deslogado** no upgrade: tokens sem `sid` são aceitos até expirar (access) ou adotados numa família nova no primeiro refresh (refresh), enquanto `SESSION_LEGACY_TOKENS` estiver ligado (default nesta versão). |
| D14 | A API nativa vem desligada (`NATIVE_API_ENABLED`): toda rota nativa responde 404 até o projeto ligá-la. |
| D15 | Fora do escopo, registrado: rotas nativas de passkey e desbloqueio central por passkey (etapa 2: origens, AASA/assetlinks), aceite de convite e signup nas rotas nativas (etapa 2: links universais), atestação e prova de posse (etapa 3), tokens de push (na `AuthSession`, depois), kits nativos. |
| D16 | Três etapas de implementação (§14), cada uma com a suíte verde: A (correções web), B (famílias de sessão, web), C (rotas nativas). Não é preciso lançar versão entre elas; tudo entra em `[Unreleased]`. |

## 2. Modelos

### 2.1 `AuthSession` (`tpsdk_accounts`, todo schema)

Herda `tripaulx.core.models.BaseModel` (pk UUID = `sid`, auditoria, soft delete;
o soft delete não é usado).

| Campo | Tipo | Dado pessoal | Notas |
|---|---|---|---|
| `id` | UUID | não | o claim `sid` |
| `user` | FK `AUTH_USER_MODEL`, CASCADE, `related_name="auth_sessions"` | não | |
| `client_kind` | `CharField(16)`, choices `web/ios/android/unknown`, `default="web"` (tabela nova: não precisa de default no banco) | não | D6 |
| `method` | `CharField(32)`, blank | não | como começou: `password`, `totp`, `email`, `recovery_code`, `trusted_device`, `passkey`, `central`, `central_passkey`, `invitation`, `registration`, `signup`, `email_verify`, `support`, `legacy`, `internal` |
| `installation` | `CharField(64)`, blank, `default=""`, indexado | só índice cego | só nativo (D7) |
| `device_name` | `PersonalTextField(max_length=120)`, blank | cifrado (chave do workspace) | `X-Device-Name` (nativo) |
| `app_version` | `CharField(40)`, blank | não | `X-Client-Version` (nativo) |
| `user_agent` | `PersonalTextField(max_length=255)`, blank | cifrado | atualizado na rotação |
| `created_ip`, `last_ip` | `PersonalIPField` | cifrado | `vault.pii.network.client_ip` |
| `last_seen_at` | `DateTimeField` | não | gravado ao abrir e a cada refresh |
| `generation` | `PositiveIntegerField`, default 1 | não | o `gen` do refresh token atual |
| `rotated_at` | `DateTimeField`, null | não | início da janela de tolerância de `generation - 1` |
| `refresh_expires_at` | `DateTimeField`, null | não | `exp` da geração atual (expiração por ociosidade); null em sessão de suporte |
| `expires_at` | `DateTimeField`, indexado | não | idade máxima absoluta |
| `revoked_at` | `DateTimeField`, null | não | |
| `revoked_reason` | `CharField(32)`, blank | não | `logout`, `logout_everywhere`, `revoked`, `revoked_others`, `password_changed`, `password_reset`, `deactivated`, `reuse`, `cross_channel`, `installation_mismatch`, `inactive`, `admin` |
| `legacy_jti` | `CharField(64)`, blank, indexado | não | `jti` do refresh token anterior ao upgrade que esta família adotou (§9); a remover numa minor seguinte, com confirmação |

Índices: `(user, revoked_at)`, `expires_at`. Ordenação `-last_seen_at`.

### 2.2 Mudanças em modelos existentes

| Modelo | Mudança | Etapa | Migração |
|---|---|---|---|
| novo `PasskeyHandle` (`tpsdk_accounts`) | `user` OneToOne CASCADE (`related_name="passkey_handle"`), `handle` `CharField(64)` único (base64url de 32 bytes aleatórios) | A | `0005_passkey_handle` + `0006_backfill_passkey_handles` |
| `EntryPass` (`tpsdk_central`) | `bind_hash` `CharField(64)`, blank, `db_default=""` (sha256 do nonce do browser) | A | `0007_entry_pass_bind` |
| `AuthSession` (`tpsdk_accounts`) | tabela nova (§2.1, todos os campos, inclusive os nativos) | B | `0007_auth_session` |
| `TrustedDevice` | `installation` `CharField(64)`, `db_default=""`, indexado | C | `0008_trusted_device_installation` |
| `CentralSession`, `CentralDevice`, `EntryPass` | `client_kind` `CharField(16)` `db_default="web"`; `installation` `CharField(64)` `db_default=""` (índice do escopo da plataforma) | C | `tpsdk_central 0008_native_clients` |

Toda coluna nova tem default no banco, para a versão anterior continuar inserindo
durante um deploy em rolagem (regra da 0.10.0). Nada é removido ou renomeado.

### 2.3 Dados pessoais e retenção

- `device_name`, `user_agent`, IPs: cifrados, sem busca (sem índice).
- Id de instalação: só índice; reinstalar gera um id novo, e o índice antigo não
  aponta para nada. As pimentas de workspace se mantêm nas rotações de chave
  (regra do vault), então os índices do workspace continuam valendo; as linhas
  centrais usam `candidates()` durante uma rotação da pimenta global, e duram pouco.
- Nova regra de purge em `accounts/personal_data.py`: `accounts.auth_sessions` apaga
  sessões revogadas ou expiradas há mais de `SESSION_RETENTION_DAYS` (30) dias.
- `docs/privacy.md` (+ pt-BR) ganha a linha.

## 3. Tokens

### 3.1 Claims

| Claim | Refresh | Access | Notas |
|---|---|---|---|
| `token_type`, `exp`, `iat`, `jti` | sim | sim | SimpleJWT |
| `user_id` | sim | sim | SimpleJWT |
| `schema` | sim | sim | sem mudança (`services/tokens.py:23`) |
| `sid` | sim | sim | `AuthSession.id` |
| `gen` | sim | sim (copiado) | geração; só lido no refresh |
| ator de suporte | não | sim (só suporte) | sem mudança (`central/services/support.py`) |

O SimpleJWT copia os claims do refresh para o access (`RefreshToken.access_token`),
então `sid`/`gen`/`schema` vão juntos. Os tokens novos são montados a partir de
`TenantRefreshToken()` com claims explícitos, **não** com `for_user`, então nenhuma
linha de `OutstandingToken` é gravada para eles: a `AuthSession` é a fonte da
verdade. O app de blacklist continua instalado para os tokens anteriores ao upgrade
e para o `flushexpiredtokens`.

### 3.2 Lifetimes

| | Web | Nativo |
|---|---|---|
| Access | `SIMPLE_JWT["ACCESS_TOKEN_LIFETIME"]` (30 min) | `SESSION_NATIVE_ACCESS_SECONDS` (15 min) |
| Refresh ocioso (`exp` do JWT) | `SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"]` (12 h) | `SESSION_NATIVE_IDLE_SECONDS` (30 dias) |
| Máximo absoluto (`expires_at`) | `SESSION_WEB_MAX_AGE` (30 dias) | `SESSION_NATIVE_MAX_AGE` (90 dias) |
| Tolerância de reuso | `SESSION_REUSE_GRACE_SECONDS["web"]` (30 s) | `["native"]` (60 s) |
| Sessão de suporte (entrada da equipe) | só access, `expires_at = now + access` | n/a |

Refresh `exp = min(now + ocioso, expires_at)`; access `exp = min(now + access, expires_at)`.
O máximo da web é novo (hoje uma sessão web se renova para sempre se o refresh
acontece dentro de 12 h). 30 dias casa com `TRUSTED_DEVICE_MAX_AGE` e
`CENTRAL_DEVICE_MAX_AGE`: um browser que fica logado um mês entra de novo uma vez.
Os projetos sobem ou descem com `APP_WEB_SESSION_MAX_DAYS`. Sessões adotadas no
upgrade contam os 30 dias a partir da adoção (§9), então ninguém cai no deploy. O
`Max-Age` do cookie de refresh passa a ser `refresh_expires_at - now` (12 h num
login novo, como hoje).

### 3.3 Abrir uma sessão

`sessions.open_session(user, request, method)` cria a linha a partir do
`ClientInfo` da requisição (§5.1) e devolve o par. Substitui `tokens.tokens_for`
dentro de `login.complete_login`, da troca de senha, do resgate do passe e da
entrada de suporte. `tokens.tokens_for(user, request=None)` e
`tokens.refresh_for(user)` continuam públicos e abrem uma sessão `web` com método
`internal` (usados por `core/testing/cases.py` e pelo playground do backlog).

### 3.4 Algoritmo do refresh (web e nativo)

```
refresh(raw, client):                       # client = ClientInfo da rota
  token = TenantRefreshToken(raw)           # assinatura, exp, claim schema, blacklist
  if "sid" not in token: return legacy.adopt(token, client)          # §9
  with transaction.atomic():
    s = AuthSession.objects.select_for_update()
          .filter(pk=token["sid"], user_id=token["user_id"]).first()
    now = timezone.now()
    if s is None or s.revoked_at:            raise SessionRevoked
    if now >= s.expires_at:                  raise SessionExpired
    if channel(client) != channel(s):        revoke(s, "cross_channel");        raise SessionRevoked
    if s.installation != client.installation:revoke(s, "installation_mismatch");raise SessionRevoked
    if not user_authentication_rule(s.user): revoke(s, "inactive");             raise SessionRevoked
    if token["gen"] == s.generation:
        s.generation += 1; s.rotated_at = now
        s.refresh_expires_at = min(now + idle(s), s.expires_at)
    elif token["gen"] == s.generation - 1 and now - s.rotated_at <= grace(s):
        pass                                 # reemite a geração atual, mesmo exp
    else:
        revoke(s, "reuse"); refresh_reuse_detected.send(...)
        audit.record("auth.refresh_reuse", schema=..., request=..., sid=s.pk)
        raise SessionRevoked
    s.last_seen_at = now; s.last_ip = client.ip; s.user_agent = client.user_agent
    s.app_version = client.app_version or s.app_version
    s.save(update_fields=[...])
  return pair(s)                             # refresh: gen=s.generation, exp=s.refresh_expires_at
```

- O `select_for_update` serializa refreshes concorrentes da mesma família: duas
  requisições com o token atual produzem uma rotação e uma reemissão da mesma
  geração, nunca duas cadeias vivas (a corrida de hoje no
  `TokenRefreshSerializer.validate` do SimpleJWT).
- O caminho da tolerância emite a geração **atual**, não uma nova, então duas abas
  (um pote de cookies) ou uma requisição repetida do celular convergem num token
  só. Um ladrão com o token anterior dentro da janela também recebe o atual:
  limitado pela janela e, no nativo, pela instalação.
- Uma rotação feita pela **versão anterior** durante um deploy em rolagem mantém o
  `gen` (o SimpleJWT copia os claims e põe o `jti` velho na blacklist), então a
  versão nova aceita esse token como atual: sem falso reuso.
- Erros: `session_revoked` (401) para revogada, reusada, canal trocado, outra
  instalação, usuário inativo; `session_expired` (401) para o máximo absoluto ou JWT
  vencido; `token_not_valid` (401, SimpleJWT) para token malformado ou de outro
  workspace.

## 4. Revogação

### 4.1 Gatilhos

| Evento | Sessões revogadas | Motivo | Também |
|---|---|---|---|
| `logout/` web | o `sid` do bearer e a família do refresh enviado (corpo ou cookie) | `logout` | cookie apagado |
| `logout/` web `{"everywhere": true}` | todas do usuário | `logout_everywhere` | |
| `logout/` nativo | a família do refresh token (qualquer geração) | `logout` | dispositivos confiáveis daquela instalação |
| `logout/` nativo `{"everywhere": true}` | todas; exige uma credencial atual válida | `logout_everywhere` | |
| `DELETE sessions/<id>/` | aquela (do próprio usuário) | `revoked` | nativo: dispositivos confiáveis daquela instalação |
| `POST sessions/revoke-others/` | todas menos a do bearer | `revoked_others` | |
| Troca de senha | todas menos a atual; a atual rotaciona | `password_changed` | dispositivos confiáveis (sem mudança) |
| Reset de senha | todas | `password_reset` | dispositivos confiáveis (sem mudança) |
| Membro desativado, assento de parceiro removido (`passwords.end_sessions`) | todas | `deactivated` | dispositivos confiáveis (sem mudança) |
| Reuso detectado | aquela família | `reuse` | sinal + auditoria |
| Canal trocado ou outra instalação no refresh | aquela família | `cross_channel` / `installation_mismatch` | |
| Ação no admin | as selecionadas | `admin` | |

`tokens.blacklist_all` vira um invólucro fino de `sessions.revoke_all` (que também
põe na blacklist os tokens legados enquanto existirem).

### 4.2 Caminho

```
revoke(qs, reason):
  ids = list(qs.filter(revoked_at=None).values_list("pk", flat=True))
  qs.filter(pk__in=ids).update(revoked_at=now, revoked_reason=reason)
  on_commit: cache.set_many({state_key(sid): REVOKED for sid in ids},
                            timeout=maior vida de access + 60)
  session_revoked.send(user=..., session_ids=ids, reason=reason)

state(sid):                                   # TenantJWTAuthentication
  value = cache.get(state_key(sid))           # "tpsdk:sid:<schema>:<sid>"
  if value is None:
     row = AuthSession.objects.filter(pk=sid).values("revoked_at", "expires_at")
     value = ACTIVE if row and not revoked and now < expires_at else REVOKED
     cache.set(key, value, timeout=min(SESSION_STATE_CACHE_SECONDS, segundos até expires_at))
  return value
```

- `TenantJWTAuthentication.get_validated_token`: depois da checagem de schema, um
  access token com `sid` cujo estado não é `ACTIVE` levanta `AuthenticationFailed`
  com código `session_revoked`. Sem `sid`: aceito enquanto `SESSION_LEGACY_TOKENS`
  estiver ligado, senão 401 `session_revoked`.
- Erro no cache cai no banco (nunca libera sem checar).
- Efeito: imediato quando a escrita no cache funciona; senão em até
  `SESSION_STATE_CACHE_SECONDS` (60 s). Com `LocMemCache` e vários processos, só o
  processo que revogou sabe na hora: produção precisa de cache compartilhado (novo
  aviso de system check, §11).

### 4.3 Custo

| Operação | Custo |
|---|---|
| Requisição autenticada | 1 GET no cache; no miss, 1 SELECT por chave primária, depois em cache por até 60 s. O SELECT do usuário que o SimpleJWT já faz não muda |
| Refresh | 1 `SELECT ... FOR UPDATE` + 1 UPDATE + o SELECT do usuário, numa transação |
| Abrir sessão | 1 INSERT |
| Revogar n sessões | 1 SELECT dos ids + 1 UPDATE + 1 `set_many` |
| Memória do cache | uma chave curta por sessão vista no último minuto |

### 4.4 Por que não `CHECK_REVOKE_TOKEN`

Ele põe `md5(hash da senha)` em todo JWT (legível por quem tem o token), só cobre a
troca de senha (não o logout, o reuso nem o "sair deste aparelho"), e ligá-lo
recusa todo access token anterior ao upgrade no deploy. A checagem por `sid` cobre
todos os casos, a troca de senha inclusive (ela revoga as outras sessões). O SDK não
o liga; um projeto ainda pode ligar.

## 5. API nativa

### 5.1 Headers

| Header | Obrigatório | Uso |
|---|---|---|
| `X-Installation-Id` | sim | UUID canônico gerado pelo app na primeira execução e guardado no Keychain/Keystore junto dos tokens. Ausente, malformado ou nulo: 400 `installation_id_required` |
| `X-Client-Platform` | não | `ios` ou `android`; outro valor grava `unknown` |
| `X-Client-Version` | não | versão do app, até 40 caracteres, guardada em `app_version` |
| `X-Device-Name` | não | UTF-8 com percent-encoding, até 120 caracteres depois de decodificado, sem caracteres de controle; rótulo da lista de sessões; rótulo padrão de dispositivo confiável |
| `X-Central-Session` | nos passos 3–5 do login central | a única fonte da sessão central nas rotas nativas (sem fallback de cookie) |
| `Authorization: Bearer` | em `password/change/`, `sessions/*`, opcional em `logout/` | |
| `Accept-Language` | não | traduz o `detail` (o `LocaleMiddleware` já trata) |

O `ClientInfo` (`accounts/services/sessions/client.py`) guarda `client_kind`,
`installation` (índice), `ip`, `user_agent`, `app_version`, `device_name`. As views
web o montam a partir da requisição; as nativas, dos headers acima. Os serviços o
leem por `client_of(request)`, então as assinaturas dos serviços não mudam.

### 5.2 Recusa de browser

`NativeMixin.initial()` roda antes de autenticação, permissões e throttles:

| Checagem, em ordem | Resposta |
|---|---|
| `NATIVE_API_ENABLED` desligado | 404 `not_found` |
| `Origin` presente (qualquer valor, `null` inclusive) | 403 `browser_not_allowed` |
| algum de `Sec-Fetch-Site`, `Sec-Fetch-Mode`, `Sec-Fetch-Dest`, `Sec-Fetch-User` presente | 403 `browser_not_allowed` |
| `X-Installation-Id` ausente ou inválido | 400 `installation_id_required` |

Browsers mandam `Origin` em todo `fetch` que não é GET e `Sec-Fetch-*` em toda
requisição (Chrome 76+, Firefox 90+, Safari 16.4+); os dois são nomes de header
proibidos, então script nenhum os remove. URLSession, OkHttp, Ktor, `http` do Dart e
o `fetch` do React Native não mandam nenhum dos dois. As rotas nativas ficam fora do
`CORS_URLS_REGEX`, então um browser nunca recebe `Access-Control-Allow-Origin` para
elas. Cookies enviados pela pilha HTTP do app são ignorados, não recusados. Apps
híbridos (Capacitor, Ionic, WebViews) mandam `Origin`: usam as rotas web e o web kit.

`NativeMixin.finalize_response()` pula o `cookies.move_refresh` e descarta qualquer
cookie que uma view tentou gravar (e loga: é bug). Os serviços centrais recebem o
canal por `client_of(request)`: `sessions._token` lê só o header,
`devices.from_request` só o corpo, `sessions.attach`/`devices.attach` não fazem nada.

### 5.3 Tratamento do id de instalação

- Normalizado para a forma canônica em minúsculas (um normalizador novo,
  `installation`, em `vault/pii/normalize.py`), depois indexado: escopo do workspace
  para `AuthSession` e `TrustedDevice`, escopo da plataforma (`scope="platform"`)
  para `CentralSession`, `CentralDevice` e `EntryPass`.
- Refresh: o índice da família precisa ser igual ao da requisição; diferente, a
  família é revogada (`installation_mismatch`).
- Dispositivo confiável (atalho do 2FA no workspace) e navegador confiável central:
  um token só vale quando o `installation` da linha é igual ao da requisição (`""` na
  web). Assim o device token da web não serve no nativo e vice-versa.
- Sessão central nativa: só usável em rotas nativas com a mesma instalação; sessões
  centrais web, só em rotas web. Divergência: 401 `session_expired` (a mesma resposta
  de uma sessão desconhecida).
- Passe nativo: resgatável só na rota nativa de entrada, pela instalação que o pediu.
- O id é um identificador, não um segredo: prende os tokens a uma instalação do app
  e faz falhar, de forma visível, a cópia de tokens entre instalações. Prova de posse
  é a etapa 3.

### 5.4 Rotas

Prefixo `/api/native/v1/`. Toda rota: sem cookies; checagens da §5.2 (404, 403
`browser_not_allowed`, 400 `installation_id_required`); erros como na §8.

URL base do workspace (`<workspace_url>/api/native/v1/…`, URLconf de tenant; as rotas
`auth/` também são montadas no URLconf público para contas da equipe, exceto `enter/`):

| Método | Caminho | Requisição | Resposta 2xx | Erros (além dos comuns) | Throttles |
|---|---|---|---|---|---|
| POST | `auth/login/` | `{email, password, device_token?}` | 200 `MfaChallenge` ou `NativeSession` | 400 `invalid`; 401 `invalid_credentials`; 403 `passkey_required`, `email_verification_required`, `login_forbidden`; 429 `throttled` | `auth_login` (IP) + `native_installation` |
| POST | `auth/login/verify/` | `{ticket, code, trust_device?, device_label?}` | 200 `NativeSession` (+ `device_token`, `device_token_max_age`, `recovery_code_used`, `recovery_codes_remaining`) | 400 `ticket_expired`, `invalid_code`, `totp_failed` | `auth_otp` + `native_installation` |
| POST | `auth/login/resend/` | `{ticket}` | 200 `Detail` | | `auth_otp` + `native_installation` |
| POST | `auth/email/verify/` | `{email, code}` | 200 `NativeSession` | 400 `invalid_code` | `auth_otp` + `native_installation` |
| POST | `auth/email/resend/` | `{email}` | 200 `Detail` | | `auth_otp` + `native_installation` |
| POST | `auth/register/` | igual à web | 201 `{email, profile, email_verification_required, session: NativeSession \| null}` | 400; 403 `permission_denied` (desligado) | `auth_register` + `native_installation` |
| POST | `auth/password/change/` | bearer + `{current_password, new_password, new_password_confirm}` | 200 `{detail}` + `NativeSession` (mesmo `sid`, `gen` seguinte) | 400 `password_rejected` | `auth_otp` |
| POST | `auth/token/refresh/` | `{refresh}` | 200 `NativeTokens` | 401 `session_revoked`, `session_expired`, `token_not_valid` | `native_refresh` (IP) + `native_installation` |
| POST | `auth/logout/` | `{refresh?, everywhere?}`, bearer opcional | 204 | 401 `not_authenticated` (só `everywhere` sem credencial atual válida) | `native_refresh` |
| GET | `auth/sessions/` | bearer | 200 lista paginada de `AuthSession` | 401 | `user` |
| DELETE | `auth/sessions/{id}/` | bearer | 204 | 404 `not_found` | `auth_sessions` |
| POST | `auth/sessions/revoke-others/` | bearer | 200 `{revoked}` | | `auth_sessions` |
| POST | `auth/enter/` | `{entry_pass}` | 200 `NativeSession` ou `MfaChallenge` (totp) | 401 `pass_refused` | `central_enter` + `native_installation` |

Host público (`<host do app>/api/native/v1/central/…`, URLconf público):

| Método | Caminho | Requisição | Resposta 2xx | Erros | Throttles |
|---|---|---|---|---|---|
| POST | `central/start/` | `{email, device_token?}` | 200 `CentralStarted` ou `CentralOpened` (+ `trusted_device`) | 400; 429 `too_many_codes` | `central_start` + `native_installation` |
| POST | `central/code/` | `{ticket, code, trust_device?}` | 200 `CentralOpened` (+ `device_token`, `device_token_max_age`) | 400 `invalid_code`; 429 `code_locked` | `central_code` + `native_installation` |
| GET | `central/workspaces/` | `X-Central-Session` | 200 `CentralWorkspaces` | 401 `session_expired` | `central_read` |
| POST | `central/password/` | `X-Central-Session`, `{workspace, password}` | 200 `CentralWorkspaces` | 401 `invalid_password`, `session_expired`; 429 `locked` | `central_password` |
| POST | `central/enter/` | `X-Central-Session`, `{workspace}` | 200 `{entry_pass, enter_url, expires_in}` (`enter_url` = `<workspace_url>` + `CENTRAL_NATIVE_ENTER_PATH`) | 401 `session_expired`; 403 `password_required` | `central_enter` |
| POST | `central/forget/` | `X-Central-Session` | 204 | 401 `session_expired` | `central_read` |
| POST | `central/devices/forget/` | `{device_token}` | 204 | | `central_read` |

As views nativas são as classes web com `NativeMixin` primeiro no MRO
(`native(LoginView)` monta `NativeLoginView`); só refresh e logout têm view nativa
própria (autenticação diferente). A lógica de domínio fica nos serviços.

### 5.5 Formatos de resposta

```json
// NativeSession (login concluído, resgate, sessão do registro, troca de senha)
{ "access": "…", "refresh": "…", "token_type": "Bearer",
  "access_expires_in": 900, "refresh_expires_in": 2592000,
  "session": { "id": "uuid", "expires_at": "2027-03-02T12:00:00Z" },
  "user": { … }, "device_token": "…?", "device_token_max_age": 2592000 }

// NativeTokens (refresh): o mesmo sem "user" e sem os extras
// MfaChallenge: { "mfa_required": true, "ticket": "…", "mfa_method": "totp|email", "masked_email": "…?" }
```

Os `*_expires_in` são segundos: o app agenda o refresh a partir do momento em que
recebeu a resposta (relógio monotônico) e nunca decodifica o JWT. Os formatos web não
mudam.

### 5.6 Throttles

As rotas nativas reusam os escopos web nas checagens de credencial (um orçamento de
IP para os dois canais: trocar de canal não compra tentativas a mais) e somam
`native_installation` (60/min por índice de instalação, um `InstallationRateThrottle`
novo em `accounts/api/native/throttling.py`; a chave de cache guarda o índice, nunca
o id). O refresh ganha um escopo de IP próprio e mais folgado, `native_refresh`
(600/min): milhares de celulares atrás do NAT de uma operadora renovam a cada 15
minutos, e um refresh token não é adivinhável. `auth_sessions` (30/min) cobre os
endpoints de revogação nos dois canais.

### 5.7 Regras entre canais

| Apresentado | Em | Resultado |
|---|---|---|
| refresh token web | refresh nativo | revoga a família, 401 `session_revoked` |
| refresh token nativo | refresh web | revoga a família, 401 `session_revoked` |
| access token de qualquer um | qualquer rota com bearer | aceito (D8) |
| sessão central web | rota central nativa | 401 `session_expired` |
| sessão central nativa | rota central web | 401 `session_expired` |
| passe web | `auth/enter/` nativo | 401 `pass_refused` (queimado) |
| passe nativo | `auth/enter/` web | 401 `pass_refused` (queimado) |
| passe nativo, outra instalação | `auth/enter/` nativo | 401 `pass_refused` (queimado) |
| device token do outro canal ou de outra instalação | login / start central | ignorado (pede o segundo fator ou o código) |

### 5.8 Endpoints de sessão (web `/api/auth/…` e nativo `/api/native/v1/auth/…`)

| Método | Caminho | Resposta |
|---|---|---|
| GET | `sessions/` | paginado `[{id, client_kind, device_name, app_version, user_agent, ip_hint, method, created_at, last_seen_at, expires_at, current}]`, só ativas (não revogadas, não expiradas), atividade mais recente primeiro. `ip_hint` mascara o endereço (`203.0.113.x`, IPv6 `/48`) |
| DELETE | `sessions/{id}/` | revoga uma sessão do próprio usuário ("sair deste aparelho"); a atual é permitida (= logout); de outra pessoa ou inativa: 404 |
| POST | `sessions/revoke-others/` | `{revoked: n}` |
| POST | `logout/` com `{"everywhere": true}` | sair de todos os aparelhos, a sessão atual inclusive |

Admin: `AuthSessionAdmin` (só leitura, ação "Revogar", busca exata pelo e-mail do
usuário via índice). `/api/auth/config/` ganha `native_api_enabled` (aditivo).

## 6. Correções web (etapa A)

### 6.1 5a: user handle da passkey

- **Confirmado.** `accounts/services/passkeys/ceremonies.py:35`:
  `user_id=str(user.pk).encode()`. As chaves primárias se repetem em todo schema; com
  um RP ID para vários workspaces (modo path, ou `WEBAUTHN_RP_ID` fixado), o "usuário
  1" de A e o de B têm o mesmo `(rpId, userHandle)` e um autenticador de plataforma
  substitui a passkey de A quando B registra. No mesmo arquivo, linhas 45 e 54: a
  chave do desafio de registro `tpsdk:webauthn:reg:<pk>` também colide entre schemas
  num cache compartilhado (o "begin" de uma pessoa sobrescreve o de outra).
- **Abordagem.** `PasskeyHandle` (§2.2) e `services/passkeys/handles.py`:
  `handle_for(user)` (get or create, nova tentativa em `IntegrityError`),
  `matches(user, raw)` (handle novo ou legado `str(pk)`, tempo constante). O registro
  usa `user_id=handle_for(user)` e a chave de desafio
  `tpsdk:webauthn:reg:<schema>:<pk>`. `assertions.check_assertion` lê
  `response.userHandle` (base64url) quando presente e recusa se não
  `matches(stored.user, …)` (o py_webauthn 3.0.1 não o checa). A busca continua por
  `credential_id`, então as passkeys existentes continuam valendo.
- **Migração.** `0005_passkey_handle` (tabela), `0006_backfill_passkey_handles`
  (`RunPython`, `atomic = False`, lotes de 500, idempotente: um handle por usuário
  existente; a reversa não faz nada). Usuários criados depois ganham o seu no
  primeiro registro.
- Passkeys já perdidas num aparelho pela colisão não voltam: as pessoas registram de
  novo (nota no CHANGELOG).

### 6.2 5b: link do convite no modo path

- **Confirmado.** `accounts/api/views/invitations.py:44` monta
  `origin=f"{request.scheme}://{request.get_host()}"`. No modo path o host não tem
  `/w/<public_id>`, então o link abre o schema público, onde o token não existe. Os
  parceiros já usam `workspace_url` (`partners/services/owners.py:60`).
- **Abordagem.** `origin=workspace_url(request, request.tenant)` (subdomínio: igual a
  hoje; path: `<host do app>/w/<id>`; both: o domínio do workspace ou o seu path).
  `INVITATION_ACCEPT_URL` mantém `{origin}`.
- **Teste.** `tests/accounts/test_invitation_link_routing.py`: no modo path contém
  `/w/<public_id>/accept-invitation?token=`; no modo subdomínio, sem mudança.

### 6.3 5c: passe de entrada vinculado ao browser

- **Confirmado.** `central/api/views/workspaces.py:53-57` devolve o passe no corpo;
  `central/api/views/enter.py:76-80` deixa uma requisição sem `Origin` resgatá-lo. Com
  a sessão central num cookie `HttpOnly`, um script injetado na página central ainda
  consegue emitir um passe e resgatá-lo de outra máquina, recebendo um refresh token
  novo em `Set-Cookie` (o `HttpOnly` protege o token guardado, não a emissão de um
  novo).
- **Abordagem** (`central/services/pass_binding.py`): quando uma rota **web** emite um
  passe (`central/enter/`, `staff/enter/`) e o modo cookie do browser está ligado
  (`CENTRAL_SESSION_COOKIE` ou `REFRESH_COOKIE`), reusa o nonce do cookie
  `CENTRAL_PASS_BIND_COOKIE_NAME` (`tpsdk_pass_bind`) da requisição ou cria um (32 bytes
  aleatórios), grava `HttpOnly`, `Secure`, `SameSite=Strict`, `Path=/`,
  `Max-Age=CENTRAL_SESSION_SECONDS`, com `Domain=BASE_DOMAIN` nos modos subdomínio e
  `both`, só o host no modo path; guarda `sha256(nonce)` em `bind_hash`. O resgate web
  queima o passe primeiro (a regra 1 continua) e depois recusa com `pass_refused`
  (motivo no log `unbound`) quando `bind_hash` está preenchido e o hash do cookie não
  confere. Depois que o browser tem o cookie, um nonce serve a todos os passes
  seguintes, os paralelos inclusive; os primeiros passes de um browser precisam ser
  emitidos um por vez (cada um criaria o próprio nonce e o último `Set-Cookie` vence).
- **Limites.** Sem vínculo (e documentado): modo corpo (um script lê o token de sessão
  de qualquer jeito), e workspace cujo endereço o cookie não alcança (domínio próprio
  no modo `both`, ou host central fora do `BASE_DOMAIN`). Passes em voo no deploy têm
  `bind_hash` vazio e são resgatados como antes.
- Web kit: nada. O `fetch` já manda `credentials: "include"`, e o workspace é
  same-site com o host central nos modos subdomínio e path.
- `central/checks.py`: o nome do cookie de vínculo entra na checagem de colisão
  `tripaulx.E001`.

### 6.4 5d: OpenAPI do login e do login central

- **Confirmado** com drf-spectacular 0.30.0: o URLconf público avisa duas vezes sobre
  `CodeRequest`/`Code` (`central/api/serializers.py:17` contra
  `accounts/api/serializers/auth.py:50`); `login/`, `login/verify/`,
  `passkey/login/complete/`, `logout/`, `register/`, `enter/`, `central/enter/` e
  outros documentam o serializer de requisição como resposta; nenhum 4xx; o
  `X-Central-Session` não aparece. Plano na §7.

### 6.5 5e: um `code` em todo erro

- **Confirmado.** Não há `EXCEPTION_HANDLER` em `settings/rest.py:77-94`;
  `AccountsErrorMixin.handle_exception` (`accounts/api/views/base.py:25-34`) só cobre
  `AccountsError`. Erros de validação do DRF vêm `{campo: [..]}` sem código, throttles
  `{detail}`, `NotAuthenticated`/`PermissionDenied`/`NotFound` `{detail}`; o SimpleJWT
  já acrescenta `code`.
- **Abordagem.** `tripaulx/core/api/exceptions.py: exception_handler`, default em
  `rest_framework()` (`EXCEPTION_HANDLER`), então o template o recebe pelo helper:
  1. `AccountsError` (em qualquer view do SDK, não só as de accounts):
     `{detail, code, **extra}` + `Retry-After`, por uma função compartilhada com o
     mixin (sem regra duplicada).
  2. Senão, o handler do DRF e depois a normalização: um dict com `detail` e sem
     `code` ganha `exc.get_codes()` (se for string) ou `exc.default_code`
     (`not_authenticated`, `authentication_failed`, `permission_denied`, `not_found`,
     `method_not_allowed`, `parse_error`, `unsupported_media_type`, `not_acceptable`);
     `Throttled` acrescenta `code: "throttled"`, `retry_after`.
  3. `ValidationError`: mantém as chaves dos campos, acrescenta `code: "invalid"` (o
     valor que o web kit já deriva), `detail` (primeira mensagem) e `fields`
     (`{campo: [mensagens]}`). Um corpo em lista vira
     `{detail, code: "invalid", non_field_errors: [...], fields: {...}}`. Um campo
     chamado `code`, `detail` ou `fields` aparece só dentro de `fields`.
  4. Qualquer outra exceção com `DEBUG` desligado: logada (com redação, como hoje),
     500 `{detail, code: "server_error"}` depois de `set_rollback()`. Com `DEBUG`
     ligado, a exceção sobe como hoje.
- Web kit (`clients/web/src/core/errors.ts`, `fieldsOf`): ler também `body.fields`,
  para as mensagens de um campo chamado `code` sobreviverem; um teste. Nada mais muda
  no kit (ele ramifica em `session_expired`, `ticket_expired`, `password_required`).
- Nota de comportamento para projetos (CHANGELOG): um 401 sem código do servidor era
  lido pelo kit como `unauthorized`; agora traz `not_authenticated`,
  `token_not_valid` ou `session_revoked`.

## 7. Plano do OpenAPI

| Item | Mudança |
|---|---|
| Colisão de componentes | renomear `central.api.serializers.CodeSerializer` para `CentralCodeSerializer` (`CentralCodeRequest`); manter `CodeSerializer` como alias para imports. `central/api/serializers.py` vira pacote (`input.py`, `output.py`) |
| Serializers de resposta | `accounts/api/serializers/responses.py`: `SessionResponse`, `MfaChallengeResponse`, `LoginResponse` (`PolymorphicProxySerializer`, `oneOf` desafio/sessão), `TokenPairResponse`, `RegistrationResponse`, `PasswordChangedResponse`, `PasskeyLoginBeginResponse`, `DetailResponse`, `AuthConfigResponse`, `AuthSessionSerializer`; `output.py` do central: `CentralStartedResponse`, `CentralOpenedResponse`, `CentralWorkspacesResponse`, `EntryPassResponse`, `EnterResponse` (`oneOf` sessão/desafio/suporte). As opções WebAuthn seguem como objetos livres, com nome |
| Erros | `ErrorSerializer` `{detail, code, retry_after?, fields?}` e `accounts/api/openapi.py: errors(*statuses, codes=...)` devolvendo `OpenApiResponse`s cuja descrição lista os códigos; toda operação de auth e do central declara seus 4xx |
| Status | `logout/` 204, `register/` e `invitations/accept/` 201, `central/forget/` e `devices/forget/` 204 |
| Headers | `X-Central-Session` como `OpenApiParameter` nos passos 3–5 do central; as operações nativas ganham `X-Installation-Id` (obrigatório), `X-Client-Platform`, `X-Client-Version`, `X-Device-Name` pelo `NativeAutoSchema` do `NativeMixin`, e a tag `native` |
| Views anônimas | `authentication_classes = []` em login, verify, resend, refresh, login por passkey, verificação/reenvio de e-mail, reset de senha, aceite de convite, registro, signup, busca de workspace: o schema deixa de listar `jwtAuth` nelas, e um bearer vencido não as transforma mais em 401 |
| Divergência | os serializers de saída documentam; as views continuam montando os dicts. Um helper de contrato nos testes confere que as respostas reais dos endpoints principais só usam campos declarados e trazem os obrigatórios |
| CI | `tests/test_openapi.py`: `spectacular --validate --fail-on-warn` em `tests.project.urls`, `tests.project.urls_public` e no URLconf só nativo; asserções de `oneOf` em `login/`, 204 em `logout/`, 201 em `register/`, o componente de erro, `X-Installation-Id` obrigatório nas operações nativas |
| Artefato nativo | `tripaulx/accounts/api/native/schema_urls.py` monta toda rota nativa (workspace e central) para codegen: `manage.py spectacular --urlconf tripaulx.accounts.api.native.schema_urls --file native.yml --validate --fail-on-warn`. As tags dizem qual URL base (workspace ou host público) atende cada operação |

O helper `untyped` continua nos endpoints fora deste escopo (TOTP, dispositivos,
parceiros, IA); eles não geram aviso.

## 8. Códigos de erro

Envelope: `{detail, code, ...}`; validação acrescenta `fields`; 429 acrescenta
`retry_after` e `Retry-After`. O cliente ramifica por `code` e mostra `detail`.

| Código | Status | Quando | Novo |
|---|---|---|---|
| `invalid` | 400 | validação de serializer (`fields`), recusa genérica de serviço | código acrescentado aos erros do DRF |
| `parse_error`, `unsupported_media_type` | 400, 415 | corpo inválido | código acrescentado |
| `installation_id_required` | 400 | rota nativa sem `X-Installation-Id` válido | sim |
| `not_authenticated` | 401 | sem bearer onde é exigido | código acrescentado |
| `authentication_failed`, `token_not_valid` | 401 | bearer inválido / token malformado ou de outro workspace (SimpleJWT) | |
| `session_revoked` | 401 | sessão revogada, reusada, canal trocado, outra instalação, usuário inativo; access token de uma sessão assim | sim |
| `session_expired` | 401 | máximo absoluto ou JWT de refresh vencido (accounts); sessão central encerrada (existente) | ampliado |
| `invalid_credentials`, `pass_refused`, `invalid_password`, `passkey_failed` | 401 | existentes | |
| `browser_not_allowed` | 403 | rota nativa chamada por browser | sim |
| `permission_denied` | 403 | recusa de permissão do DRF | código acrescentado |
| `passkey_required`, `email_verification_required`, `login_forbidden`, `password_required`, `forbidden` | 403 | existentes | |
| `not_found` | 404 | objeto desconhecido, API nativa desligada, central num workspace | código acrescentado |
| `method_not_allowed`, `not_acceptable` | 405, 406 | | código acrescentado |
| `throttled` | 429 | throttles do DRF (`retry_after`) | código acrescentado |
| `locked`, `too_many_codes`, `code_locked` | 429 | existentes | |
| `server_error` | 500 | erro não tratado, `DEBUG` desligado | sim |
| `ticket_expired`, `invalid_code`, `totp_failed`, `password_rejected`, `passkey_unavailable`, `membership_rejected`, códigos de parceiros | 400 | existentes | |

## 9. Migrações e upgrade

| Credencial na mão no deploy | O que acontece |
|---|---|
| Access token sem `sid` (≤ 30 min restantes) | aceito até expirar (`SESSION_LEGACY_TOKENS` ligado) |
| Refresh token sem `sid` (≤ 12 h restantes) | o primeiro refresh o adota: numa transação, trava o seu `OutstandingToken`, cria uma `AuthSession` `web` (ou do tipo da rota nativa) com `method="legacy"`, `legacy_jti=<jti>`, `rotated_at=now`, `expires_at = now + idade máxima`, põe o `jti` velho na blacklist e responde um par da família nova. Uma segunda adoção concorrente do mesmo token acha a família por `legacy_jti` dentro da janela e recebe a geração atual; depois dela, o token está na blacklist (401 como hoje) |
| Token legado na blacklist | 401 `token_not_valid`, como hoje |
| Dispositivo confiável, sessão central, navegador confiável central | continuam valendo (`client_kind` tem default `web`, `installation` tem `""`) |
| Passe em voo (≤ 60 s) | resgatado; `bind_hash` vazio, tipo `web` |
| Passkeys | continuam valendo; o próximo registro da conta usa o handle aleatório |
| Versão anterior ainda rodando (deploy em rolagem) | suas rotações mantêm o `gen` (aceitas como atuais); seus logins novos emitem tokens sem `sid` (adotados depois) |

Então **ninguém é deslogado pelo upgrade**. `SESSION_LEGACY_TOKENS` tem default `True`
nesta versão e deve passar a `False` na próxima minor (o CHANGELOG avisa); depois
disso, token sem `sid` é recusado (ausência de claim nunca vale como permissão, como
no `schema`). Remover `legacy_jti` e o app de blacklist é uma mudança posterior que
precisa de confirmação explícita.

Migrações: `tpsdk_accounts 0005`–`0008`, `tpsdk_central 0007`–`0008`, todas aditivas,
`migrate_schemas` (compartilhado, depois todo schema). O preenchimento dos handles de
passkey é a única migração de dados (em lotes, retomável). As reversas removem as
tabelas e colunas novas; uma versão anterior ignora os claims extras.

## 10. Settings e ambiente

| Chave `TRIPAULX` | Default | Env do template | |
|---|---|---|---|
| `NATIVE_API_ENABLED` | `False` | `APP_NATIVE_API` (`0`) | desligado: rotas nativas 404 |
| `SESSION_WEB_MAX_AGE` | 30 dias | `APP_WEB_SESSION_MAX_DAYS` (`30`) | máximo absoluto da web |
| `SESSION_NATIVE_ACCESS_SECONDS` | 900 | `APP_NATIVE_ACCESS_MINUTES` (`15`) | |
| `SESSION_NATIVE_IDLE_SECONDS` | 30 dias | `APP_NATIVE_REFRESH_DAYS` (`30`) | |
| `SESSION_NATIVE_MAX_AGE` | 90 dias | `APP_NATIVE_SESSION_MAX_DAYS` (`90`) | |
| `SESSION_REUSE_GRACE_SECONDS` | `{"web": 30, "native": 60}` | — | |
| `SESSION_STATE_CACHE_SECONDS` | 60 | — | cache da checagem do access |
| `SESSION_RETENTION_DAYS` | 30 | — | purge das sessões encerradas |
| `SESSION_LEGACY_TOKENS` | `True` | — | §9 |
| `CENTRAL_NATIVE_ENTER_PATH` | `/api/native/v1/auth/enter/` | — | |
| `CENTRAL_PASS_BIND_COOKIE_NAME` | `tpsdk_pass_bind` | — | |

`rest_framework()` ganha `EXCEPTION_HANDLER` e as taxas `native_refresh` (`600/min`),
`native_installation` (`60/min`), `auth_sessions` (`30/min`). Os lifetimes de access e
de ociosidade da web continuam no `SIMPLE_JWT`. Checagens da API nativa (accounts,
`checks.py` novo): um aviso quando `NATIVE_API_ENABLED` está ligado com cache por
processo (`LocMemCache`, `DummyCache`); o `prod.py` do template já usa Redis quando
`REDIS_URL` está definido.

## 11. Mudanças no template

| Arquivo | Mudança |
|---|---|
| `config/urls.py` | `path("api/native/v1/auth/", include("tripaulx.accounts.api.urls_native"))`, `path("api/native/v1/auth/", include("tripaulx.central.api.urls_native_workspace"))` |
| `config/urls_public.py` | `path("api/native/v1/auth/", include("tripaulx.accounts.api.urls_native"))`, `path("api/native/v1/central/", include("tripaulx.central.api.urls_native"))` |
| `config/settings/base_parts/rest.py.jinja` | `CORS_URLS_REGEX = r"^/api/(?!native/).*$"` com um comentário: apps nativos não precisam de CORS |
| `config/settings/base_parts/tripaulx.py.jinja` | as chaves da §10 lidas de `APP_*` |
| `.env.example.jinja`, `.env.prod.example.jinja` | `APP_NATIVE_API=0`, `APP_NATIVE_ACCESS_MINUTES=15`, `APP_NATIVE_REFRESH_DAYS=30`, `APP_NATIVE_SESSION_MAX_DAYS=90`, `APP_WEB_SESSION_MAX_DAYS=30` |
| `docs/frontend.md` (+ pt-BR) | cookie de vínculo do passe; "o web kit é para browsers; apps nativos usam `/api/native/v1/`" |
| `CLAUDE.md.jinja` | uma regra: apps nativos guardam os tokens no Keychain/Keystore e nunca chamam as rotas web de auth |

Sem pergunta nova no `copier.yml`: a flag de ambiente basta. `Dockerfile` e
`entrypoint.sh` sem mudança; `docs/deployment.md.jinja` mantém o `flushexpiredtokens`
(linhas legadas) e o `purge_personal_data` cobre as sessões.

## 12. Plano de documentação

- `docs/mobile.md` + `docs/pt-BR/mobile.md` (novos): por que rotas separadas; headers;
  sequências (login do workspace + 2FA; start central → código → workspaces → senha →
  enter → resgate nativo; refresh com famílias e a janela de tolerância; reuso e
  revogação vistos pelo app; logout, sair deste aparelho, sair de todos); formatos de
  resposta e de erro com a tabela de códigos; armazenamento no aparelho (Keychain do
  iOS `kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly`, Keystore do Android, access
  token só em memória, nunca logar tokens); agendamento do refresh a partir dos
  `*_expires_in`; localização (`Accept-Language`, ramificar por `code`); formatos de
  paginação; conselho de certificate pinning (pinar intermediárias, pins de reserva);
  o que a etapa 2 traz (domínios associados, passkeys nativas, links universais do
  convite, `min_client_versions`) e a etapa 3 (atestação, refresh preso a uma chave).
- `docs/accounts.md` (+ pt-BR): Sessões (famílias, lifetimes, reuso, revogação,
  endpoints, sinais, admin), Erros (handler, tabela completa), Passkeys (handle),
  Convites (link a partir de `workspace_url`), Settings, Resumo de endpoints.
- `docs/central.md` (+ pt-BR): rotas nativas, `client_kind`, vínculo do passe (cookie na
  web, instalação no nativo), os códigos novos.
- `docs/privacy.md` (+ pt-BR): linha da `AuthSession` nas tabelas, índice da
  instalação, retenção.
- `docs/routing.md` (+ pt-BR): URLs base nativas por modo de roteamento.
- `CHANGELOG.md` `[Unreleased]` com uma seção "Upgrade (projects)" (a §14 lista os
  itens por etapa).

## 13. Plano de testes

pytest a partir de `sdk/`, só contra o PostgreSQL local; uma suíte por vez.

| Área | Testes (etapa) |
|---|---|
| Handle da passkey | dois workspaces, mesmo pk: handles diferentes; o registro usa o handle; credencial antiga (handle = pk) ainda autentica; `userHandle` alheio recusado; chaves de desafio de dois schemas não colidem; preenchimento idempotente (A) |
| Link do convite | modo path tem `/w/<id>/`; subdomínio sem mudança (A) |
| Vínculo do passe | modo cookie: resgate sem o cookie recusado e o passe queimado; com ele, aceito; um passe pedido depois do primeiro compartilha o nonce; modo corpo não muda; domínio próprio no modo `both` sem vínculo (A) |
| Handler de exceção | cada exceção do DRF ganha seu código; validação mantém as chaves dos campos e acrescenta `fields`; colisão com campo `code`; `retry_after` do throttle; envelope 500 com `DEBUG` desligado; `AccountsError` fora das views de accounts (A) |
| OpenAPI | `--validate --fail-on-warn` nos dois URLconfs (A) e no nativo (C); asserções de formato; helper de contrato das respostas (A) |
| Famílias | o login abre uma sessão; a rotação incrementa `gen`; a geração anterior dentro da janela reemite a mesma geração; depois da janela revoga, emite sinal e auditoria; o access velho é recusado na hora (B) |
| Concorrência | `TransactionTestCase` (schema público), duas threads renovam o mesmo token: uma rotação, uma reemissão, uma família viva (B) |
| Lifetimes | ociosidade e máximo absoluto; `exp` do refresh nunca depois de `expires_at`; `Max-Age` do cookie (B, valores nativos na C) |
| Revogação | logout, everywhere, DELETE de sessão (só as próprias, 404 senão), revoke-others, troca de senha (a atual sobrevive e rotaciona) e reset, desativação de membro, remoção de assento de parceiro; o access morre na hora; miss no cache cai no banco; erro no cache cai no banco (B) |
| Legado | access sem `sid` aceito com a opção ligada, recusado desligada; refresh sem `sid` adotado uma vez; adoção concorrente converge; legado na blacklist recusado; rotação da versão anterior (mesmo `gen`) aceita (B) |
| Testes existentes a ajustar | `test_refresh_cookie.py` (rotação, logout), `test_jwt_tenant.py` (logout), `test_password_reset.py`, testes de assentos de parceiros, `test_rest_settings.py` (B) |
| Propriedades estáticas nativas | laço sobre o URLconf nativo: com `REFRESH_COOKIE` e `CENTRAL_SESSION_COOKIE` ligados, nenhum `Set-Cookie`; cookie sozinho nunca autentica refresh, logout, workspaces, start; `Origin` / cada `Sec-Fetch-*` → 403; sem instalação → 400; flag desligada → 404 (C) |
| Fluxos nativos | login + 2FA, verificação de e-mail, registro, troca de senha, refresh, logout pelo refresh com access vencido, central → passe nativo → resgate (+ desafio TOTP), lista de sessões marca `current` e mostra web e nativo (C) |
| Entre canais | cada linha da §5.7 (C) |
| Throttles | o balde por instalação aperta; escopo do refresh nativo; balde de IP compartilhado com a web (C) |
| Regressão web | toda a suíte existente, os testes do central e `cd clients/web && npm run check` sem mudança, exceto o teste de `fields` (A–C) |
| Template | renderizar `example/` de novo, `./start test`; rotas nativas montadas e 404 por padrão (C) |

Cada arquivo de teste fica abaixo de 150 linhas: uma funcionalidade por arquivo
(`tests/accounts/test_session_*.py`, `tests/native/test_*.py`).

## 14. Etapas

### Etapa A: correções web 5a–5e

Decisões: D9, D10 (metade web), D11, D12 (sem o URLconf nativo).

| Arquivos | |
|---|---|
| `accounts/models/passkey_handle.py` (novo), `models/__init__.py`, `migrations/0005_passkey_handle.py`, `0006_backfill_passkey_handles.py` | 5a |
| `accounts/services/passkeys/handles.py` (novo), `ceremonies.py`, `assertions.py`, `__init__.py` | 5a |
| `accounts/api/views/invitations.py` | 5b |
| `central/models/entry_pass.py`, `migrations/0007_entry_pass_bind.py`, `central/services/pass_binding.py` (novo), `services/passes.py`, `api/views/workspaces.py`, `api/views/staff.py`, `api/views/enter.py`, `central/conf.py`, `central/checks.py`, `services/support.py` (a emissão do passe recebe o vínculo) | 5c |
| `central/api/serializers/` (pacote: `__init__.py`, `input.py`, `output.py`), `accounts/api/serializers/responses.py` (novo), `accounts/api/openapi.py` (novo), `accounts/api/schema.py`, as views de auth e do central (decorators, `authentication_classes = []`) | 5d |
| `core/api/__init__.py`, `core/api/exceptions.py` (novo), `settings/rest.py`, `accounts/api/views/base.py` (resposta de erro compartilhada) | 5e |
| `clients/web/src/core/errors.ts`, `clients/web/tests/errors.test.ts` | 5e |
| `locale/pt_BR` de accounts, central, core | strings novas |
| testes listados na §13 (A) | |
| `docs/accounts.md`, `docs/central.md`, `docs/frontend.md` (+ pt-BR), `CHANGELOG.md` | |

"Upgrade (projects)" no CHANGELOG: rodar `migrate_schemas` (preenche os handles);
corpos de 401/400 ganham `code`/`fields` (ramificar pelos códigos novos); rotas
anônimas de auth ignoram bearer vencido; passkeys perdidas precisam ser registradas
de novo; o cookie de vínculo do passe exige que o workspace seja same-site com o host
central (domínios próprios ficam sem vínculo).

#### Como foi implementado (desvios do plano acima)

- 5b: por **subdomínio** o link mantém o host da requisição em vez de
  `workspace_url`, que remonta `<slug>.<BASE_DOMAIN>` e perderia um host próprio em
  que o admin esteja; `path` e `both` usam `workspace_url`
  (`accounts/api/views/invitations.py: link_origin`).
- 5c: um domínio-base de **um rótulo só** (`localhost`) também fica sem vínculo (os
  navegadores não compartilham um cookie `Domain=localhost` de forma confiável, e o
  desenvolvimento local não pode quebrar). O cookie pendente vai de `bind()` a
  `attach()` num atributo da requisição, nunca no corpo: uma view que esqueça o
  `attach()` falha fechada. O valor do cookie é `<nonce>.<mac>`, com o MAC
  (`salted_hmac`, `SECRET_KEY`) sobre o dono que emitiu (`central:<pk da sessão>`
  ou `staff:<pk do usuário>`) e o nonce; só um valor emitido para o mesmo dono é
  reaproveitado. Reaproveitar qualquer valor que a requisição trouxesse, como
  planejado, deixava um script plantar um valor conhecido com `document.cookie`
  (ou um do próprio navegador do atacante) antes do primeiro passe e resgatá-lo em
  outro lugar.
- 5d: os decorators ficam num pacote, `accounts/api/openapi/` (`errors.py`,
  `auth.py`), os serializers de resposta de conta em
  `accounts/api/serializers/responses.py` (com o `ErrorSerializer`) e
  `serializers/config.py`. O helper de contrato é `tests/openapi_helpers.py`.
  `passkey/register/complete/` e `passkey/credentials/` também ficaram documentados.
- 5e: a montagem compartilhada da resposta é
  `tripaulx.core.api.service_error_response` (o `AccountsErrorMixin` a chama; o
  handler importa `AccountsError` de forma tardia, então o `core` não depende de
  `accounts` na importação); as regras do envelope são funções puras em
  `core/api/envelope.py`. `Http404` e o `PermissionDenied` do Django são
  convertidos antes do handler do DRF, para ganharem `not_found`/`permission_denied`.
  As respostas de erro montadas à mão em `ai`, `backlog` e `legal` (que nunca passam
  pelo handler) também trazem `code` (`invalid`, `not_found`, `unavailable`); dois
  erros de campo de `ai` agora levantam `ValidationError`.
- Testes: `tests/migration_helpers.historical()` grava linhas com o modelo como uma
  migração anterior o conhecia (o teste da migração de dados do central precisou
  disso quando o `EntryPass` ganhou uma coluna).

### Etapa B: famílias de sessão e revogação (web)

Decisões: D2–D5 (valores da web), D6 (só web), D8, D13.

| Arquivos | |
|---|---|
| `accounts/models/auth_session.py` (novo), `models/__init__.py`, `migrations/0007_auth_session.py` | modelo |
| `accounts/services/sessions/` (pacote novo): `__init__.py`, `client.py` (`ClientInfo` web), `issue.py` (abrir, par, lifetimes), `refresh.py` (§3.4), `revoke.py`, `state.py` (§4.2), `legacy.py` (§9) | lógica |
| `accounts/services/tokens.py` (claims, `tokens_for`/`refresh_for` abrem sessão, invólucro `blacklist_all`), `services/passwords.py`, `services/login/flow.py`, `services/members.py` (chamada sem mudança), `central/api/views/enter.py` (sessão de suporte) | ligação |
| `accounts/api/authentication.py` (checagem de estado) | revogação do access |
| `accounts/api/views/session.py` (refresh pelo serviço, logout `everywhere`), `api/views/sessions.py` (novo: lista, delete, revoke-others), `api/serializers/sessions.py` (novo), `api/urls.py`, `api/views/__init__.py` | endpoints |
| `accounts/conf.py`, `settings/rest.py` (`auth_sessions`), `accounts/checks.py` (novo), `accounts/apps.py`, `accounts/signals.py`, `accounts/personal_data.py`, `accounts/admin/sessions.py` (novo), `accounts/admin/__init__.py` | settings, sinais, purge, admin |
| `core/testing/cases.py` | o helper de teste abre uma sessão |
| testes listados na §13 (B), testes existentes ajustados | |
| `docs/accounts.md`, `docs/privacy.md` (+ pt-BR), `CHANGELOG.md` | |

"Upgrade (projects)" no CHANGELOG: `migrate_schemas`; ninguém é deslogado; configurar
cache compartilhado (Redis) se ainda não houver; `APP_WEB_SESSION_MAX_DAYS` (30) limita
as sessões web; `tokens_for`/`refresh_for` agora abrem sessão; `SESSION_LEGACY_TOKENS`
terá default `False` na próxima minor; código que emitia tokens direto pelo SimpleJWT
deve usar `tokens_for`; deploy em rolagem é seguro.

#### Como foi implementado (etapa B)

- Módulos: além dos planejados, `sessions/decode.py` (leitura do refresh token
  apresentado; a checagem da blacklist é por caminho), `rotation.py` (girar,
  registrar uso, `rotate_current` para a troca de senha) e `logout.py` (`logout`,
  `logout_everywhere`, `sid_of`). `lifetimes.py` guarda os lifetimes por canal;
  os valores nativos usam os da web até a etapa C trazer as chaves deles.
- Revogação (§4.2): o estado em cache é **apagado na hora** e "revogada" é
  gravado no commit. Gravar só no commit deixava uma janela, dentro da transação
  que revoga, em que um "ativa" em cache continuava respondendo; apagar antes
  fecha essa janela (quem perder o cache antes do commit é sobrescrito por ele).
  Quem lê grava "ativa" com `cache.add`, nunca por cima de um valor que já está
  lá: uma linha lida logo antes do commit não sobrescreve o "revogada" que o
  commit gravou. O UPDATE só toca as linhas ainda vivas, então uma revogação
  concorrente mantém o motivo dela e o sinal sai uma vez só.
- Reuso fora do refresh: o logout nativo e a adoção de um token antigo usam
  `sessions/reuse.py`. Uma geração velha no `logout/` (ou um token antigo de
  novo depois da tolerância) revoga a família como `reuse` e reporta; nunca
  comprova identidade para o `everywhere`.
- `legacy_jti` é uma constraint **única** condicional (não só índice): duas
  adoções concorrentes do mesmo token antigo disputam nela, e a perdedora lê a
  sessão da vencedora. A tolerância do token antigo conta a partir da adoção
  (`created_at`).
- `session_revoked` envia `user_id` (não `user`): uma chamada pode cobrir vários
  usuários (a ação do admin). `refresh_reuse_detected` envia `user_id`,
  `session_id`.
- Token com `sid` na blacklist (girado pela versão anterior) responde
  `token_not_valid`; refresh JWT expirado responde `session_expired`.
- `tokens.access_for(user, request=None, **claims)` abre uma sessão só de
  access (método `internal`); o playground do backlog usa ela em vez do
  `refresh_for`, então uma visita à página não deixa mais uma sessão de 30 dias.
  A sessão de suporte da equipe é só de access, com método `support`. Se um
  projeto ligar `CHECK_REVOKE_TOKEN`, os tokens novos continuam com o claim dele.
- Troca de senha com token sem `sid` (antigo) abre uma sessão nova (método
  `password`) em vez de girar.
- `tripaulx.W002` é check de deploy (`check --deploy`) e só para `LocMemCache`:
  o `DummyCache` não guarda nada, então nunca fica desatualizado.
- O `Max-Age` do cookie de refresh é `exp - iat` do token (exato num token novo,
  o tempo restante numa reemissão dentro da tolerância).
- `token/refresh/` é um `APIView` do SDK que mantém o header `WWW-Authenticate`
  do SimpleJWT (sem ele o DRF transforma um token recusado em 403).
- Template: só `APP_WEB_SESSION_MAX_DAYS` (exemplos de `.env` e
  `base_parts/tripaulx.py.jinja`) veio para a etapa B.
- Teste de concorrência: sob `django_db`, toda consulta que precisa de commit
  roda em threads com conexões próprias (o flush de um `TransactionTestCase`
  apagaria o tenant de teste dos outros testes).

### Etapa C: rotas nativas, tipo de cliente, lifetimes, template, docs

Decisões: D1, D6 (nativo), D7, D10 (metade nativa), D14, valores nativos da D5.

| Arquivos | |
|---|---|
| `accounts/api/native/` (pacote novo): `__init__.py`, `base.py` (`NativeMixin`, `NativeAutoSchema`), `views.py` (fábrica, refresh e logout nativos), `throttling.py`, `schema_urls.py`; `accounts/api/urls_native.py` (novo) | rotas nativas de accounts |
| `accounts/services/sessions/client.py` (headers nativos), `issue.py` (lifetimes nativos e payload `NativeSession`), `accounts/api/views/base.py` (payload por canal) | |
| `accounts/models/trusted_device.py`, `migrations/0008_trusted_device_installation.py`, `services/trusted_devices.py` | vínculo à instalação |
| `central/models/central_session.py`, `central_device.py`, `entry_pass.py`, `migrations/0008_native_clients.py` | tipo de cliente + instalação |
| `central/services/sessions.py`, `devices.py`, `passes.py`, `flow.py`, `central/conf.py`; `central/api/views/native.py` (novo), `central/api/urls_native.py` (novo), `central/api/urls_native_workspace.py` (novo) | central nativo |
| `vault/pii/normalize.py` (normalizador `installation`) | |
| `settings/rest.py` (taxas), `accounts/conf.py` (chaves nativas), `accounts/api/views/config.py` (`native_api_enabled`) | |
| `tests/project/urls.py`, `urls_public.py`; `tests/native/` (novo) | |
| template: `config/urls.py`, `config/urls_public.py`, `base_parts/rest.py.jinja`, `base_parts/tripaulx.py.jinja`, `.env.example.jinja`, `.env.prod.example.jinja`, `docs/frontend.md` (+ pt-BR), `CLAUDE.md.jinja` | |
| `docs/mobile.md`, `docs/pt-BR/mobile.md` (novos), `docs/accounts.md`, `docs/central.md`, `docs/routing.md` (+ pt-BR), `README.md`/`README.pt-BR.md` (uma linha), `CHANGELOG.md` | |

"Upgrade (projects)" no CHANGELOG: `migrate_schemas`; acrescentar os quatro includes
nativos aos URLconfs; `CORS_URLS_REGEX` exclui `/api/native/`; ligar
`APP_NATIVE_API=1` só com cache compartilhado; chaves de ambiente novas.

#### Como foi implementado (etapa C)

- Organização de `accounts/api/native/`: `base.py` tem só o `NativeMixin`;
  `schema.py` tem `NativeSchemaMixin` e `document()`, que acrescentam os
  cabeçalhos nativos, a tag, os formatos nativos de sucesso e as recusas comuns
  (400, 403, 404, 429) sobre a documentação da própria view web, por método
  HTTP (em vez de uma classe `NativeAutoSchema`); `views.py` tem a fábrica
  `native()` e as views nativas de refresh e logout; `auth.py` monta as views
  nativas de conta; `openapi.py` documenta refresh e logout. Os formatos
  nativos ficam em `accounts/api/serializers/native.py`
  (`NativeTokensResponse`, `NativeSessionResponse`,
  `NativePasswordChangedResponse`, `NativeRegistrationResponse`,
  `NativeEnterResponse`).
- Central: um modelo abstrato, `central/models/client.py` (`ClientFields`), dá
  `client_kind` e `installation` (com defaults no banco `web` e `""`) a
  `CentralSession`, `CentralDevice` e `EntryPass`.
  `central/services/installations.py` (`fields`, `matches`, `lookup`) é o
  único lugar que compara uma linha com a requisição; ele aceita todo índice
  candidato do id de instalação, então trocar a pimenta global não tira os
  apps.
- `NativeMixin.get_authenticate_header` sempre responde um desafio `Bearer`,
  então uma credencial recusada numa rota nativa anônima continua 401 (o DRF
  transforma um 401 sem `WWW-Authenticate` em 403).
- `InstallationRateThrottle` usa como chave o índice cego da instalação
  (escopo do workspace), nunca o id; um projeto cujo `DEFAULT_THROTTLE_RATES`
  não tenha `native_installation` recebe 60/min.
- O `logout/` nativo encerra a família do refresh token enviado (qualquer
  geração, só da mesma instalação) e a sessão do bearer; responde 204 mesmo
  para um token desconhecido, e 401 `not_authenticated` só para `everywhere`
  sem uma credencial válida.
- Check do sistema: `tripaulx.W002` (cache por processo) só é aviso quando
  `NATIVE_API_ENABLED` está ligado; fora isso é a nota `tripaulx.I002`, para
  um deploy de um processo sem Redis ainda passar no `check --deploy` com
  avisos tratados como erros.
- Testes: `tests/native/` (propriedades estáticas num laço sobre o URLconf
  nativo com todos os modos de cookie ligados, recusas, login e segundo fator,
  lifetimes, rotação, tolerância e reuso, toda linha da §5.7, logout, sessões,
  login central até o resgate nativo, throttle, o schema nativo com
  `--validate --fail-on-warn`); o `tests/test_native.py` do template confere
  que as rotas estão montadas, desligadas por padrão, e que um app entra sem
  cookie.
- Não nativos nesta etapa, como planejado: passkeys, aceitar convite,
  cadastro de workspace, desbloqueio central com passkey e a entrada da equipe
  da plataforma.

### Etapa 2 (0.14.0): domínios associados, passkeys nativas, links, versões

Fora do escopo deste desenho (D15), feita depois: `MOBILE_APPS` e os dois
arquivos `.well-known`, rotas nativas de passkey (workspace e central) que
aceitam só as origens que os apps assinam, `WEBAUTHN_REQUIRE_UV`, aceite de
convite por link, redefinição de senha e cadastro nativos, e
`NATIVE_MIN_VERSIONS` (426 `client_update_required`). Como usar:
`docs/pt-BR/mobile.md`; o que mudou: `CHANGELOG.md` 0.14.0. A etapa 3
(atestação, refresh preso a uma chave) veio na 0.15.0; veja
`docs/pt-BR/mobile.md` (chaves do aparelho, atestação do app).

## 15. Riscos

| Risco | Mitigação |
|---|---|
| A janela de tolerância deixa um ladrão com o token anterior pegar o atual | janelas curtas (30 s / 60 s), instalação conferida no nativo, reuso fora da janela revoga; a etapa 3 prende o refresh a uma chave |
| Uma nova tentativa nativa depois de 60 s desloga o usuário | documentado: tentar de novo logo, com backoff abaixo de 60 s; uma resposta perdida depois disso significa entrar de novo |
| Atraso na revogação sem cache compartilhado | aviso de system check; o fallback no banco limita a 60 s |
| O máximo absoluto da web desloga abas antigas todo mês | 30 dias, configurável, avisado no CHANGELOG; sessões adotadas começam a contar no upgrade |
| Vínculo do passe ausente para domínios próprios e modo corpo | documentado; passes nativos vinculados pela instalação |
| Corpos de erro ganham `code`/`fields`; o código derivado do 401 muda | chaves aditivas; o CHANGELOG lista os códigos novos; o kit tolera |
| Views anônimas de auth deixam de autenticar | intencional (bearer vencido não quebra mais o login); essas views não leem `request.user` (conferido view a view durante a A) |
| O id de instalação não é segredo | dito no `docs/mobile.md`; detecta uso indevido, não roubo |
| Throttle com CGNAT | escopo de refresh nativo 600/min por IP; o login fica de propósito no orçamento compartilhado com a web; os projetos ajustam as taxas |
| Aceitação de legado mantida para sempre por descuido | `SESSION_LEGACY_TOKENS` vira na próxima minor (compromisso no CHANGELOG) |
| Passkeys perdidas pela colisão antiga do handle | sem recuperação; nota no CHANGELOG |
| Apps híbridos (WebViews) recusados nas rotas nativas | documentado: usam as rotas web |

## 16. Achados durante o design (fora do escopo)

- `core/throttling.py`: throttles autenticados usam `request.user.pk` como chave, que se
  repete em todo schema, então o "usuário 1" de todo workspace divide um balde.
  Proposta: identidade `<schema>:<pk>`. Mudança pequena e separada.
  **Corrigido** depois da 0.11.0: clientes autenticados usam a chave
  `<schema>:<id do usuário>` (`core.throttling.user_ident`).
- A colisão da chave do desafio de registro é corrigida junto com a 5a (§6.1).
