# Parceiros, workspaces de clientes e assentos

O `tripaulx.partners` deixa um workspace criar e operar outros workspaces: uma
agência que cuida do espaço dos clientes, um escritório de contabilidade que
cuida dos números de cada empresa. O parceiro e cada cliente são workspaces
comuns, cada um com o próprio schema e os próprios usuários.

English version: [../partners.md](../partners.md).

## Como tornar um workspace parceiro

```bash
uv run python manage.py make_partner --schema acme
uv run python manage.py make_partner --schema acme --off
```

O admin do schema público faz o mesmo. Desligar um parceiro esconde os
endpoints dele; os clientes e assentos ficam como estão.

## Criando parceiros (equipe da plataforma)

A equipe da plataforma cria um parceiro em um passo só: o workspace, a linha
de parceiro e o convite ao dono, com o papel de dono.

```bash
uv run python manage.py create_partner --name "Acme Accounting" \
  --owner-email ana@example.com --owner-name "Ana Souza" [--slug acme] [--actor ops@example.com]
```

O mesmo serviço responde no schema público, para uma tela do produto:
`tripaulx.partners.services.platform` (`create_partner`, `list_partners`,
`find_partner`, `set_partner_active`, `resend_owner_invitation`).

| Requisição (schema público, JWT de staff) | Resposta |
|---|---|
| `GET /api/platform/partners/` | `{partners: [parceiro]}` |
| `POST /api/platform/partners/` `{name, slug?, owner_email, owner_name}` | 201 `{...parceiro, owner_invited: true}` |
| `PATCH /api/platform/partners/<id>/` `{active}` | `parceiro` |
| `POST /api/platform/partners/<id>/resend-invitation/` | `{email, expires_at, owner_invited: true}` |

`parceiro` é `{id, name, url, active, created_at, clients, owners: [{email,
accepted}]}`: `id` é o id público do workspace, `url` o endereço dele no modo
de roteamento ativo, `clients` quantos workspaces clientes ele opera, e
`owners` os donos que já entraram (`accepted: true`) seguidos dos convites de
dono ainda pendentes.

Monte no URLconf do schema público (o template já faz):

```python
path("api/platform/partners/", include("tripaulx.partners.api.urls_platform"))
```

