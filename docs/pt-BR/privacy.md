# Dados pessoais: cifrados em repouso, encontrados por índices cegos

O SDK nunca guarda em claro os dados pessoais de uma pessoa: endereços de
e-mail, nomes, números de documento (CPF e afins), datas de nascimento,
endereços IP, user agents, nomes de dispositivos e o texto livre que as
pessoas digitam. Cada valor é cifrado com uma chave do vault, e os valores que
precisam ser buscados ganham um **índice cego** ao lado. Os clientes da API
veem os mesmos campos, em claro, como antes.

English version: [../privacy.md](../privacy.md). O desenho completo, com cada
decisão, está em [design/pii-encryption.md](design/pii-encryption.md).

## Qual chave protege o quê

| Onde a linha mora | Cifrado com | Indexado com |
|---|---|---|
| Um schema de workspace (usuários, convites, dispositivos, backlog, uso de IA) | a **chave de dados do workspace** no vault | a **pimenta do workspace** no vault |
| O schema público (login central, assentos, trilha de auditoria, usuários do schema público) | a **chave da plataforma**: uma chave do vault no escopo reservado `@platform` | a **pimenta global**, `APP_PII_INDEX_PEPPER` |

- As duas chaves do vault ficam embrulhadas pela `APP_VAULT_MASTER_KEY` (ver
  [vault](vault.md)). Um valor cifrado num workspace nunca abre em outro, nem
  no schema público.
- A pimenta global é a única chave que associa uma pessoa entre workspaces (o
  login central lista todos os workspaces de um endereço). Ela mora no
  ambiente, nunca no banco, e nunca indexa dados de workspace.
- Os dados públicos são cifrados com o vault, não com a
  `APP_FIELD_ENCRYPTION_KEY`: essa chave devolve vazio quando um valor não abre
  (certo para um segredo, errado para um e-mail, que poderia ser salvo de volta
  vazio ou criar uma conta duplicada) e não tem versões para girar. O vault tem
  as duas coisas.
- A `APP_FIELD_ENCRYPTION_KEY` continua protegendo os segredos do SDK
  (sementes de TOTP, chaves de API de provedores); a `APP_FILE_ENCRYPTION_KEY`
  continua protegendo os arquivos.

## O que é guardado, e como

| Dado | Guardado como |
|---|---|
| `email` do usuário | cifrado + `email_index`, único por schema (sem diferenciar maiúsculas) |
| `first_name`, `last_name`, `display_name`, `birth_date` do usuário | cifrados, sem índice |
| `tax_id` do usuário | normalizado (letras e dígitos), cifrado + `tax_id_index`, único por schema |
| E-mail e nome do convite, nome/IP/agente do dispositivo confiável, nome do dispositivo/IPs/agente da sessão, nome da passkey, rótulo do código de recuperação | cifrados (o e-mail do convite é indexado) |
| Id de instalação de um app nativo (sessões, dispositivos confiáveis; sessões, navegadores confiáveis e passes do login central) | só um índice cego (`installation`; escopo do workspace, ou da plataforma nas tabelas centrais): o id em si nunca é guardado |
| Chaves do aparelho e chaves do App Attest dos apps nativos (`AuthSession.device_key`, `AttestedKey`) | chaves públicas em claro (não são segredo; identificam um aparelho só para este servidor); a instalação da chave do App Attest como índice cego. Um desafio de atestação fica no cache com um hash do id de instalação, por minutos |
| Códigos, sessões, navegadores confiáveis, comprovações de e-mail e passes do login central | **só o índice global do e-mail**: o endereço não fica; IPs e agentes cifrados |
| Membro da equipe num passe, autor na auditoria, e-mails dos assentos, quem criou um cliente | cifrado + índice global |
| `detail` e IP da auditoria | cifrados |
| Texto, página, contexto e nome de quem enviou uma solicitação do backlog; endereços externos de aviso | cifrados (endereços indexados, também pelo domínio) |
| Prompts, entrada, saída, resposta bruta, erros e rótulos de autor da IA | cifrados |
| Execuções de agente na fila de tasks no banco (`django_tasks_db_dbtaskresult`) | entrada, contexto e resultado selados com a chave do workspace; linhas terminadas apagadas depois de `AI_TASK_RESULT_RETENTION_HOURS` |
| Chaves de cache (throttles, limites do login central) | um hash do IP ou do índice do e-mail, nunca o valor |
| Chaves do object storage | `<prefixo>/<hex aleatório>.<ext>`: o nome do arquivo não entra na chave |

