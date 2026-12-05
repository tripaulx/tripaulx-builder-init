# Roteamento de workspace: subdomínio, caminho ou os dois

Toda requisição roda dentro do schema de um workspace ou no schema público.
`WORKSPACE_ROUTING` define como a requisição diz qual é.

English version: [../routing.md](../routing.md).

| Modo | Endereço de um workspace | Precisa de |
|---|---|---|
| `subdomain` (padrão) | `https://acme.example.com/` | DNS e certificado curinga |
| `path` | `https://app.example.com/w/<id>/` | um hostname |
| `both` | o domínio próprio quando existe, o caminho nos demais | os dois acima |

```python
TRIPAULX = {
    "BASE_DOMAIN": "example.com",
    "WORKSPACE_ROUTING": "path",  # "subdomain" | "path" | "both"
    "WORKSPACE_PATH_PREFIX": "w",
    "APP_HOST": "app.example.com",  # vazio: BASE_DOMAIN
}
```

Num projeto gerado, são as variáveis de ambiente `APP_WORKSPACE_ROUTING`,
`APP_WORKSPACE_PATH_PREFIX` e `APP_HOST`.

## Modo caminho

- O id do caminho é `Workspace.public_id`, um UUID criado junto com o
  workspace. Ele não mostra o slug e **não é credencial**: a requisição ainda
  precisa de um token emitido por aquele workspace.
- Tudo do workspace fica sob o prefixo: `/w/<id>/api/auth/login/`,
  `/w/<id>/api/workspace/members/` e assim por diante. Caminhos fora do prefixo
  são o schema público (cadastro, consulta de workspace, páginas legais).
- O URLconf do tenant não muda. O middleware o monta sob o prefixo, então
  `reverse()` e `request.build_absolute_uri()` devolvem URLs com o prefixo.
- Id desconhecido, id malformado e workspace inativo recebem o mesmo 404, para
  o endereço não servir de sondagem. Só a forma canônica do UUID (minúsculas,
  com hifens) é aceita.
- Um workspace novo não ganha linha em `Domain`. Quem limita os hostnames é o
  `ALLOWED_HOSTS`; inclua o `APP_HOST` nele quando não estiver sob o
  `BASE_DOMAIN`.

## Os dois modos juntos

Um workspace com domínio responde nele, e todo workspace responde pelo caminho
nos hostnames do schema público. O prefixo **só é lido num hostname público**:
em `acme.example.com`, `/w/<id>/` é um caminho comum da Acme (um 404). Assim o
endereço de um workspace nunca alcança outro.

## Um workspace só, no domínio principal ou num domínio próprio

Um produto com um único workspace (um marketplace, por exemplo) pode servi-lo
no domínio principal, `example.com`, sem subdomínio e sem caminho. O schema
público sempre atende `BASE_DOMAIN` e `www.<BASE_DOMAIN>`; por isso ele vai para
outro host, e `BOOTSTRAP_DOMAINS` dá ao workspace os seus hostnames fixos:

```python
TRIPAULX = {
    "BASE_DOMAIN": "platform.example.com",  # o schema público
    "WORKSPACE_ROUTING": "both",
    "BOOTSTRAP_WORKSPACE": "acme",
    "BOOTSTRAP_DOMAINS": ("example.com", "www.example.com"),  # o primeiro é o principal
}
```

- O `bootstrap_workspace` (que roda no `./start setup` e em todo deploy) aponta
  esses hostnames para o `BOOTSTRAP_WORKSPACE`, no lugar de
  `<slug>.<BASE_DOMAIN>`, e torna o primeiro principal de novo a cada execução.
- É o modo `both` que faz o `workspace_url()` (links de e-mail, login central)
  usar o domínio principal. Outros workspaces, se surgirem depois, continuam em
  `<slug>.<BASE_DOMAIN>` ou no caminho.
- Não precisa de DNS nem certificado curinga: só os hostnames listados e o host
  público. Ponha os hostnames listados em `ALLOWED_HOSTS` quando não estiverem
  sob o `BASE_DOMAIN` (um projeto gerado faz isso a partir de
  `APP_BOOTSTRAP_DOMAINS`).
- Verificações do sistema: `tripaulx.E006` quando um hostname listado também é
  atendido pelo schema público; `tripaulx.W004` quando a configuração não tem
  efeito (sem `BOOTSTRAP_WORKSPACE`, ou modo `subdomain`/`path`).
- O login central não consegue vincular o passe de entrada a um navegador em
  outro hostname (ver `tripaulx.central.services.pass_binding`); o passe
  continua valendo uma vez, como antes.

## Como montar o endereço de um workspace

Não monte hostname à mão. Peça o endereço:

```python
from tripaulx.tenants.services.domains import workspace_url

url = workspace_url(request, workspace)  # sem barra no final
api = f"{url}/api"
```

`GET /api/auth/config/` entrega aos clientes `workspace_routing` e
`workspace_url_template` (com `{subdomain}` ou `{id}` no lugar do endereço). O
cadastro e `GET /api/auth/workspaces/<slug>/` respondem com `workspace_id`,
`workspace_url` e `api_url`.

## O que não muda com o modo

- O token é preso ao schema que o emitiu
  (`tripaulx.accounts.services.tokens`). O token de um workspace é recusado sob
  o caminho de outro antes de qualquer consulta.
- As sondas de saúde e os arquivos estáticos são respondidos antes de qualquer
  busca de workspace.

## O que muda para o navegador

Com subdomínio, cada workspace é uma origem própria, e o navegador separa
cookies e armazenamento de um workspace do outro. Com um hostname só, há uma
única origem para todos. Por isso um front end no modo caminho deve:

- manter o refresh token fora do alcance de scripts (`REFRESH_COOKIE`, veja
  [accounts](accounts.md#refresh-token-em-cookie));
- guardar o access token de um workspace por vez, em memória;
- servir uma Content Security Policy estrita.

O kit web `@tripaulx/sdk-web` faz as duas primeiras, e `tripaulx.core.spa`
serve o front end compilado na própria origem da API com uma política estrita
([front end](frontend.md)).

## Apps nativos

Os apps nativos de iOS/Android ([mobile](mobile.md)) usam os mesmos endereços
seguidos de `/api/native/v1/`. Nada do roteamento muda para eles:

| O quê | Endereço |
|---|---|
| Entrar num workspace, renovar, sair, sessões, resgatar um passe do login central | `<workspace>/api/native/v1/auth/...`: `https://acme.example.com/api/native/v1/auth/` por subdomínio, `https://app.example.com/w/<id>/api/native/v1/auth/` por caminho, qualquer um dos dois no modo `both` |
| Login central | `https://<host do app>/api/native/v1/central/...` (um hostname do schema público) |
| Equipe da plataforma | `https://<host do app>/api/native/v1/auth/...` |
| Toda outra API (`/api/auth/me/`, `/api/v1/...`) | `<workspace>/api/...`, com o access token, como na web |

O app nunca monta o endereço de um workspace: ele usa o `url` de um workspace
no login central, o `enter_url` de um passe, o `workspace_url` de uma busca ou
o `workspace_url_template` de `GET /api/auth/config/`, e o guarda junto com a
sessão. Os links `next` da paginação já trazem `/w/<id>/` no modo caminho.

As rotas nativas não usam cookies e guardam os tokens de uma sessão cada, então
a origem única do modo caminho (acima) não é problema para elas; os tokens
continuam presos ao schema que os emitiu.
