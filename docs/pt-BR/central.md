# Login central e troca de workspace

O `tripaulx.central` dá a quem participa de vários workspaces um lugar só para
entrar e um caminho para ir de um workspace a outro. Funciona com workspaces
roteados por subdomínio, por caminho ou pelos dois ([roteamento](routing.md)).

English version: [../central.md](../central.md).

## A ideia

**Não existe conta global.** Cada workspace mantém os próprios usuários e as
próprias senhas. O que liga a pessoa aos workspaces dela é um endereço de
e-mail que ela comprovou que lê.

O lado central **nunca emite token de um workspace**. Ele entrega um passe de
entrada de uso único, e o próprio workspace confere tudo de novo e emite os
tokens dele. Assim, uma falha no login central não basta para abrir a sessão
de um workspace.

## Ligação

O template do projeto já faz isto.

```python
# config/urls_public.py (schema público)
(path("api/central/", include("tripaulx.central.api.urls")),)

# config/urls.py (workspaces)
(path("api/auth/", include("tripaulx.central.api.urls_workspace")),)
```

Os apps nativos têm as mesmas etapas em `/api/native/v1/` (veja
[Apps nativos](#apps-nativos) e [mobile](mobile.md)):

```python
# config/urls_public.py
(path("api/native/v1/central/", include("tripaulx.central.api.urls_native")),)

# config/urls.py
(path("api/native/v1/auth/", include("tripaulx.central.api.urls_native_workspace")),)
```

O `tripaulx.settings.apps` instala o app no schema público; rode
`migrate_schemas`.

## O fluxo

| Etapa | Requisição | Resposta |
|---|---|---|
| 1. E-mail | `POST /api/central/start/` `{email}` | `{ticket, expires_in, resend_in}` |
| 2. Código | `POST /api/central/code/` `{ticket, code}` | `{session, expires_in, workspaces}` |
| 3. Lista | `GET /api/central/workspaces/` | `{workspaces}` |
| 4. Senha | `POST /api/central/password/` `{workspace, password}` | `{workspaces}` |
| 4. ou passkey | `POST /api/central/passkey/options/` `{workspace}`, depois `POST /api/central/passkey/verify/` `{workspace, credential}` | `{options, expires_in}`, depois `{workspaces}` |
| 4. ou convite | `POST /api/central/invitations/accept/` `{workspace, full_name, password, password_confirm, ...}` ([convites informativos](#convites-informativos)) | `{workspaces}` |
| 5. Passe | `POST /api/central/enter/` `{workspace}` | `{entry_pass, enter_url, expires_in}` |
| 6. Entrada | `POST <enter_url>` `{entry_pass}` | os tokens daquele workspace |
| Sair | `POST /api/central/forget/` | 204 |

As etapas 3 a 5 e o "sair" mandam a `session` da etapa 2 no cabeçalho
`X-Central-Session`. Um workspace da lista é
`{id, name, url, unlocked, passkey, role}`; o `id` é o id público dele,
`passkey` diz se ele pode ser destravado com passkey a partir desta página
([abaixo](#passkey-no-lugar-da-senha)) e `role` é o papel da conta nele
(`owner`, `admin` ou `member`).

Trocar de workspace é repetir as etapas 5 e 6. A etapa 4 só é necessária para
um workspace que não esteja `unlocked`: nesse caso a etapa 5 responde 403 com
`password_required`.

## As regras

1. Os endpoints centrais só existem no schema público; o resgate só existe
   dentro de um workspace.
2. O passe tem 256 bits aleatórios. Só o hash é gravado, numa tabela do schema
   público, e ele vale 60 segundos.
3. O passe é queimado por um `UPDATE` condicional **antes** de qualquer outra
   conferência: é de uso único mesmo quando o resto falha.
4. O passe é de um workspace: o destino tem de ser o schema para o qual a
   requisição foi roteada.
5. O passe leva o id do usuário naquele schema **e** o e-mail; os dois têm de
   bater com uma conta ativa.
6. O e-mail atual da conta tem de estar comprovado naquele workspace. Trocar o
   e-mail invalida a prova.
7. Quando a requisição traz `Origin`, ele tem de ser um dos hostnames públicos
   ou estar em `CENTRAL_ORIGINS`.
8. Um workspace só é listado onde a conta comprovou o e-mail: um código
   enviado por e-mail foi digitado ali, ou um convite foi aceito. Ter cadastro
   com um endereço não basta, porque quem administra um workspace pode criar
   conta com o e-mail de qualquer pessoa.
9. A lista é conferida de novo a cada leitura: o workspace existe e está
   ativo, a conta está ativa e o e-mail dela ainda é o comprovado.
10. O workspace fica destravado enquanto a sessão central vive (12 horas), a
    conta segue ativa com o mesmo e-mail e a senha dela não mudou (ou,
    destravado com passkey, a conta ainda tem aquela passkey).
11. Senha errada e passkey que falhou contam juntas, por e-mail: cinco em
    quinze minutos travam a etapa, até para a senha ou a passkey certa.
12. "Sair" apaga a sessão central e tudo o que ela destravou.
13. Os tokens emitidos na entrada são presos ao schema do workspace, como todo
    token do SDK.
14. A etapa do e-mail responde igual para qualquer endereço. O envio para um
    endereço sem workspace tem teto em `CENTRAL_UNKNOWN_SENDS_PER_HOUR`.

Mais duas, sobre contas mais fortes:

- Quem tem aplicativo autenticador e destravou o workspace com a senha ainda
  é perguntado pelo código dele: a etapa 6 responde o desafio `mfa_required`
  de sempre e o login termina em `login/verify/`. Destravado com passkey, não
  é perguntado: a passkey é o fator forte, como no login por passkey do
  próprio workspace.
- Uma conta que só entra por passkey não pode ser destravada com senha; ela
  destrava com a passkey.

## Uma senha para vários workspaces

O destravamento confere a senha só dentro do workspace escolhido. As contas do
mesmo e-mail em outros workspaces são destravadas junto **só quando guardam
exatamente o mesmo registro de senha** (mesmo sal e mesmo hash), o que acontece
quando o registro foi copiado de uma conta para a outra. Digitar a mesma senha
duas vezes em dois workspaces cria dois registros diferentes, e cada um é
pedido uma vez.

## Passkey no lugar da senha

Um workspace também pode ser destravado com uma passkey da conta dentro dele.
Não existe passkey central: as passkeys ficam na conta, dentro do schema do
workspace, do jeito que o workspace as cadastrou ([accounts](accounts.md)). O
login central só roda a cerimônia contra elas.

1. `POST /api/central/passkey/options/` `{workspace}` responde
   `{options, expires_in}`. Passe `options` para `navigator.credentials.get`.
2. `POST /api/central/passkey/verify/` `{workspace, credential}` com o
   resultado responde a lista `{workspaces}` atualizada. Depois, a etapa 5 de
   sempre.

As regras:

- **Quais passkeys.** A asserção é conferida dentro do schema do workspace,
  contra as passkeys das contas que a lista mostra para o e-mail comprovado
  ali, e nada mais. Uma passkey de outra conta, ou da mesma pessoa em outro
  workspace, é recusada.
- **Qual RP ID.** O mesmo para o qual as passkeys do workspace foram criadas:
  o host do endereço do workspace, ou `WEBAUTHN_RP_ID` quando o projeto o
  fixa. O navegador só o usa quando o host da página é esse RP ID ou um
  subdomínio dele. O servidor não vê a página: ele decide `passkey` pelo host
  da requisição à API central e confere a origem contra esse host mais
  `WEBAUTHN_ORIGINS`. Então:
  - modo caminho: todos os workspaces dividem o hostname, então há um RP ID
    só. Nada para configurar quando o front-end é servido pelo host da API;
  - modo subdomínio: fixe `WEBAUTHN_RP_ID` no domínio pai (ex.:
    `example.com`) **antes** de as pessoas cadastrarem passkeys; sem isso as
    passkeys de um workspace pertencem ao subdomínio dele e `passkey` é falso.
    Fixá-lo depois invalida todas as passkeys já cadastradas, também no login
    por passkey do próprio workspace: contas só com passkey precisam religar o
    login por senha antes, e as pessoas cadastram as passkeys de novo;
  - front-end em outra origem (uma listada em `CENTRAL_ORIGINS`): liste essa
    origem também em `WEBAUTHN_ORIGINS` (`APP_WEBAUTHN_ORIGINS`) e sirva-o de
    um host sob o RP ID. Sem isso `passkey` pode vir verdadeiro enquanto o
    navegador recusa o RP ID ou a conferência da origem falha, e cada falha
    conta para o bloqueio;
  - os dois modos: um workspace endereçado por caminho funciona como no modo
    caminho; um com domínio próprio precisa que o RP ID fixado cubra esse
    domínio.
- **O desafio** fica no servidor, preso à sessão central e ao workspace, por
  `WEBAUTHN_CHALLENGE_TTL` segundos (300). Ele é removido antes de a asserção
  ser conferida: uso único, mesmo quando a conferência falha. Um `options/`
  novo o substitui. Como os outros desafios WebAuthn, precisa de um cache
  compartilhado por todos os processos.
- **Falhas.** Asserção que falhou, desafio ausente ou já usado e workspace
  desconhecido respondem o mesmo 401 e contam para o bloqueio da regra 11,
  junto com as senhas erradas. O escopo de throttle é `central_passkey`.
- **O que destrava.** Só aquele workspace. Uma passkey nunca destrava os
  outros workspaces, nem os que guardam o mesmo registro de senha.
- **Quando trava de novo.** Quando a sessão acaba, quando a conta é
  desativada ou o e-mail dela muda, e quando aquela passkey é removida. Uma
  senha nova não trava: a senha não foi usada.
- **O passe.** Ele registra que uma passkey destravou o workspace, e qual. O
  resgate confere se a conta ainda tem aquela passkey; as regras da senha
  (não ser só-passkey) não valem para ele.
- **Nada antes do e-mail.** Os dois endpoints exigem a sessão central, então
  ninguém descobre se uma conta tem passkey antes de comprovar o e-mail. Um
  workspace fora da lista responde como um sem passkeys.

## Convites informativos

Com `INVITATION_MODE = "informative"` ([accounts](accounts.md#convites-informativos))
o e-mail do convite não abre nada: ele indica esta página de login. A pessoa
convidada digita o endereço, comprova-o com o código e encontra o convite na
lista:

```json
{"id": "<uuid>", "name": "Acme", "url": "...", "unlocked": false,
 "passkey": false, "role": "admin",
 "invitation": {"expires_at": "2027-01-08T12:00:00Z", "full_name": "Ana Souza"}}
```

`role` é o papel do convite e `invitation.full_name` o nome digitado por quem
convidou (um preenchimento). Escolher a entrada pede o nome completo
(obrigatório), uma nova senha duas vezes e os campos de `invitation_fields`
(de `GET /api/auth/config/`), enviados no nível de cima do corpo:

```
POST /api/central/invitations/accept/
X-Central-Session: <session>
{"workspace": "<uuid>", "full_name": "Ana Souza", "password": "...",
 "password_confirm": "...", "tax_id": "...", "display_name": "Ana"}
```

A conta é criada dentro do workspace com o e-mail verificado (o código
comprovou a caixa) e o papel do convite, o convite é reivindicado na mesma
transação, a prova é gravada (`email_proven`, `via="central_invitation"`), e a
resposta é a lista de novo, com o workspace agora uma entrada normal,
`unlocked`: a etapa 5 (`enter/`) emite o passe.

Como a lista encontra convites: eles vivem no schema de cada workspace,
cifrados e indexados com a chave e a pimenta do workspace, enquanto a sessão
central só conhece o índice cego **global** do e-mail. Uma tabela pública,
`PendingInvitation`, guarda esse índice global com o schema do workspace, o id
do convite e a validade. Ela é gravada e apagada na mesma transação que cria,
substitui, revoga ou aceita o convite (sinais `invitation_issued` e
`invitation_closed`), e só no modo informativo. É uma pista: toda listagem
confere de novo, dentro do schema, que o convite segue pendente, que o e-mail
dele ainda é o da sessão, que o e-mail ainda não tem conta ali (um membro
mantém a entrada normal) e que o workspace está ativo e o schema existe.
Qualquer outra coisa não lista nada. Linhas expiradas, workspaces inativos e
workspaces já listados ficam fora da própria consulta,
`CENTRAL_MAX_WORKSPACES` limita as entradas que passaram nas checagens, e as
linhas lidas são limitadas (quatro vezes esse limite), então linhas velhas ou
em excesso não empurram um convite real para fora da lista. Um endereço
convidado também conta como
conhecido na etapa 1, então recebe o código mesmo com
`CENTRAL_UNKNOWN_SENDS_PER_HOUR = 0`.

Regras da etapa:

- Exige a sessão central (cabeçalho ou cookie, como as etapas 3 a 5) e
  responde 404 no modo link.
- A sessão precisa ter sido aberta por um **código digitado para ela**. Uma
  sessão aberta por um [navegador confiável](#navegador-confiável) (sem
  código) pode listar convites, mas aqui responde 403 `code_required`: a
  caixa de e-mail é comprovada por um código, nunca só pelo dispositivo. O
  cliente recomeça com `start/` `{email, require_code: true}`, que ignora o
  token do dispositivo (corpo ou cookie) e sempre envia um código. Sessões
  abertas antes desta coluna existir contam como sessões de dispositivo.
- Divide o bloqueio da senha: recusada com `locked` enquanto bloqueada, e um
  workspace sem convite para o e-mail conta como uma tentativa errada, assim
  como um valor único (o documento) que outra conta já tem (a resposta segue
  a do cadastro). Uma senha fraca ou um campo faltando não contam.
- Escopo de throttle `central_password`.
- Um segundo aceite, ou um convite revogado, substituído ou expirado depois
  de a lista ser lida, responde 400 `invitation_invalid`. Dois aceites no
  mesmo instante criam uma conta só.
- As regras de senha são as do workspace (`password_rejected`, `field`); os
  campos são validados pelo model de usuário (`invalid`, `field`); o que não
  está em `INVITATION_FIELDS` é ignorado, então papel ou flags de staff não
  podem ser enviados.

## Provas

O `tripaulx.accounts` envia o sinal `email_proven` quando um código enviado
por e-mail é digitado (verificação, código de login, redefinição de senha) e
quando um convite é aceito (pelo link, ou no login central depois do código:
`via="central_invitation"`). O `tripaulx.central` grava isso numa linha de
`EmailProof`. Uma conta criada por um administrador não tem prova até o dono
dela digitar um código. A exceção é
`create_workspace_admin --email-proven` (que o `./start` passa): o operador
do servidor responde pelo e-mail e a prova fica gravada com `via="operator"`.

## Opções

Todas em `TRIPAULX`, com os padrões em `tripaulx/central/conf.py`:
`CENTRAL_LOGIN_ENABLED`, `CENTRAL_CODE_*`, `CENTRAL_CODES_PER_EMAIL_PER_HOUR`,
`CENTRAL_STARTS_PER_IP_PER_HOUR`, `CENTRAL_UNKNOWN_SENDS_PER_HOUR`,
`CENTRAL_SESSION_SECONDS`, `CENTRAL_PASSWORD_MAX_FAILURES`,
`CENTRAL_PASSWORD_WINDOW_SECONDS`, `CENTRAL_PASS_TTL_SECONDS`,
`CENTRAL_ENTER_PATH`, `CENTRAL_NATIVE_ENTER_PATH` (onde um app nativo resgata
o passe, padrão `/api/native/v1/auth/enter/`), `CENTRAL_ORIGINS`,
`CENTRAL_PASS_BIND_COOKIE_NAME`,
`CENTRAL_MAX_WORKSPACES` e
`CENTRAL_RETENTION_DAYS` (dias que uma sessão ou um navegador confiável
expirado fica guardado antes de ser apagado; 0, o padrão, apaga ao expirar). A etapa
da passkey também lê `WEBAUTHN_RP_ID`, `WEBAUTHN_ORIGINS` e
`WEBAUTHN_CHALLENGE_TTL` do `tripaulx.accounts`.

Os limites usam o cache, como os limites da API: em produção é preciso um
cache compartilhado por todos os processos.

## Navegador confiável

O `code/` aceita `trust_device: true` e então responde também com
`device_token` e `device_token_max_age` (30 dias). Mandar esse token no
`start/` (`{email, device_token}`) pula o código: a resposta já é a sessão
central, com `trusted_device: true` (`require_code: true` ignora o token e
envia um código mesmo assim). Ele substitui **só o código**: uma sessão
nova começa com todos os workspaces travados, então a senha (ou uma passkey)
continua sendo pedida. O token é preso a um e-mail e só o hash é gravado.
`POST /api/central/devices/forget/` `{device_token}` deixa de confiar no
navegador. `CENTRAL_TRUSTED_DEVICES` desliga o recurso.

Com `CENTRAL_SESSION_COOKIE` ligado, o token nunca viaja num corpo: o `code/`
o grava num cookie próprio `HttpOnly`, `SameSite=Strict`
(`CENTRAL_DEVICE_COOKIE_NAME`, padrão `tpsdk_central_device`, caminho da API
central, `max_age` = `CENTRAL_DEVICE_MAX_AGE`), e o `start/` e o
`devices/forget/` o leem dali (só de uma origem confiável). A resposta do
`code/` continua trazendo `device_token_max_age`. O `devices/forget/` com corpo
vazio esquece o navegador do cookie e o apaga.

## Erros

Toda recusa responde `{detail, code, ...}`: `detail` é a mensagem traduzida
para pessoas, `code` é estável e é nele que o cliente decide o que fazer.

| Código | Status | Quando |
|---|---|---|
| `invalid_code` | 400 | código ou ticket errado, vencido ou desconhecido |
| `code_locked` | 429 | códigos errados demais: peça um novo |
| `too_many_codes` | 429 | códigos demais para o endereço ou o IP nesta hora |
| `session_expired` | 401 | sem sessão central, ou ela acabou: recomece |
| `invalid_password` | 401 | senha errada, ou um workspace que não está na lista |
| `passkey_failed` | 401 | a asserção da passkey falhou (mesmas regras acima) |
| `passkey_unavailable` | 400 | o workspace não pode ser destravado com passkey aqui |
| `locked` | 429 | cinco destravamentos falhos: aguarde |
| `password_required` | 403 | o workspace não está destravado (etapa 5) |
| `code_required` | 403 | aceitar um convite numa sessão aberta por navegador confiável: recomece com `require_code` |
| `invitation_invalid` | 400 | o convite acabou (aceito, revogado, substituído, expirado) ou não é deste e-mail |
| `password_rejected` | 400 | a nova senha de um convite quebra uma regra (`field`) |
| `pass_refused` | 401 | o passe não pode ser resgatado (etapa 6) |

`locked` e `too_many_codes` trazem também `retry_after` (segundos), repetido
no cabeçalho `Retry-After`: o tempo até acabar a janela do bloqueio ou a
janela de uma hora. Os throttles do DRF respondem 429 com `code: "throttled"`,
`retry_after` e `Retry-After`; todo outro erro também traz `code` (veja
[accounts](accounts.md#erros)). As flags booleanas das versões anteriores (`password_required: true`,
`passkey_unavailable: true`) continuam sendo enviadas.

## Sessão em cookie

Com `CENTRAL_SESSION_COOKIE` ligado, o token da sessão não vem no corpo: ele
vai num cookie `HttpOnly`, `Secure`, `SameSite=Strict` limitado aos endpoints
centrais, e as etapas seguintes o leem de lá (o cabeçalho continua valendo). A
mesma regra de origem do cookie de refresh se aplica
([accounts](accounts.md#refresh-token-em-cookie)). Junto com `REFRESH_COOKIE`,
um front end de navegador nunca guarda token de longa duração onde um script
consiga ler.

### O passe fica preso ao navegador

`HttpOnly` impede um script de copiar um token guardado, não de pedir um novo:
um script injetado na página central poderia gerar um passe e resgatá-lo de
outra máquina, recebendo lá um refresh token novo. Por isso, no modo cookie
(`CENTRAL_SESSION_COOKIE` ou `REFRESH_COOKIE` ligado), `enter/` e
`staff/enter/` também gravam um nonce aleatório num cookie `HttpOnly`,
`Secure`, `SameSite=Strict` (`CENTRAL_PASS_BIND_COOKIE_NAME`, padrão
`tpsdk_pass_bind`, caminho `/`, `max_age` = `CENTRAL_SESSION_SECONDS`), e o
passe guarda o SHA-256 dele. O domínio do cookie é o `BASE_DOMAIN` quando os
workspaces têm subdomínio (modos `subdomain` e `both`) e o próprio host central
quando são roteados por caminho, para o navegador enviá-lo ao workspace. O
resgate queima o passe primeiro e depois o recusa (`pass_refused`, no log como
`unbound`) sem o mesmo cookie. O valor do cookie leva um MAC que o prende à
sessão central (ou à conta de staff) que pediu, então o servidor só reaproveita
um valor que ele mesmo emitiu para aquela sessão: um script não consegue plantar
um valor que conheça. Depois que o navegador tem o cookie, o nonce dele serve
a todos os passes seguintes, os paralelos inclusive. Os primeiros passes de um
navegador não podem ser pedidos em paralelo: cada um criaria o próprio nonce, o
último `Set-Cookie` vence, e os outros passes são recusados (`unbound`) e
queimados. O kit web pede um passe por vez e não precisa de mais nada (as
requisições dele já levam cookies).

Ficam sem vínculo, e são resgatados como antes: o modo corpo (o script lê o
token da sessão de qualquer jeito); um workspace que o cookie não alcança (um
domínio próprio, um host central fora do `BASE_DOMAIN` ou um domínio-base de um
rótulo só, como `localhost`, ou, por caminho, um workspace em outro host); os
passes emitidos antes da atualização. O workspace e o host central precisam ser
do mesmo site (são, por subdomínio e por caminho), senão o `SameSite=Strict`
segura o cookie.

## Apps nativos

`/api/native/v1/central/` serve `start/`, `code/`, `workspaces/`, `password/`,
`passkey/options/`, `passkey/verify/`, `invitations/accept/`, `enter/`, `forget/` e `devices/forget/` aos apps nativos, nos hosts públicos,
com as regras de toda rota nativa ([mobile](mobile.md)): nenhum cookie entra
ou sai, navegadores são recusados (403 `browser_not_allowed`), o
`X-Installation-Id` é obrigatório e tudo responde 404 enquanto
`NATIVE_API_ENABLED` está desligado.

- A sessão central vai no corpo e volta só no `X-Central-Session`; o token do
  dispositivo confiável, só no corpo.
- Cada sessão central, dispositivo confiável e passe registra o seu cliente:
  `client_kind` (`web`, `ios`, `android`, `unknown`) e, para um app,
  `installation` (o índice cego do id de instalação, escopo da plataforma).
  Cada um só vale para aquele cliente: uma sessão ou dispositivo da web numa
  rota nativa (ou o contrário), ou de outra instalação, responde como um
  desconhecido (`session_expired`, o código pedido de novo).
- `enter/` responde `enter_url` = `<workspace>` + `CENTRAL_NATIVE_ENTER_PATH`.
  O passe fica preso à instalação, não a um cookie: só aquela instalação o
  resgata, na rota nativa. Um passe da web na rota nativa, um passe nativo na
  rota web, ou um passe de outra instalação é queimado e recusado
  (`pass_refused`, no log como `wrong_client`).
- O resgate responde uma sessão nativa (os tokens no corpo e as suas
  durações), ou o desafio `mfa_required` para terminar em
  `/api/native/v1/auth/login/verify/`.
- Desbloquear com passkey precisa dos apps em `MOBILE_APPS`: o RP ID é o do
  workspace (ou `WEBAUTHN_RP_ID`), qualquer que seja o host da requisição, e só
  as origens que os apps assinam são aceitas ([mobile](mobile.md#domínios-associados-e-passkeys)).
  Sem eles `passkey` vem `false` e as opções respondem `passkey_unavailable`.
- Ainda não nativa: a entrada da equipe da plataforma.

As linhas de antes desta versão são `web` sem instalação, então os navegadores
continuam funcionando.

## Admin

Provas, sessões, navegadores confiáveis e passes aparecem no Django admin
**só do schema público**, somente leitura. Apagar uma linha a revoga. Eles
nunca aparecem no admin de um workspace, porque as tabelas guardam linhas de
todos os workspaces.

## Dados pessoais

Essas tabelas nunca guardam o endereço: só o seu **índice cego global**
(`email_index`, com a `APP_PII_INDEX_PEPPER`), que é tudo de que os limites, o
HMAC do código e o diretório precisam. O e-mail da conta é decifrado dentro do
próprio workspace e comparado com esse índice. IPs, user agents e o membro da
equipe de um passe são cifrados com a chave da plataforma. De um app nativo, só o índice
cego do id de instalação (`installation`, escopo da plataforma) é guardado,
nunca o id. O admin encontra uma linha pelo endereço exato.

- Depois de trocar a pimenta global, rode `reindex_personal_data --global`
  logo após o deploy: as comprovações são encontradas só pelo índice atual, e
  o comando as refaz a partir da conta a que apontam. Os convites pendentes
  são refeitos do mesmo jeito, a partir dos convites pendentes de cada
  workspace; um schema que não existe no banco é pulado, e um que falha é
  registrado no log (só o nome do schema e a classe do erro) e pulado sem
  parar os demais.
- O `purge_personal_data` apaga códigos, passes, sessões e navegadores
  confiáveis expirados (`CENTRAL_RETENTION_DAYS`), e as pistas de convite cujo
  convite expirou.
- As funções de serviço recebem o índice, não o endereço:
  `directory.proven_workspaces(index)`, `sessions.open_session(request, index)`,
  `devices.trust(request, index)` (`central.services.emails.email_index`).

Ver [privacidade](privacy.md).

## Equipe da plataforma entrando num workspace

A plataforma não guarda chave mestra. Para ajudar um cliente, alguém da equipe
da plataforma entra pela **conta de suporte daquele workspace**: um membro
comum dele, com o e-mail de `CENTRAL_SUPPORT_EMAIL` e sem senha.
`CENTRAL_SUPPORT_AUTOCREATE` a cria em todo workspace novo;
`tripaulx.central.services.support.ensure_account` a cria nos que já existem.

| Etapa | Requisição (schema público, JWT da equipe) | Resposta |
|---|---|---|
| Lista | `GET /api/central/staff/workspaces/` | `{workspaces: [{id, name, can_enter}]}` |
| Passe | `POST /api/central/staff/enter/` `{workspace}` | `{entry_pass, enter_url, expires_in}` |

- Só um usuário `is_staff` ativo do schema público pode pedir.
- O pedido e a entrada vão para a trilha de auditoria do workspace, com quem
  pediu.
- O passe é resgatado no `api/auth/enter/` de sempre. A resposta é um access
  token, com o e-mail de quem entrou no claim `staff_actor`, e **sem refresh
  token**: a sessão acaba quando o access acaba. Ela é uma `AuthSession`
  (método `support`) como qualquer outra: desativar a conta de suporte (ou a
  ação "Encerrar" do admin) para o access token dela na hora.
- O tipo do passe vem do banco: um passe de membro nunca vira passe da equipe.
- Quem pediu tem de continuar na equipe na hora do resgate.
- O workspace manda: desativar a conta de suporte fecha a porta, e o SDK nunca
  reativa uma conta que o workspace desativou.