Ficam em claro de propósito: os nomes de workspace (uma organização, não uma
pessoa; o workspace de um profissional autônomo pode ter um nome próprio, que
é a exceção documentada), o remetente de sistema dos e-mails e a configuração
de IA escrita por admins (descrições e instruções de agentes e skills, notas
de versão).

Cada valor é cifrado para **a sua coluna**: a tabela e a coluna entram no
texto cifrado (formato `tv2`), então um valor copiado por SQL para outra
coluna, tabela ou workspace não abre. Por isso renomear a tabela ou a coluna
de um campo pessoal exige uma migração de dados que decifre e cifre de novo
os valores.

## Como funcionam as buscas

Um índice cego é `HMAC-SHA256(pimenta, finalidade ‖ 0x1F ‖ valor normalizado)`.
O e-mail é normalizado com NFKC, sem espaços nas pontas e com `casefold`, e o
domínio é tomado como o e-mail é entregue a ele (IDNA: caracteres invisíveis
como o hífen suave caem), então o índice ignora maiúsculas; um documento fica
com letras e dígitos, em maiúsculas.

```python
User.objects.get(email="Ana@Example.com")  # compara email_index
User.objects.filter(email__iexact=address)  # idem
User.objects.filter(email__in=[a, b])  # idem, um índice por valor
User.objects.by_email(address)  # o helper explícito
```

- `exact`, `iexact` e `in` num campo pessoal com índice comparam na coluna do
  índice, então `authenticate`, `get_by_natural_key`, a validação de unicidade,
  o `createsuperuser` e o formulário de redefinição de senha continuam
  funcionando.
- Qualquer outro lookup (`icontains`, `startswith`, `gt`...) num campo pessoal
  levanta `FieldError`: falha alto, nunca com um resultado vazio silencioso.
- Ordenar por um campo pessoal no banco ordena textos cifrados: ordene em
  Python depois de ler. As listas do SDK (membros, assentos, seletor de
  pessoas) fazem isso.
- O admin encontra linhas pelo valor **exato** (`PersonalDataAdminMixin`),
  nunca por um pedaço, e nunca ordena colunas pessoais. O histórico guarda
  `"<nome do modelo> #<pk>"` no lugar de `str(obj)`.
- Durante a rotação da pimenta global, as buscas tentam a pimenta atual e as
  anteriores.

## Campos pessoais no seu projeto

```python
from tripaulx.vault.pii.fields import (
    BlindIndexField,
    PersonalEmailField,
    PersonalTextField,
)


class Contact(BaseModel):
    email = PersonalEmailField(index="email_index")
    email_index = BlindIndexField(source="email", purpose="email")
    phone = PersonalTextField(max_length=32, blank=True)
```

- Campos: `PersonalTextField`, `PersonalEmailField`, `PersonalDateField`,
  `PersonalIPField`, `PersonalJSONField` e `BlindIndexField` (calculado no
  save a partir da origem). `scope="platform"` mantém um campo de um modelo só
  do schema público na chave da plataforma, mesmo lido de dentro de um
  workspace.
- `QuerySet.update()` e `bulk_update()` pulam o `save()`: quando mudam um campo
  pessoal, atualize o índice também. `save(update_fields=[...])` que cita uma
  origem precisa citar o índice (`index_update_fields` faz isso).
- Um índice que precisa sobreviver ao valor (uma regra de retenção esvazia o
  valor, o índice fica) usa `BlindIndexField(..., keep_without_source=True)`.
- Colunas novas de índice têm default no banco (`db_default=""`), então a
  versão anterior continua inserindo linhas durante um deploy gradual.
