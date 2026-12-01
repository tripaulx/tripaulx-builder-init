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

O `tripaulx.settings.apps` instala o app no schema público; rode
`migrate_schemas`.

## O fluxo

| Etapa | Requisição | Resposta |
|---|---|---|
| 1. E-mail | `POST /api/central/start/` `{email}` | `{ticket, expires_in, resend_in}` |
| 2. Código | `POST /api/central/code/` `{ticket, code}` | `{session, expires_in, workspaces}` |
| 3. Lista | `GET /api/central/workspaces/` | `{workspaces}` |
| 4. Senha | `POST /api/central/password/` `{workspace, password}` | `{workspaces}` |
| 5. Passe | `POST /api/central/enter/` `{workspace}` | `{entry_pass, enter_url, expires_in}` |
| 6. Entrada | `POST <enter_url>` `{entry_pass}` | os tokens daquele workspace |
| Sair | `POST /api/central/forget/` | 204 |

As etapas 3 a 5 e o "sair" mandam a `session` da etapa 2 no cabeçalho
`X-Central-Session`. Um workspace da lista é `{id, name, url, unlocked}`; o
`id` é o id público dele.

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
    conta segue ativa com o mesmo e-mail e a senha dela não mudou.
11. Senha errada conta por e-mail: cinco em quinze minutos travam a etapa, até
    para a senha certa.
12. "Sair" apaga a sessão central e tudo o que ela destravou.
13. Os tokens emitidos na entrada são presos ao schema do workspace, como todo
    token do SDK.
14. A etapa do e-mail responde igual para qualquer endereço. O envio para um
    endereço sem workspace tem teto em `CENTRAL_UNKNOWN_SENDS_PER_HOUR`.

Mais duas, sobre contas mais fortes:

- Quem tem aplicativo autenticador ainda é perguntado pelo código dele: a
  etapa 6 responde o desafio `mfa_required` de sempre e o login termina em
  `login/verify/`.
- Uma conta que só entra por passkey não pode ser destravada com senha.

## Uma senha para vários workspaces

O destravamento confere a senha só dentro do workspace escolhido. As contas do
mesmo e-mail em outros workspaces são destravadas junto **só quando guardam
exatamente o mesmo registro de senha** (mesmo sal e mesmo hash), o que acontece
quando o registro foi copiado de uma conta para a outra. Digitar a mesma senha
duas vezes em dois workspaces cria dois registros diferentes, e cada um é
pedido uma vez.

## Provas

O `tripaulx.accounts` envia o sinal `email_proven` quando um código enviado
por e-mail é digitado (verificação, código de login, redefinição de senha) e
quando um convite é aceito. O `tripaulx.central` grava isso numa linha de
`EmailProof`. Uma conta criada por um administrador não tem prova até o dono
dela digitar um código.

## Opções

Todas em `TRIPAULX`, com os padrões em `tripaulx/central/conf.py`:
`CENTRAL_LOGIN_ENABLED`, `CENTRAL_CODE_*`, `CENTRAL_CODES_PER_EMAIL_PER_HOUR`,
`CENTRAL_STARTS_PER_IP_PER_HOUR`, `CENTRAL_UNKNOWN_SENDS_PER_HOUR`,
`CENTRAL_SESSION_SECONDS`, `CENTRAL_PASSWORD_MAX_FAILURES`,
`CENTRAL_PASSWORD_WINDOW_SECONDS`, `CENTRAL_PASS_TTL_SECONDS`,
`CENTRAL_ENTER_PATH`, `CENTRAL_ORIGINS` e `CENTRAL_MAX_WORKSPACES`.

Os limites usam o cache, como os limites da API: em produção é preciso um
cache compartilhado por todos os processos.

## Navegador confiável

O `code/` aceita `trust_device: true` e então responde também com
`device_token` e `device_token_max_age` (30 dias). Mandar esse token no
`start/` (`{email, device_token}`) pula o código: a resposta já é a sessão
central, com `trusted_device: true`. Ele substitui **só o código**: uma sessão
nova começa com todos os workspaces travados, então a senha continua sendo
pedida. O token é preso a um e-mail e só o hash é gravado.
`POST /api/central/devices/forget/` `{device_token}` deixa de confiar no
navegador. `CENTRAL_TRUSTED_DEVICES` desliga o recurso.

## Sessão em cookie

Com `CENTRAL_SESSION_COOKIE` ligado, o token da sessão não vem no corpo: ele
vai num cookie `HttpOnly`, `Secure`, `SameSite=Strict` limitado aos endpoints
centrais, e as etapas seguintes o leem de lá (o cabeçalho continua valendo). A
mesma regra de origem do cookie de refresh se aplica
([accounts](accounts.md#refresh-token-em-cookie)). Junto com `REFRESH_COOKIE`,
um front end de navegador nunca guarda token de longa duração onde um script
consiga ler.

## Admin

Provas, sessões, navegadores confiáveis e passes aparecem no Django admin
**só do schema público**, somente leitura. Apagar uma linha a revoga. Eles
nunca aparecem no admin de um workspace, porque as tabelas guardam linhas de
todos os workspaces.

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
  token**: a sessão acaba quando o access acaba.
- O tipo do passe vem do banco: um passe de membro nunca vira passe da equipe.
- Quem pediu tem de continuar na equipe na hora do resgate.
- O workspace manda: desativar a conta de suporte fecha a porta, e o SDK nunca
  reativa uma conta que o workspace desativou.

## O que ainda não está aqui

- Passkey no login central.
