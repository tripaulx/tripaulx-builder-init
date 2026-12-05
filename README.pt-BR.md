<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/hero-pt-dark.svg">
  <img alt="tripaulx builder init: a base de todo projeto tripaulx-builders" src="docs/assets/readme/hero-pt-light.svg" width="100%">
</picture>

<p align="center">
  <a href="README.md">English</a> ·
  <a href="#início-rápido">Início rápido</a> ·
  <a href="#plugin-do-claude-code">Plugin do Claude Code</a> ·
  <a href="#como-as-partes-se-encaixam">Como funciona</a> ·
  <a href="#roadmap">Roadmap</a> ·
  <a href="CONTRIBUTING.md">Contribuir</a>
</p>

O **tripaulx-builder-init** é a base open source de onde nasce todo projeto
tripaulx-builders. Ele tem duas partes:

- **[`sdk/`](sdk)** é o **tripaulx-sdk**, um pacote Python com apps Django reutilizáveis;
- **[`template/`](template)** é um **template [Copier](https://copier.readthedocs.io)** que cria um projeto novo já ligado ao SDK.

Cada **workspace** tem seu próprio schema PostgreSQL e é servido por subdomínio
(`<slug>.<seu-dominio>`), por caminho num só hostname (`app.<seu-dominio>/w/<id>/`) ou
pelos dois. Os projetos são só backend (API DRF e admin do Django) e fazem deploy no
CapRover. As exceções são a página do backlog, entregue como web components que
qualquer front-end monta, e **[`clients/web`](clients/web)**, um kit TypeScript
headless (`@tripaulx/sdk-web`) para o lado do navegador do login central e das
sessões de workspace.

> [!NOTE]
> As versões são publicadas no [PyPI](https://pypi.org/project/tripaulx-sdk/)
> (`uv add "tripaulx-sdk[storage,ai]"`) e marcadas com tag neste repositório; o que
> cada uma traz está no [changelog](CHANGELOG.md). Todos os apps abaixo estão
> implementados, testados (Python 3.12/3.13 × Django 6.0/6.1 × PostgreSQL 16/17) e
> traduzidos para pt-BR. O template faz deploy no CapRover.

## Início rápido

Requisitos: [uv](https://docs.astral.sh/uv/) e PostgreSQL 16+.

```bash
uvx copier copy --trust gh:tripaulx/tripaulx-builder-init meu-projeto
cd meu-projeto
./start            # .env.local, banco, migrations, primeiro workspace e seu
                   # dono (nome completo, e-mail, senha duas vezes), depois :8000
```

Depois abra `http://main.meu-projeto.localhost:8000/admin/`. Qualquer nome
`*.localhost` aponta para a sua máquina, então todo workspace funciona localmente sem
editar o arquivo hosts.

- Sem `--vcs-ref`, o `copier copy` usa a **última tag do git**, então o projeto gerado
  acompanha a última versão publicada do SDK. Passe `--vcs-ref v0.x.y` para fixar
  outra.
- Por padrão os workspaces são servidos por subdomínio. Para servi-los por caminho
  num só hostname, ou dos dois jeitos, defina `APP_WORKSPACE_ROUTING` (`subdomain`,
  `path` ou `both`), `APP_HOST` e `APP_WORKSPACE_PATH_PREFIX` no `.env.local` (ver
  [routing](docs/pt-BR/routing.md)). O modo por caminho dispensa DNS e certificado
  wildcard.

## Plugin do Claude Code

Instale o plugin **tripaulx-builder** e deixe o Claude criar ou atualizar projetos para você:

```bash
claude plugin marketplace add tripaulx/tripaulx-builder-init
claude plugin install tripaulx-builder@tripaulx
```

Dentro do Claude Code também dá para usar `/plugin marketplace add tripaulx/tripaulx-builder-init`
e depois `/plugin install tripaulx-builder@tripaulx`.

| Skill | O que faz |
|---|---|
| `/tripaulx-builder:new-project [nome]` | Confere os pré-requisitos, pergunta as respostas, roda o template Copier, prepara banco e chaves, roda os testes e explica os próximos passos. |
| `/tripaulx-builder:update-project [tag]` | `copier update` + `uv lock --upgrade-package tripaulx-sdk`, migrations e testes, com um resumo do que mudou. |

O Claude também as usa sozinho quando você pede, por exemplo, "crie um projeto tripaulx
novo chamado Acme".

## Como as partes se encaixam

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/architecture-pt-dark.svg">
  <img alt="O repositório tem o SDK e o template; copier copy cria o seu projeto; ./deploy prod publica no CapRover" src="docs/assets/readme/architecture-pt-light.svg" width="100%">
</picture>

- **O que todo projeto compartilha fica no SDK.** Uma correção ali chega a todos os projetos com `uv lock --upgrade-package tripaulx-sdk`.
- **O que é de cada projeto vem do template.** Isso inclui settings, o modelo `User`, scripts e CI. As melhorias do template chegam com `copier update`.
- **A regra de negócio fica só nos apps do seu projeto.** Ninguém faz fork do SDK. Os projetos o estendem pelo dict `TRIPAULX` das settings, por registros, signals e templates sobrescrevíveis.

## Como uma requisição encontra seu workspace

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/request-flow-pt-dark.svg">
  <img alt="acme.example.com passa pelo Cloudflare, pelo CapRover e pelo middleware de tenant, que aponta o search_path do PostgreSQL para o schema acme" src="docs/assets/readme/request-flow-pt-light.svg" width="100%">
</picture>

1. O **subdomínio é o slug do workspace**. Um registro DNS wildcard e um certificado Cloudflare Origin CA cobrem `*.example.com`, então um workspace novo não exige mudança de DNS nem de certificado.
2. O nginx do CapRover atende `server_name *.example.com` e repassa ao container.
3. O `tripaulx.core.middleware.TenantMiddleware` responde `/healthz` e `/readyz` **antes** de buscar o tenant. As probes do container usam hosts internos, que nunca casariam com um workspace.
4. O django-tenants associa o host a um `Domain` e aponta o `search_path` para o schema daquele workspace. A partir daí toda consulta fica isolada. **Host desconhecido recebe 404**, nunca o site público.

A figura mostra o modo padrão, `subdomain`. Com `WORKSPACE_ROUTING = "path"` todo
workspace fica em `https://app.example.com/w/<id>/`, num só hostname, então não há
registro DNS nem certificado wildcard para manter; `both` serve o workspace no próprio
domínio quando ele tem um e por caminho nos demais casos. O id no caminho é um UUID
opaco, nunca o slug, e o mesmo 404 responde a id desconhecido, malformado ou de
workspace inativo. Ver [routing](docs/pt-BR/routing.md).

## O que há dentro do SDK

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/sdk-apps-pt-dark.svg">
  <img alt="Os apps do SDK: core, tenants, accounts, settings, mail, storage, ai, legal, backlog, central, partners e vault, com seu status" src="docs/assets/readme/sdk-apps-pt-light.svg" width="100%">
</picture>

| App | Label Django | Pronto | Responsabilidade |
|---|---|---|---|
| `tripaulx.core` | `tpsdk_core` | ✅ | `BaseModel` (UUID, datas de auditoria, exclusão lógica), middleware de tenant, mascaramento de logs, helpers de teste |
| `tripaulx.tenants` | `tpsdk_tenants` | ✅ | `Workspace` e `Domain`, regras de slug com nomes reservados, roteamento por subdomínio, caminho ou os dois, consulta de workspace por slug, trilha de auditoria de cada workspace, `bootstrap_workspace` |
| `tripaulx.accounts` | `tpsdk_accounts` | ✅ | Cadastro que cria o workspace, cadastro de conta dentro do workspace com perfis, 2FA (obrigatório por padrão), TOTP, passkeys, códigos de recuperação, dispositivos confiáveis, membros e convites, JWT preso ao schema |
| `tripaulx.settings` | n/a | ✅ | Listas de apps, middleware, logging, hosts e carga do `.env` para as suas settings |
| `tripaulx.mail` | `tpsdk_mail` | ✅ | Backend Mailgun com chave cifrada, templates de e-mail sobrescrevíveis, preview no navegador e envio de teste |
| `tripaulx.storage` | `tpsdk_storage` | ✅ | Storage compatível com S3, cifra envelope AES-GCM, chaves por workspace |
| `tripaulx.ai` | `tpsdk_ai` | ✅ | OpenAI e Anthropic, agentes, skills, custos e teto diário |
| `tripaulx.legal` | `tpsdk_legal` | ✅ | Documentos de governança, termos e privacidade, Markdown sanitizado |
| `tripaulx.backlog` | `tpsdk_backlog` | ✅ | Solicitações enviadas de qualquer tela com recorte cifrado, timeline para os administradores, e-mails só de sinal, web components para a página |
| `tripaulx.central` | `tpsdk_central` | ✅ | Um login para quem está em vários workspaces e a troca entre eles: código por e-mail, workspaces em que o e-mail foi comprovado, passe de entrada de uso único resgatado pelo próprio workspace, navegadores confiáveis, entrada auditada da equipe da plataforma; passkey no login central a partir do 0.8 |
| `tripaulx.partners` | `tpsdk_partners` | ✅ | Um workspace que cria e opera workspaces de clientes, com assentos pessoais que usam a senha do membro e o acompanham |
| `tripaulx.vault` | `tpsdk_vault` | ✅ | Uma chave de dados e uma pimenta de busca por workspace, embrulhadas por uma chave mestra; campo cifrado e índice cego; rotação |
| `tripaulx.site` | `tpsdk_site` | ✅ | O site público: ilhas React compiladas pelo Vite (o código-fonte nunca é publicado), metatags, JSON-LD, robots.txt, sitemaps, llms.txt, toda página em Markdown para agentes de IA, porta de pré-lançamento e os 301 do site antigo |

## Contas e verificação em duas etapas

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/auth-flow-pt-dark.svg">
  <img alt="O cadastro cria o workspace, o e-mail é verificado, todo login pede uma segunda etapa e o token só vale no próprio workspace" src="docs/assets/readme/auth-flow-pt-light.svg" width="100%">
</picture>

- **O cadastro cria o workspace:** o schema, o endereço e o dono.
- **A verificação em duas etapas vale para todos por padrão.** `MFA_POLICY` pode limitá-la a staff, owners e admins (`privileged`) ou torná-la opcional. A segunda etapa usa o aplicativo autenticador (TOTP) quando o usuário o ativou; senão, um código de 6 dígitos por e-mail. Os códigos de recuperação são a reserva.
- **Um workspace também pode ser um produto de consumidor inteiro.** Com `REGISTRATION_ENABLED`, os visitantes criam a própria conta dentro do workspace (`POST /api/auth/register/`), escolhendo um dos **perfis** que você declara (por exemplo comprador, proprietário, corretor), cada um com seus campos obrigatórios. Vender o mesmo produto como white-label passa a ser só mais um workspace.
- **Passkeys** (WebAuthn) entram sem senha. O modo *somente passkey* desliga o login por senha enquanto houver ao menos uma passkey.
- **Os tokens ficam presos ao schema do workspace.** Um token emitido para `acme` é recusado por qualquer outro workspace.
- **O cliente lê `GET /api/auth/config/` primeiro:** quais fluxos estão ligados, os perfis, a política de 2FA e se o e-mail está sendo entregue.
- **Sessões que você vê e encerra.** Todo login, na web ou num app, é uma sessão com rotação do refresh token e detecção de reuso; tirar um dispositivo derruba o access token dele na hora, e trocar a senha tira os outros dispositivos.
- **Apps nativos de iOS/Android** têm rotas próprias (`/api/native/v1/`, desligadas por padrão): sem cookies, navegadores recusados, um id de instalação em toda requisição, tokens no corpo JSON e um schema OpenAPI para gerar código. Extras opcionais: universal links e app links (arquivos `.well-known` em todo host), passkeys dentro dos apps, versão mínima do app (`426 client_update_required`), sessões presas a uma chave do dispositivo no Secure Enclave ou no Android Keystore e verificação App Attest / Play Integrity no login. Ver [mobile](docs/pt-BR/mobile.md).

As dependências acompanham os últimos patches de segurança: o SDK exige Django 6.0.10+ ou
6.1.3+ e django-tenants 4, e recusa versões mais antigas já na instalação.

## Vários workspaces, uma pessoa

- **Login central e troca de workspace** (`tripaulx.central`). Um código por e-mail lista todo workspace em que a pessoa comprovou aquele endereço; cada um é destravado com a senha da conta que ela tem nele, e entrar gera um passe de uso único que o próprio workspace resgata antes de emitir os seus tokens. A partir do 0.8 uma passkey também entra pelo login central. Funciona em todos os modos de roteamento. Ver [central](docs/pt-BR/central.md).
- **Kit web** (`clients/web`, `@tripaulx/sdk-web`). A metade de navegador do login central: uma máquina de estados para e-mail, código, workspace, destravamento (senha ou passkey) e segundo fator, sessões de workspace com o access token em memória e o refresh token num cookie HttpOnly, refresh único para chamadas simultâneas e hooks de React 19. O SDK serve o front end compilado ao lado da API com uma CSP estrita (`tripaulx.core.spa`). Ver [front end](docs/pt-BR/frontend.md).
- **Site público para buscadores e agentes de IA** (`tripaulx.site`). Templates Django com ilhas React, TypeScript e Tailwind compiladas pelo Vite a partir de `static_src/`, sem nunca publicar o código-fonte nem os source maps; `{% seo_head %}` e JSON-LD a partir dos fatos públicos do negócio; robots.txt que libera a busca por IA e bloqueia os robôs de treino; sitemaps com datas reais e hreflang; llms.txt e llms-full.txt; toda página pública em Markdown com `Accept: text/markdown` ou `.md`; a CSP nativa do Django com nonces; porta de pré-lançamento; e um mapa de 301 por workspace para o site antigo, carregado de um CSV. Ver [site](docs/pt-BR/site.md).
- **Parceiros e assentos** (`tripaulx.partners`). `manage.py make_partner --schema <slug>` deixa um workspace criar e operar workspaces de clientes; a equipe da plataforma cria um parceiro novo e convida o dono em um passo com `manage.py create_partner` ou `api/platform/partners/`. Seus membros recebem um **assento** pessoal em cada cliente, que usa a mesma senha e os acompanha: trocar a senha atualiza todos os assentos, desativar o membro revoga todos. Ver [partners](docs/pt-BR/partners.md).
- **Trilha de auditoria.** Criar um workspace ou um cliente, conceder e revogar assentos e as entradas da equipe da plataforma ficam registrados, só por acréscimo, com quem fez.
- **Um cofre por workspace** (`tripaulx.vault`). Cada workspace tem sua chave de dados e sua pimenta de busca, embrulhadas pela `VAULT_MASTER_KEY` (obrigatória em produção desde o 0.7). Um valor cifrado num workspace nunca abre em outro; as chaves giram sem perder os valores antigos. Ver [vault](docs/pt-BR/vault.md).
- **Dados pessoais cifrados em repouso** (`tripaulx.vault.pii`). E-mails, nomes, documentos, datas de nascimento, IPs, user agents e textos digitados ficam cifrados (com a chave do workspace, ou uma chave da plataforma no schema público) e são encontrados por índices cegos; o login central guarda só um índice global do endereço. Os formatos da API não mudam. Regras de retenção e o `purge_personal_data` removem o que não é mais necessário, e a redação dos logs os mantém fora deles. Ver [privacidade](docs/pt-BR/privacy.md).

## Documentação

| Guia | Português | English |
|---|---|---|
| Contas, 2FA e passkeys | [contas](docs/pt-BR/accounts.md) | [accounts](docs/accounts.md) |
| Storage cifrado | [storage](docs/pt-BR/storage.md) | [storage](docs/storage.md) |
| Provedores de IA e agentes | [ia](docs/pt-BR/ai.md) | [ai](docs/ai.md) |
| Legal e governança | [legal](docs/pt-BR/legal.md) | [legal](docs/legal.md) |
| Backlog de solicitações | [backlog](docs/pt-BR/backlog.md) | [backlog](docs/backlog.md) |
| Roteamento de workspace (subdomínio, caminho ou os dois) | [routing](docs/pt-BR/routing.md) | [routing](docs/routing.md) |
| Login central e troca de workspace | [central](docs/pt-BR/central.md) | [central](docs/central.md) |
| Front end de navegador e o kit web | [front end](docs/pt-BR/frontend.md) | [frontend](docs/frontend.md) |
| Site público: SEO, agentes de IA, lançamento, URLs antigas | [site](docs/pt-BR/site.md) | [site](docs/site.md) |
| Apps nativos de iOS/Android | [mobile](docs/pt-BR/mobile.md) | [mobile](docs/mobile.md) |
| Parceiros, workspaces de clientes e assentos | [partners](docs/pt-BR/partners.md) | [partners](docs/partners.md) |
| Vault: uma chave por workspace | [vault](docs/pt-BR/vault.md) | [vault](docs/vault.md) |
| Dados pessoais: criptografia, índices, retenção | [privacidade](docs/pt-BR/privacy.md) | [privacy](docs/privacy.md) |
| Deploy no CapRover | [deploy](docs/pt-BR/deployment.md) | [deployment](docs/deployment.md) |

## Roadmap

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/roadmap-pt-dark.svg">
  <img alt="Roadmap: versões 0.1 a 0.8 prontas, a última com passkey no login central" src="docs/assets/readme/roadmap-pt-light.svg" width="100%">
</picture>

## Desenvolver este repositório

```bash
uv sync
cd sdk && uv run pytest              # testes do SDK (precisa de PostgreSQL local)
cd .. && scripts/render_example.sh   # renderiza template/ em example/ (ignorado pelo git)
cd example && ./start setup && ./start test
cd ../clients/web && npm ci && npm run check   # kit web: typecheck + testes
```

Os diagramas acima são gerados no design system da tripaulx. Para mudar um deles, edite
o texto em `scripts/readme_art/copy/*.toml` ou o desenho em
`scripts/readme_art/diagrams/` e rode:

```bash
uv run --group docs python -m scripts.readme_art
```

Os padrões de código estão em [`CLAUDE.md`](CLAUDE.md). O guia de contribuição está em
[`CONTRIBUTING.md`](CONTRIBUTING.md).

## Mantenedor

Criado e mantido por **Flavio Almeida Paulino**
([f1@tripaulx.com](mailto:f1@tripaulx.com?subject=%5Btripaulx-builder-init%5D)).

## Licença

Código: [MIT](LICENSE). Os diagramas embutem a fonte [Inter](https://rsms.me/inter/),
sob a [SIL Open Font License](scripts/readme_art/fonts/OFL.txt). O nome e o logotipo
tripaulx são marcas da Tripaulx e não estão cobertos pela licença MIT.

<br>
<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/readme/logo-dark.svg">
    <img alt="tripaulx" src="docs/assets/readme/logo-light.svg" height="28">
  </picture>
</p>