- Uma migração que transforma colunas existentes em campos pessoais vem
  seguida de uma migração de dados:
  `RunPython(encrypt_model("app", "Model"), decrypt_model("app", "Model"))`,
  de `tripaulx.vault.pii.migration_ops` (em lotes, idempotente, reversível).
- Documentos são conferidos pelas funções listadas em `PII_TAX_ID_VALIDATORS`
  (`APP_PII_TAX_ID_VALIDATORS`), por exemplo
  `tripaulx.vault.pii.validators.br_cpf`.
- Nunca registre em log um objeto de usuário, um nome ou o corpo de uma
  requisição: nomes não são pegos por padrão nenhum.

## Dados existentes

Cada app do SDK tem uma migração de dados chamada `encrypt_personal_data`
(`tpsdk_central 0006`, `tpsdk_tenants 0005`, `tpsdk_partners 0003`,
`tpsdk_accounts 0004`, `tpsdk_backlog 0003`, `tpsdk_ai 0003`), e o app
`users` do projeto recebe a `0003_encrypt_personal_data` do template. O
`migrate_schemas` roda todas no schema público e em cada workspace.

- Elas trabalham em lotes de 500 linhas, cada lote na sua transação, e pulam o
  que já está cifrado: uma migração interrompida continua de onde parou, e
  rodar duas vezes não muda nada.
- Duas linhas que dividiriam um índice único (dois usuários de um schema cujos
  e-mails diferem só em maiúsculas, dois assentos ativos de um cliente) param a
  migração **antes** de qualquer escrita, com os ids das linhas (nunca os
  valores). Junte as duas e migre de novo.
- Reversíveis, menos uma parte: os e-mails das tabelas do login central viram
  o índice e o endereço é esvaziado. A volta deixa como está; essas linhas
  expiram de qualquer jeito, e a pessoa comprova o e-mail de novo no próximo
  login.

`manage.py encrypt_personal_data`:

| Opção | O que faz |
|---|---|
| `--pending` (padrão) | cifra o que ainda está em claro, preenche índices que faltam, passa os e-mails do login central para o índice e limpa o histórico antigo do admin, em todos os schemas. O entrypoint do template roda isso depois do `migrate_schemas`, para as linhas que a versão anterior gravou durante um deploy gradual |
| `--check` | conta valores em claro e índices faltando ou desatualizados; falha se houver algum |
| `--reencrypt` | grava de novo cada valor com a versão ativa da chave (depois de `rotate_workspace_key`) |
| `--schema <s>` | só aquele schema (repetível; `public` é o schema público) |

Backups feitos antes da atualização ainda têm valores em claro: deixe que
expirem no prazo abaixo, ou apague-os.

## Rotação

| O quê | Como |
|---|---|
| Chave mestra | `generate_vault_key`, chaves anteriores, `rewrap_workspace_keys` ([vault](vault.md)) |
| Uma chave de workspace, ou a da plataforma | `rotate_workspace_key --schema <s>` (`--schema @platform` para a da plataforma). Valores antigos continuam abrindo com a sua versão; `encrypt_personal_data --reencrypt --schema <s>` regrava todos (para aposentar uma chave vazada; para a da plataforma, `--schema @platform` ou `--schema public`: os dois visitam o schema público) |
| Pimenta global | 1. `generate_pii_pepper`. 2. Mova o valor atual para `APP_PII_PREVIOUS_INDEX_PEPPERS`, coloque o novo em `APP_PII_INDEX_PEPPER` e faça o deploy (as buscas tentam as duas, as escritas usam a nova). 3. Logo em seguida, `reindex_personal_data --global`: todo índice com cópia cifrada é recalculado, e as comprovações de e-mail a partir da conta a que apontam. 4. Códigos, sessões, passes e navegadores confiáveis guardam só o índice: eles expiram. Remova a pimenta anterior depois de `CENTRAL_DEVICE_MAX_AGE` (30 dias) |
| Pimenta de um workspace | o vault mantém entre rotações; `reindex_personal_data --schema <s>` recalcula os índices de um schema |

Perder a `APP_VAULT_MASTER_KEY` perde todos os e-mails, e ninguém entra de
novo: guarde-a, e a pimenta, também fora do servidor (um gerenciador de
senhas). Perder só a pimenta tem conserto: defina uma nova e rode
`reindex_personal_data`. A produção não sobe quando uma pimenta anterior está
malformada ou repete a atual.

