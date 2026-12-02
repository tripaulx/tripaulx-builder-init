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