- **Quem.** Um usuário `is_staff` ativo do schema público, com o JWT do
  schema público (o `/api/auth/login/` normal + segundo fator lá), a mesma
  porta da [entrada da equipe](central.md#equipe-da-plataforma-entrando-num-workspace). Anônimo recebe 401, um token de
  workspace 401 (é de outro schema), qualquer outro 403. Num schema de
  workspace todas as rotas são 404. Escopo de throttle `platform_staff`.
- **Uma transação.** O schema, a linha de parceiro e o convite são criados
  juntos; se um passo falha depois de o schema existir, o PostgreSQL desfaz o
  schema junto com as linhas (DDL é transacional). Nada é removido à mão,
  então um schema que já existia nunca é tocado. O e-mail só sai depois do
  commit.
- **O slug** segue as regras de workspace e vem do nome quando fica em branco
  (`acme_accounting`, depois `acme_accounting_2`...). Um slug cujo schema já
  existe no banco, sendo workspace ou não, é `slug_taken`.
- **O dono** é convidado pelo caminho de sistema dos convites
  (`invitations.create_for_platform`): a equipe não é usuária do workspace
  novo, então `invited_by` fica vazio e o e-mail cita o membro da equipe (o
  comando cita a plataforma). Aceitar o link define a senha e registra a prova
  do e-mail (`via = invitation`), então o dono aparece no
  [login central](central.md). O nome digitado pela equipe vale, a menos que o
  dono digite o próprio. Com
  [convites informativos](accounts.md#convites-informativos) o e-mail não
  leva link: o dono entra no login central com o código do e-mail e aceita
  lá (`via = central_invitation`).
- **Reenviar** gera um link e um prazo novos; o link antigo para de
  funcionar. Só o convite emitido pela plataforma é reenviado. Depois que
  qualquer dono entrou a resposta é `owner_joined`, mesmo que os donos tenham
  convidado outra pessoa como dona (esses convites são deles); sem convite
  nenhum, 404 `invitation_not_found`.
- **O link do comando.** Sem requisição não há porta, e o esquema é `https`, a
  menos que o projeto rode com `DEBUG` ligado e `SECURE_SSL_REDIRECT`
  desligado (aí `http`), a mesma regra da flag `Secure` dos cookies do SDK
  (`tenants.services.domains.default_scheme`). Um `runserver` local em outra
  porta recebe um link sem ela.
- **Desligar** (`active: false`) esconde os endpoints de parceiro no workspace
  dele, como o `make_partner --off`; clientes e assentos ficam como estão.
- **Auditoria**: `partner.created`, `partner.activated`, `partner.deactivated`
  e `partner.invitation_resent` vão para a trilha do parceiro com o e-mail da
  equipe (ou o `--actor` do comando, `cli` por padrão).

Códigos de erro (`{detail, code, field?}`): `slug_taken`, `invalid_slug`,
`reserved_slug`, `invalid_email`, `owner_joined`, `invitation_not_found`,
`not_found`.

## A API (dentro do workspace parceiro)

Só donos e administradores do parceiro. Em qualquer workspace que não seja um
parceiro ativo, todas as rotas respondem 404.

| Requisição | O quê |
|---|---|
| `GET /api/partner/workspaces/` | os clientes deste parceiro |
| `POST /api/partner/workspaces/` `{name, slug?}` | criar um cliente |
| `GET /api/partner/workspaces/<id>/seats/` | quem do parceiro tem acesso |
| `POST /api/partner/workspaces/<id>/seats/` `{member, role}` | dar acesso a um membro |
| `DELETE /api/partner/workspaces/<id>/seats/<seat>/` | tirar o acesso |

`<id>` é o id público do workspace cliente; `member` é o id de um usuário do
workspace parceiro. Criar um cliente monta o schema dele na mesma requisição e
dá a quem criou o primeiro assento, como dono.

## Assentos

O assento é a **conta do próprio membro dentro do cliente**: um usuário do
schema do cliente, com o e-mail do membro e o papel dele naquele cliente.

- Ele nasce com **o mesmo registro de senha** da conta do membro no workspace
  parceiro. A senha que abre o parceiro abre todos os clientes, e no
  [login central](central.md) uma senha destrava todos.
- Ele recebe uma prova de e-mail derivada da do membro: o membro já comprovou
  a caixa de e-mail no workspace parceiro, e um dono ou administrador deu o
  assento. É a única prova que não é digitada pela pessoa, e ela fica gravada
  com `via = partner_seat`.
- O membro precisa estar ativo, ter senha e ter comprovado o e-mail no
  parceiro antes de receber um assento.
- Um assento ativo por pessoa em cada cliente. Quem já entrou no cliente por
  conta própria fica como está: o parceiro não pode tomar essa conta.

## O assento acompanha o membro

- Uma senha nova (troca ou redefinição) chega a todos os assentos, e as
  sessões deles acabam: a senha antiga deixa de funcionar em todo lugar de uma
  vez.
- Desativar o membro no parceiro revoga todos os assentos.
- Reativar o membro **não** traz os assentos de volta: quem pode dar os
  assentos os dá de novo.

## Revogar

Revogar desativa a conta no cliente e encerra as sessões dela. A linha fica,
com quem revogou e quando. O único dono de um cliente não pode ser revogado:
dê antes um assento de dono a outra pessoa. Dar de novo um assento revogado
traz a mesma conta de volta.

## Escopo e auditoria

- O parceiro é o schema para o qual a requisição foi roteada, nunca um
  parâmetro. Um parceiro só alcança clientes cuja linha aponta para ele.
- Criar um cliente e dar ou revogar um assento vão para a trilha de auditoria
  do cliente (`WorkspaceEvent`), com o e-mail e o schema de quem fez.
- O admin do schema público lista clientes e assentos, somente leitura.

## Dados pessoais

- Os e-mails do assento (`email`, `granted_by_email`, `revoked_by_email`) e o
  `created_by_email` do cliente são cifrados com a chave da plataforma.
  `email` e `created_by_email` têm um índice cego global
  (`APP_PII_INDEX_PEPPER`): um assento ativo por cliente é único em
  `(client, email_index)`, então dois endereços que diferem só em maiúsculas
  são o mesmo assento.
- As listas de assentos e os donos pendentes são ordenados por e-mail em
  Python; o admin encontra um assento pelo endereço exato.
- A trilha de auditoria guarda o e-mail de quem fez, o detalhe e o IP
  cifrados; o `purge_personal_data` esvazia o IP depois de
  `AUDIT_IP_RETENTION_DAYS` (180) e, quando `AUDIT_ACTOR_RETENTION_DAYS` está
  definido, o autor e o detalhe (o índice do autor fica). Ver
  [privacidade](privacy.md).