## Retenção e expurgo

`manage.py purge_personal_data [--dry-run] [--schema <s>]` aplica as regras
que cada app declara no seu `personal_data.py`. Agende uma vez por dia (o guia
de deploy do template tem a linha de cron); a task
`tripaulx.vault.tasks.purge.purge_personal_data` faz o mesmo.

| Dado | Configuração (`TRIPAULX`) | Padrão | Ação |
|---|---|---|---|
| Sessões e navegadores confiáveis do login central expirados | `CENTRAL_RETENTION_DAYS` | 0 | apagados esse número de dias depois de expirar (o login também apaga) |
| Códigos e passes do login central | — | 1 dia depois de expirar | apagados |
| Dispositivos confiáveis expirados, desligados ou removidos | `TRUSTED_DEVICE_RETENTION_DAYS` | 30 | apagados |
| Sessões revogadas, além da idade máxima ou expiradas por falta de uso | `SESSION_RETENTION_DAYS` | 30 | apagadas (`accounts.auth_sessions`) |
| Convites aceitos, revogados ou expirados | `INVITATION_RETENTION_DAYS` | 90 | apagados |
| Pistas de convite pendente do login central (só o índice global do e-mail) | — | na expiração (somem na hora ao aceitar, revogar ou substituir) | apagadas (`central.invitations`) |
| Endereços externos de aviso nunca confirmados | `BACKLOG_PENDING_NOTICE_RETENTION_DAYS` | 30 | apagados |
| IP de um evento de auditoria | `AUDIT_IP_RETENTION_DAYS` | 180 | esvaziado; o evento fica |
| E-mail do autor e detalhe de um evento de auditoria | `AUDIT_ACTOR_RETENTION_DAYS` | 0 (mantém) | esvaziados; o índice do autor fica, então a trilha continua atribuível a um endereço exato sem mostrá-lo |
| Conteúdo de uso de IA | dias de retenção de IA de cada workspace | — | limpo (`ai_purge_content`) |
| Execuções de agente terminadas na fila de tasks no banco | `AI_TASK_RESULT_RETENTION_HOURS` | 24 | apagadas (o conteúdo estava selado) |

Os IPs são cifrados, não truncados: um endereço truncado perde a utilidade
para investigar abuso e continua sendo dado pessoal pela LGPD. A retenção os
remove quando esse uso acaba.

## Logs

O `tripaulx.core.logs.redaction.RedactSecretsFilter` mascara credenciais,
e-mails (o domínio fica, útil para investigar), CPF/CNPJ (com ou sem
pontuação), endereços IPv4/IPv6 e tokens em pares `chave=valor`, na mensagem
**e** na exceção formatada e na pilha (um erro de SMTP com o destinatário). Um
teste roda os fluxos de login, login central, convite e auditoria e confere
que nenhum e-mail, nome, documento ou token semeado chega aos logs. Erros do
banco só mostram textos cifrados ou índices. O runtime de IA registra uma
falha pela classe e pelos quadros da pilha, nunca pela mensagem, que pode
repetir a entrada ou a resposta.

O log de acesso do gunicorn não passa pelo logging do Django. O entrypoint do
template dá a ele um formato sem o endereço do cliente, o user agent e o
referer, com o caminho mas sem a query string (um link de convite leva um
token): `%(t)s "%(m)s %(U)s" %(s)s %(b)s %(L)s`. Mantenha assim se mudar o
comando.

## Notas de LGPD

- **Minimização:** o login central guarda um índice, não o endereço; chaves de
  cache guardam hashes; nomes de arquivo ficam fora das chaves de objeto.
- **Retenção:** a tabela acima, mais a sua política de backup.
- **Segurança:** criptografia em repouso por workspace, chaves fora do banco,
  rotação sem parada, logs mascarados.
- **Fora do escopo:** um comando "esquecer esta pessoa" que apague um endereço
  em todos os schemas; hoje o workspace remove a conta, e as regras de
  retenção removem o resto.
