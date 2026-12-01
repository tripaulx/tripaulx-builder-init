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
