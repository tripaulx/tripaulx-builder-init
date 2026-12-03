# Desenho: dados pessoais cifrados em repouso

English version: [../../design/pii-encryption.md](../../design/pii-encryption.md).

Status: etapas A, B e C implementadas (sem release). Escopo: `tripaulx-sdk`
(`sdk/src/tripaulx`), o template e o projeto de exemplo. Objetivo: **o SDK não
guarda em claro nenhum dado pessoal de uma pessoa**. As buscas passam por
índices cegos, e os clientes continuam recebendo os valores em claro, nos
mesmos formatos da API.

Dado pessoal aqui é: endereços de e-mail, nomes, números de documento,
datas de nascimento, endereços IP, user agents, nomes de dispositivos e texto
livre digitado por uma pessoa (que pode conter qualquer um dos anteriores).

## 1. Decisões

| # | Decisão |
|---|---|
| D1 | Um pacote novo, `tripaulx.vault.pii`, guarda as primitivas: normalização, índices, campos de modelo, lookups, um mixin de admin. A lógica que percorre tabelas (backfill, reindexação, expurgo) fica em `tripaulx.vault.services.personal_data`. Nada novo fora do vault guarda código de criptografia. |
| D2 | **Schemas de workspace** cifram com a chave de dados do workspace no vault e indexam com a pimenta do workspace (as duas já existem). |
| D3 | **Schema público** cifra com uma chave do vault de um escopo reservado `@platform` (uma linha de `WorkspaceKey`, embrulhada pela `VAULT_MASTER_KEY`). `@` nunca é válido num nome de schema, então não colide. Não a `FIELD_ENCRYPTION_KEY`: o `decrypt` dela devolve `""` quando falha (certo para segredos, errado para um e-mail: um valor apagado pode ser salvo de volta ou criar uma conta duplicada), ela não tem versões nem dado associado. O vault traz versões, rotação, reembrulho e um formato de texto cifrado (`tv1`, e `tv2` quando preso a uma coluna). |
| D4 | **Schema público** indexa com uma **pimenta global** do ambiente, `APP_PII_INDEX_PEPPER` (32 bytes aleatórios, base64 url-safe), mais `APP_PII_PREVIOUS_INDEX_PEPPERS` para a rotação. É a única chave que associa uma pessoa entre workspaces. Nunca é a pimenta de um workspace, e uma pimenta de workspace nunca indexa dado público. No ambiente e não numa linha do vault: o login central a lê em toda requisição (sem leitura no banco), e ela gira independente da chave mestra. |
| D5 | Os campos de modelo mantêm os nomes. `PersonalTextField(index="email_index")` cifra ao salvar, decifra ao ler e **reescreve os lookups `exact`, `iexact` e `in` numa comparação na coluna do índice**. Assim `get_by_natural_key`, `ModelBackend`, `validate_unique`, `createsuperuser` e `PasswordResetForm` continuam funcionando sem mudança. Qualquer outro lookup (`icontains`, `startswith`, ...) levanta `FieldError`: falha alto, nunca com resultado vazio silencioso. |
| D6 | `email` mantém `unique=True` (exigido pelo `auth.E003` para `USERNAME_FIELD` com o backend padrão). A restrição na coluna cifrada é redundante. A garantia real é uma `UniqueConstraint` parcial em `email_index`. Nenhuma configuração muda nos projetos existentes. |
| D7 | Dado só necessário para associar é guardado **só como índice**: o login central nunca precisa do endereço em claro depois que o código foi enviado. Dado mostrado a alguém (listas de assentos, autor na auditoria, lista de dispositivos) é guardado como **cópia cifrada + índice** (ou só cifrado, quando ninguém busca). |
| D8 | IPs e user agents são **cifrados** (não truncados) e limitados por **retenção**. Um IP truncado perde o valor para investigar abuso e continua sendo dado pessoal pela LGPD. Criptografia mais uma retenção curta mantém o valor enquanto ele serve, depois o remove. |
| D9 | Convites ficam no **escopo do workspace** (chave e pimenta do workspace), mesmo quando a plataforma cria convites de dono. Toda leitura acontece dentro de `schema_context`, e o diretório central lista só contas comprovadas, nunca convites. Um índice global pode ser acrescentado depois sem mudar dados. |
| D10 | Ordenar por um campo pessoal acontece em Python depois de decifrar. Buscas do admin por um campo pessoal são exatas, pelo índice (`PersonalDataAdminMixin`). |
| D11 | Os valores guardados não mudam de forma. O e-mail mantém o resultado do `normalize_email` do Django (parte local como digitada, domínio em minúsculas). Só o índice usa a normalização estrita do §4. Uma migração cifra os bytes existentes como estão. |
| D12 | Uma coluna que vira só índice é **esvaziada, não removida**. Remover um campo exige confirmação explícita (CLAUDE.md) e fica proposto para o próximo minor. |
| D13 | Nenhum release entre as etapas A, B e C. A C traz as migrações de dados sem as quais projetos existentes teriam usuários sem índice. |

## 2. Hierarquia de chaves

| Chave | Mora em | Protege | Rotação |
|---|---|---|---|
| `VAULT_MASTER_KEY` | ambiente | embrulha toda linha de `WorkspaceKey`, `@platform` inclusive | `rewrap_workspace_keys` (existe) |
| Chave de dados do workspace (versionada) | `public.tpsdk_vault_workspacekey`, embrulhada | dados pessoais naquele schema de workspace | `rotate_workspace_key --schema <s>` (existe) |
| Pimenta do workspace | mesma linha | índices cegos naquele schema | mantida entre rotações (regra do vault) |
| Chave de dados da plataforma `@platform` (versionada) | mesma tabela, `workspace_schema="@platform"` | dados pessoais em tabelas públicas (usuários do schema público inclusive) | `rotate_workspace_key --schema @platform` |
| Pimenta global de índice | ambiente `APP_PII_INDEX_PEPPER` (+ anteriores) | índices em tabelas públicas | procedimento do §9 |
| `FIELD_ENCRYPTION_KEY` (Fernet) | ambiente | só segredos (chave do Mailgun, chaves de IA, TOTP). Sem mudança. | — |
| `FILE_ENCRYPTION_KEY` | ambiente | arquivos guardados. Sem mudança. | — |

Resolução do escopo (`tripaulx.vault.pii.scope`):

| Opção do campo | Conexão num schema de workspace | Conexão no `public` |
|---|---|---|
| `scope="auto"` (padrão; modelos nas duas listas, ex. `User`) | chave + pimenta do workspace | chave `@platform` + pimenta global |
| `scope="platform"` (modelos só públicos) | chave `@platform` + pimenta global (também quando lido de dentro de um workspace, ex. `EntryPass` resgatado lá) | idem |

## 3. Primitivas (`tripaulx.vault.pii`)

| Módulo | Conteúdo |
|---|---|
| `normalize.py` | `normalize_email`, `email_domain`, `normalize_name`, `normalize_tax_id` (o único conjunto de regras; `central.services.emails.normalize_email` delega para cá) |
| `peppers.py` | `generate_pepper`, `validate_index_pepper` (settings de produção), `current()`, `candidates()`; reserva de desenvolvimento derivada da `SECRET_KEY`, como o vault faz |
| `scope.py` | `PLATFORM = "@platform"`, `resolve(scope, connection)` |
| `index.py` | `index(value, purpose, scope)` → `HMAC-SHA256(pimenta, finalidade ‖ 0x1F ‖ normalizado)` em hex (64), `""` quando vazio; `candidates(...)` devolve as pimentas atual e anteriores para as buscas |
| `crypto.py` | `encrypt(value, scope, context=)` / `decrypt(value, scope, context=)`: a cifra do vault com o escopo resolvido pela conexão, presa ao `context` (`"<tabela>|<coluna>"`, formato `tv2`); um valor que não é texto cifrado volta como está, um `tv1` levanta erro |
| `fields/` (pacote, importado como `tripaulx.vault.pii.fields`, o caminho que as migrações usam) | `base.py`: `PersonalTextField(index=, scope=, normalize=)` e `PersonalEmailField` (validador e campo de formulário de e-mail, `max_length=254`). `typed.py`: `PersonalDateField` (texto ISO, `date` do Python), `PersonalJSONField` (JSON → texto cifrado). `blind.py`: `BlindIndexField(source=, purpose=, scope=)` (`CharField(64)`, `editable=False`, calculado no `pre_save` a partir da origem, então a ordem dos campos não importa) e `index_update_fields(model, update_fields)` |
| `lookups.py` | `IndexedExact`, `IndexedIExact`, `IndexedIn` (compilam para `<alias>.<coluna_índice> IN (%s, ...)` sobre `candidates()`, índice calculado no `as_sql` com o schema da conexão, então um queryset preguiçoso avaliado em outro schema continua certo), `IsClear` (`__is_clear=True` → `<> '' AND !~ '<formato tv2>'`, para o backfill). `PersonalTextField.get_lookup` os devolve (sem registro no `apps.py`) |
| `validators.py` | validadores de documento carregados de `PII_TAX_ID_VALIDATORS`; traz um validador opcional de dígito verificador `br_cpf`, desligado por padrão |
| `admin.py` | `PersonalDataAdminMixin`: `pii_search = {"email": "email"}` (caminho da consulta → finalidade; uma finalidade `email*` pula termos sem `@`) → busca exata pelo índice; `sortable_by` sem colunas pessoais; `LogEntry.object_repr` gravado como `"<nome do modelo> #<pk>"` |
| `migration_ops/` | `encrypt_model(app, model)` / `decrypt_model(...)`, `index_only_model`, `strip_ip_masks` para `RunPython`; percorredores de linhas (§8) |

Ler um valor que **não** é texto cifrado devolve o valor como está (um valor
legado em claro), então migrações e um deploy gradual nunca quebram. Gravar
sempre cifra. `encrypt_personal_data --check` relata os valores que ainda
estão em claro.

Detalhes fixados ao implementar a etapa A:

- `exact`/`iexact` com `""` comparam a própria coluna (um valor vazio nunca é
  cifrado nem indexado). Um campo pessoal sem `index=` aceita só isso e
  `isnull`; qualquer outro valor levanta `FieldError`.
- `save(update_fields=[...])` que cita uma origem precisa citar o índice
  também: `AbstractTripaulxUser.save()` acrescenta via `index_update_fields`.
- `PersonalTextField(normalize="tax_id")` guarda a forma normalizada (letras e
  dígitos). Isso só vale para o novo `tax_id`; os e-mails seguem o D11.
- Os perfis de cadastro (`accounts/services/profiles.py`) recusam gravar
  `email_index`/`tax_id_index`, e recusam um valor de campo indexado que outra
  conta do schema já tem.
- `encrypt_model` varre toda linha de um modelo com índice único antes de
  gravar qualquer coisa (`check_unique`), então um conflito para antes de
  qualquer mudança.

Detalhes fixados ao implementar a etapa B:

- Colunas só de índice (`CentralCode`, `CentralSession`, `CentralDevice`,
  `EmailProof`, `EntryPass`) ganham um `email_index` `CharField(64)` simples,
  gravado pelos serviços (`central.services.emails.email_index`), não um
  `BlindIndexField` (que o recalcularia da origem esvaziada). A coluna antiga
  `email` fica, `blank=True`, não é mais gravada nem indexada (D12).
- A sessão central guarda só o índice, então `directory`, `sessions`,
  `devices.trust` e `limits` recebem o índice. Os e-mails das contas são
  decifrados no seu workspace e comparados com `emails.matches(index, email)`
  (toda pimenta viva). As linhas de comprovação são encontradas só pelo índice
  atual da sessão: uma rotação da pimenta global precisa de
  `reindex_personal_data --global` logo depois do deploy (etapa C), senão os
  workspaces comprovados somem da lista até uma nova comprovação ser gravada.
- `PersonalIPField` (`fields/network.py`) substitui o
  `GenericIPAddressField`: valor em claro validado e normalizado, `NULL`
  quando vazio. O `AlterField` converte com `inet::text`, que acrescenta
  `/32`; cada migração roda `migration_ops.strip_ip_masks`, e a leitura tira a
  máscara de qualquer jeito.
- `vault/pii/network.py` tem `clean_ip`, `client_ip` (usado pela auditoria,
  pelo login central e pelos dispositivos confiáveis; um `X-Forwarded-For`
  forjado não dá endereço) e `ip_key`. `core/throttling.py` sobrescreve o
  `get_ident` do DRF com ele.
- `PersonalDataAdminMixin.pii_index_search` (coluna de índice -> finalidade,
  escopo) busca em tabelas só de índice pelo endereço exato.
- Os índices únicos novos são parciais (`<> ''`), então linhas ainda não
  indexadas antes do backfill nunca colidem: `PartnerSeat (client,
  email_index)` enquanto ativo, `NoticeEmail (email_index)`. O
  `Invitation.email_index` é coberto pelo índice composto
  `(email_index, accepted_at)`.
- `WorkspaceEvent.detail` é `PersonalJSONField`: consultas `detail__chave`
  levantam `FieldError`; leia em Python.
- Os serializers declaram `context`/`raw_response` (`JSONField`), o
  `ip_address` do dispositivo confiável (`IPAddressField`), seu nome e agente,
  o `name` da passkey e o `email` do convite, então os tipos da API não mudam.
- A API de eventos de IA tira `error_message` dos campos de busca; o admin
  tira `user_label`. O admin do backlog busca só por `=number`.
- Chaves do storage: `<prefixo>/<uuid4 hex>.<ext>` (decidido: "levar tudo").
- A redação de logs fica em `core/logs/patterns.py` (credenciais, pessoais) e
  `redaction.py` (filtro, exceção e pilha). `tests/pii_helpers.py` lê as
  linhas como guardadas, para os testes de cada app.

Detalhes fixados ao implementar a etapa C:

- `migration_ops` é um pacote (`rows`, `unique`, `index_only`, `reverse`,
  `masks`); o caminho de import e os nomes não mudam. `index_only_model` copia
  um e-mail em claro para o seu índice global (`index(value, "email",
  "platform")`, o mesmo que `central.services.emails.email_index`) e o
  esvazia; a volta não faz nada (irreversível, documentado).
- As migrações de dados são `atomic = False`; `encrypt_rows` grava cada lote
  na sua transação, então uma tabela grande nunca segura uma transação só e
  uma migração interrompida continua de onde parou. Elas dependem de
  `tpsdk_vault.0001`.
- `check_unique` cobre toda restrição única que contém um índice cego,
  inclusive as de várias colunas e condicionais (`PartnerSeat (client,
  email_index)` enquanto ativo): a condição é aplicada sem os termos sobre
  colunas de índice, e um índice calculado vazio é pulado.
- `vault/services/personal_data/` tem `specs` (`IndexOnly`, `Purge`,
  `Reindex`, `delete_rows`, `clear_fields`), `registry` (modelos encontrados
  pelos campos; regras do `personal_data.py` de cada app: `INDEX_ONLY`,
  `PURGES`, `REINDEX`), `schemas`, `admin_log`, `backfill`, `reindex`,
  `purge`. Os comandos são laços finos sobre `plan()` (o público primeiro,
  depois cada workspace).
- `encrypt_personal_data --pending` também limpa as linhas antigas do
  `django_admin_log` de modelos com dados pessoais (`object_repr` →
  `"<nome do modelo> #<object_id>"`, um `UPDATE` por content type). O `--check`
  conta valores em claro, índices faltando e desatualizados (uma varredura que
  decifra tudo) e falha quando sobra algum.
- `reindex_personal_data` recalcula todo `BlindIndexField` de um schema; o
  login central acrescenta `reindex_proofs` (a partir da conta para a qual
  cada comprovação aponta, decifrada no seu workspace).
- `CENTRAL_RETENTION_DAYS` tem padrão **0**, não 30: o login já apagava
  sessões e navegadores expirados ao expirar; as duas limpezas agora
  respeitam a configuração, então aumentá-la os guarda por mais tempo para
  investigação.
- O expurgo do autor na auditoria lê `actor_email`/`detail` em Python (não
  dá para consultá-los) e esvazia os dois; o expurgo do IP é um `UPDATE`.
- `vault/tasks/purge.py` expõe o expurgo como uma task do `django.tasks`.
- Rotação da pimenta e índices globais únicos: buscas e verificações de
  existência passam pelo `IndexedExact`, que tenta toda pimenta candidata,
  então os caminhos de criação que verificam antes (`by_email`, concessão de
  assento) veem linhas indexadas com a pimenta antiga. Nada no banco garante
  isso durante a janela; o `reindex_personal_data --global` logo depois do
  deploy a fecha.

Detalhes fixados depois da revisão de segurança:

- **Textos cifrados presos à sua coluna.** Valores pessoais usam o formato
  `tv2` do vault: dado associado do AES-GCM `"<schema>|<tabela>|<coluna>"`. Um
  valor copiado por SQL para outra coluna, tabela ou workspace não abre, e um
  valor `tv1` (preso só ao schema: os segredos do `EncryptedTextField`) é
  recusado numa coluna pessoal. Renomear a tabela ou a
  coluna de um campo pessoal exige decifrar e cifrar de novo os valores.
- **Gravar sempre cifra.** O atributo do modelo é sempre claro (a leitura
  decifra), então o `get_db_prep_value` nunca deixa um valor passar por
  parecer texto cifrado: um e-mail como `tv1.x@example.com` é cifrado. Um
  texto cifrado é reconhecido pela forma inteira (prefixo, versão, corpo
  base64url), então esse valor legado em claro continua sendo lido e entra no
  backfill.
- **Deploy gradual.** Toda coluna nova de índice tem default no banco
  (`db_default=""`: `BlindIndexField`, as colunas `email_index` do central, o
  `display_name` e o `tax_id` do usuário), então a versão anterior continua
  inserindo linhas enquanto a nova migra; o `--pending` as indexa.
- `BlindIndexField(keep_without_source=True)` mantém o índice gravado quando
  a origem está vazia (save, backfill, check, reindex): o índice do autor na
  auditoria sobrevive ao e-mail expurgado.
- `encrypt_personal_data --schema @platform` visita o schema público, cuja
  chave no vault é `@platform`.
- O `validate_unique` do usuário recusa um documento que outro usuário do
  schema já tem (o formulário do admin inclusive); o cadastro reusa a mesma
  verificação.
- Os throttles identificam um cliente por um endereço (o `NUM_PROXIES` do
  DRF, 1 por padrão, ou o último salto válido da cadeia), nunca por uma
  constante compartilhada por todo cliente cujo `X-Forwarded-For` não é um
  endereço só.
- `validate_index_pepper(atual, anteriores)` também confere o
  `APP_PII_PREVIOUS_INDEX_PEPPERS` na subida.

## 4. Normalização e unicidade

| Finalidade | Forma normalizada (pré-imagem do índice) | Único onde |
|---|---|---|
| `email` | NFKC, sem espaços nas pontas, `casefold()` da parte local; o domínio como o e-mail é entregue a ele (IDNA, minúsculas: um hífen suave ou um espaço de largura zero cai) | `User.email_index` por schema (parcial, `<> ''`); `NoticeEmail.email_index` por schema; `PartnerSeat (client, email_index)` enquanto ativo |
| `email_domain` | parte depois do último `@`, mesmas regras | — (remoção por domínio) |
| `tax_id` | NFKC, mantém `[0-9A-Za-z]`, maiúsculas (dígitos para um CPF; pronto para documentos alfanuméricos) | `User.tax_id_index` por schema (parcial, `<> ''`, ativo ou não, então reativar nunca colide) |
| nomes | sem espaços nas pontas, espaços colapsados; **sem índice** (nomes não são buscados) | — |
| `birth_date` | ISO `AAAA-MM-DD`; validadores: não futura, ano ≥ 1900 | — |

O prefixo de `purpose` separa os espaços de nomes: a mesma string indexada
como e-mail e como documento dá valores sem relação. Um dicionário montado
para um espaço precisa ser refeito para o outro. Como o índice ignora
maiúsculas, a unicidade passa a ignorá-las. A migração se recusa a continuar
quando um schema tem dois usuários cujos e-mails diferem só em maiúsculas (§8).

Durante uma rotação da pimenta global, os caminhos de criação de linhas com
índice global único (`User` público, `PartnerSeat`) verificam `candidates()`
antes de inserir, para nenhuma duplicata escapar com a pimenta nova.

## 5. Inventário e tratamento

Schema: **P** público, **W** cada workspace, **P+W** os dois
(`tripaulx.accounts` é compartilhado e de tenant). Chave: *escopo* = chave do
workspace em W, `@platform` em P. *G-idx* = índice global; *S-idx* = índice do
escopo (pimenta do workspace em W, global em P).

| App / modelo.campo | Schema | Por que existe | Como é consultado | Tratamento |
|---|---|---|---|---|
| accounts `User.email` | P+W | login, contato | `iexact` (10 lugares), único, `order_by`, busca do admin | cifrado (escopo) + `email_index` (S-idx), único |
| `User.first_name`, `last_name` | P+W | exibição, rótulos | `order_by` (backlog), busca do admin | cifrado; ordena em memória; sem busca |
| `User.display_name`, `birth_date`, `tax_id` (novos, opcionais) | P+W | campos comuns de perfil | `tax_id` único / busca | cifrados; `tax_id_index` (S-idx), único |
| `Invitation.email` | P+W | convidado | `iexact`, `exclude(email__in=)`, índice `(email, accepted_at)`, busca do admin | cifrado + `email_index` (S-idx); índice `(email_index, accepted_at)` |
| `Invitation.full_name` | P+W | nome dado por quem convidou | nenhuma | cifrado |
| `TrustedDevice.device_label`, `ip_address`, `user_agent` | P+W | lista de dispositivos do dono (API) | busca do admin pelo nome | cifrados; busca pelo nome removida; linhas expurgadas depois de expirar/desativar + retenção |
| `WebAuthnCredential.name` | P+W | nome da passkey digitado pela pessoa | busca do admin | cifrado; busca removida |
| `RecoveryCode.label` | P+W | rótulo digitado pela equipe | busca do admin | cifrado; busca só por `prefix` |
| `EmailCode`, `TOTPDevice`, `code_hash` de recuperação | P+W | — | — | já com hash / Fernet: sem mudança |
| `django_admin_log.object_repr` | P+W | histórico do admin (`str(user)` = e-mail) | nenhuma | linhas novas pelo mixin: `"user #12"`; as existentes limpas pelo `encrypt_personal_data` |
| central `CentralCode.email` | P | limite por endereço, entrada do HMAC do código, `verify` o devolve | `filter(email=)` + janela de tempo | só `email_index` (G-idx); `email` esvaziado; `hash_code(index, code)`; `verify` devolve o índice |
| `CentralSession.email` | P | endereço comprovado neste cliente | diretório, limites | só índice |
| `CentralSession.issued_ip`, `user_agent` | P | investigação de abuso | exibição no admin | cifrados (`@platform`); linhas expurgadas ao expirar + retenção |
| `CentralSession.unlocked` | P | schema → uid, impressão do hash da senha, id da passkey | — | sem dado pessoal: sem mudança |
| `CentralDevice.email` | P | prende o navegador a um endereço | `token_hash` + `email` | só índice; busca com `candidates()` |
| `CentralDevice.issued_ip`, `user_agent` | P | idem | admin | cifrados; expurgo |
| `EmailProof.email` | P | diretório de workspaces de um endereço | `filter(email=)`, `(schema, user_id, email)` | só índice; reindexável pelo usuário a que aponta |
| `EntryPass.email` | P | precisa bater no resgate | comparação | só índice |
| `EntryPass.actor_email` | P | membro da equipe: claim do JWT, `staff_actor` na resposta, auditoria, `still_staff` | `iexact` em usuários públicos | cifrado (`@platform`) + `actor_email_index` (G-idx) |
| `EntryPass.issued_ip` | P | abuso | admin | cifrado; expurgo de 24 h existente |
| partners `PartnerClient.created_by_email` | P | quem criou o cliente | exibição no admin | cifrado + `created_by_email_index` (G-idx) |
| `PartnerSeat.email` | P | lista de assentos (API), um assento ativo por cliente | exato, único, `ordering`, busca do admin | cifrado + `email_index` (G-idx); único `(client, email_index)`; ordena em memória |
| `PartnerSeat.granted_by_email`, `revoked_by_email` | P | lista de assentos (API) | nenhuma | cifrados |
| tenants `WorkspaceEvent.actor_email` | P | auditoria: quem fez | busca do admin | cifrado + `actor_email_index` (G-idx); busca exata no admin |
| `WorkspaceEvent.detail` | P | detalhe da auditoria (`owner`, `email`, `role`, ...) | nenhuma | `PersonalJSONField` (`@platform`) |
| `WorkspaceEvent.ip_address` | P | auditoria | admin | cifrado; esvaziado depois da retenção, o evento fica |
| `Workspace.name` | P | nome da empresa, ordenação, lista de subdomínios | `order_by` | **mantido em claro**: uma organização, não uma pessoa (exceção documentada) |
| backlog `BacklogItem.description`, `reply`, `page_url`, `page_title`, `created_by_label` | W | a solicitação | busca do admin | cifrados; busca do admin só por `number` |
| `BacklogItem.context` | W | viewport, navegador, tema | nenhuma | `PersonalJSONField` |
| `BacklogItem.screenshot_*` | W | objeto cifrado no bucket | — | sem mudança |
| `NoticeEmail.email` | W | destinatário externo | único, exato, domínio por `iendswith`, `ordering`, busca do admin | cifrado + `email_index` (único) + `email_domain_index`; ordena em memória |
| ai `AIEvent.system_prompt`, `input_text`, `output_text`, `error_message`, `error_detail` | W | conteúdo de uso | nenhuma | cifrados; retenção por workspace existente (`ai_purge_content`) |
| `django_tasks_db_dbtaskresult.args_kwargs`, `return_value`, `traceback` (execuções de agente, fila no banco) | P | a execução enfileirada: entrada, contexto, resultado | pelo id da task | entrada, contexto, overlay e resultado selados com a chave do workspace (`tv2`, presos à execução); linhas de execuções terminadas apagadas depois de `AI_TASK_RESULT_RETENTION_HOURS` |
| `Agent.description`, `instructions`, `input_template`, `Skill.description`, `instructions`, `SkillVersion.note` | W | configuração escrita por admins | admin | **ficam em claro**: configuração, não fala de um titular (exceção documentada) |
| `AIEvent.raw_response` | W | resposta do provedor | nenhuma | `PersonalJSONField` |
| `AIEvent.user_label`, `AIProviderKey.created_by_label`/`closed_by_label`, `SkillVersion.published_by_label` | W | nome congelado de quem agiu | busca do admin em `user_label` | cifrados; busca removida |
| mail `MailgunConfig.default_from_*` | P | remetente do sistema | — | sem mudança (configuração, não um titular) |
| modelos de e-mail (`greeting`, `invite`, códigos, backlog) | — | contexto só em trânsito | — | nada persistido: sem mudança |
| chaves de objeto do storage `…/<uuid>-<nome do arquivo>` | bucket | nome legível na listagem | — | chaves novas `…/<uuid>.<ext>`; o nome de exibição vai em `download_name`, da coluna (cifrada) de quem chama; chaves antigas intocadas |
| cache `tpsdk:central:starts:<ip>:…` | Redis | limite | chave | IP trocado por um índice global truncado (`purpose="ip"`) |
| cache de throttles do DRF (`throttle_anon_<ip>`) | Redis | limite | chave | os throttles do SDK sobrescrevem `get_ident` com o mesmo hash; `settings/rest.py` aponta para eles |
| cache `tpsdk:central:pwdfails:<email_key>` | Redis | bloqueio | chave | já era um HMAC; derivado do índice em vez do endereço |
| desafios de passkey, tickets de login | cache / assinados | — | — | sem dado pessoal (desafio; `schema:pk`): sem mudança |
| claim `staff_actor` do JWT | só no access token, nunca guardado | mostra o membro da equipe que agiu | — | sem mudança (visível ao workspace de propósito) |
| logs (8 lugares; exceções dos backends de e-mail) | stdout | — | — | §11 |

O SDK não tem campo de telefone. O `phone` do projeto de teste mostra o padrão
para os projetos: `PersonalTextField` (e um `BlindIndexField` se for buscado).

## 6. Reescrita das consultas (lugares de chamada)

"Transparente" quer dizer que o lookup indexado resolve. Esses lugares ainda
assim passam para helpers explícitos (`User.objects.by_email(email)`,
`pii.index(...)`) por legibilidade, e o lookup fica como rede de segurança
para o Django e para o código dos projetos.

| Lugar | Antes | Depois |
|---|---|---|
| `accounts/models/managers.py:22`, `services/admins.py:48`, `services/identity.py:89`, `services/invitations.py:101` | `normalize_email` | `pii.normalize` para os índices; valor guardado sem mudança (D11) |
| `accounts/services/registration.py:55`, `verification.py:26,40`, `passwords.py:31`, `admins.py:50`, `login/flow.py:72,135`, `invitations.py:45`, `management/commands/generate_recovery_codes.py:40` | `filter(email__iexact=)` | `by_email()` (transparente) |
| `accounts/services/invitations.py:69`, `partners/services/owners.py:80` | `Invitation … email__iexact`, `exclude(email__in=joined)` | `email_index` / `in` (transparente) |
| `accounts/services/members.py:27`, `backlog/api/views/common.py:38`, `partners/services/owners.py:74,81` | `order_by("email")`, `order_by("first_name","last_name","email")` | `sorted(..., key=casefold)` em memória; paginação dos membros sobre a lista |
| `accounts/admin/user.py:16` (`ordering`), `partners/models/seat.py:42`, `backlog/models/notice_email.py:45` (`ordering` do Meta) | ordem por e-mail | `-created_at` / `pk`; as telas ordenam em memória |
| `accounts/admin/user.py:19`, `admin/security.py:43,53,62,71,81,91`, `central/admin:38,46,55,72`, `partners/admin:62`, `tenants/admin/workspace_event.py:28`, `backlog/admin/settings.py:41`, `backlog/admin/items.py:27`, `ai/admin/readonly.py:75` | `search_fields` em colunas pessoais | busca exata pelo índice do `PersonalDataAdminMixin`; campos não pessoais (`prefix`, `credential_id`, `number`, `reference`, `workspace_schema`) ficam |
| `backlog/services/trusted_domains.py:51` | `email__iendswith=@domínio` | `email_domain_index=index(domínio, "email_domain")` |
| `backlog/services/notice_emails.py:60,68`, `recipients.py:36-43` | exato, `values_list("email")` | transparente; `values_list` decifra |
| `central/services/challenge.py:41,49,72,90,95,119,128` | `CentralCode.email`, `hash_code(email, code)` | `email_index`; `hash_code(index, code)` |
| `central/services/flow.py:54`, `sessions.py:38`, `devices.py:46`, `models/central_device.py:59` | endereço em claro | índice global (`candidates()` na busca do dispositivo) |
| `central/services/directory.py:53,67` | `EmailProof.email`; `normalize(user.email) == email` | `email_index`; `pii.index(user.email, "email", "platform") == index` (decifrado no workspace, indexado globalmente) |
| `central/services/proofs.py:24-40` | e-mail guardado e comparado | índice |
| `central/services/passes.py:63,86,114`, `support.py:45,64,76,88,126-139`, `limits.py:44-94` | comparações de e-mail, `iexact` em usuários públicos, chaves de cache | comparações de índice; usuários públicos via `by_email`; chaves com hash |
| `partners/services/seats.py:49,72,104-125,162-169`, `clients.py:71`, `platform.py:74`, `owners.py:33` | e-mails normalizados guardados e comparados | cópia cifrada + índice global |
| `tenants/services/audit.py:32-57` | `actor_email`, `**detail`, `ip_address` em claro | cópia cifrada + índice, detalhe cifrado, IP cifrado |

## 7. O que os clientes veem

Nenhum formato da API muda. `email`, nomes, `ip_address`, `user_agent`,
`device_label`, e-mails de assentos e donos e `staff_actor` continuam strings
nas mesmas chaves. As listas mantêm a ordem (por e-mail, agora sem diferenciar
maiúsculas). Os serializers declaram
`email = serializers.EmailField(read_only=True)` explicitamente, então o
schema OpenAPI mantém `format: email` depois que o campo do modelo vira
texto. O kit web (`clients/web`) não precisa mudar.

## 8. Estratégia de migração

**User (modelo concreto no projeto).** O SDK não pode trazê-lo. O template, o
exemplo e `sdk/tests/project` ganham migrações escritas à mão, e os projetos
existentes as copiam (o CHANGELOG lista o arquivo):

1. `0002_personal_data` (etapa A): `AlterField email/first_name/last_name` →
   `PersonalTextField` (varchar → text, valores mantidos); `AddField
   email_index`, `display_name`, `birth_date`, `tax_id`, `tax_id_index`
   (padrão `""`, no banco também); restrições únicas parciais (`<> ''`, para linhas existentes
   com índice vazio não colidirem).
2. `0003_encrypt_personal_data` (etapa C): `RunPython(encrypt_model("users",
   "User"), decrypt_model(...))`.

**Apps do SDK.** O mesmo par por app: migração de schema na A/B, migração de
dados na C. Apps só públicos (`central`, `partners`, `tenants`) rodam uma vez;
apps de tenant (`accounts`, `backlog`, `ai`) rodam em todo schema pelo
`migrate_schemas`, que define `connection.schema_name`. Assim o escopo se
resolve sem argumentos (público → `@platform`). As migrações de dados dependem
de `tpsdk_vault.0001`.

**`encrypt_model`**, usado pelas migrações e pelo `encrypt_personal_data`:

- lotes de 500 por chave primária, uma transação por lote, retomável;
- seleciona linhas com `__is_clear=True` ou índice vazio; pula textos
  cifrados (idempotente: rodar duas vezes não muda nada);
- recalcula os índices explicitamente, depois `bulk_update` (que pula o
  `pre_save`);
- antes de gravar índices, agrupa os índices de e-mail calculados. Uma
  duplicata para com schema, modelo e **só ids** (nunca endereços), e o
  comando a rodar depois da junção feita à mão;
- colunas só de índice (§5) são copiadas para o índice, depois esvaziadas;
- volta: decifra para claro com `UPDATE`s crus, antes de o `AlterField` de
  volta para varchar rodar (as operações voltam em ordem).

**Deploy gradual.** Containers antigos podem gravar linhas em claro e sem
índice enquanto os novos migram: as colunas novas têm default no banco, então
os inserts deles passam. O entrypoint roda
`encrypt_personal_data --pending` logo depois do `migrate_schemas`. É barato:
só as linhas que batem com `__is_clear` ou índice vazio.

**Ordem em produção:** defina `APP_PII_INDEX_PEPPER` primeiro (a produção se
recusa a subir sem ela, e as migrações calculam índices globais), faça o
deploy, confira `encrypt_personal_data --check`.

## 9. Rotação

| O quê | Como |
|---|---|
| Chave mestra | sem mudança (`generate_vault_key`, chaves anteriores, `rewrap_workspace_keys`) |
| Chave de dados de workspace ou `@platform` | `rotate_workspace_key --schema <s>`; valores antigos continuam abrindo com a sua versão; `encrypt_personal_data --reencrypt --schema <s>` os regrava na versão nova (para aposentar uma chave vazada). `--schema @platform` (ou `public`) recifra o schema público |
| Pimenta global | 1. `generate_pii_pepper`. 2. Valor novo em `APP_PII_INDEX_PEPPER`, o antigo em `APP_PII_PREVIOUS_INDEX_PEPPERS`, deploy (as buscas tentam os dois, as escritas usam o novo). 3. `reindex_personal_data --global` recalcula toda linha que tem cópia cifrada ou origem resolvível (`EmailProof` e `PartnerSeat` pelo seu usuário). 4. Linhas curtas só de índice (códigos, sessões, passes, dispositivos) não são reindexadas: elas expiram. Remova a pimenta antiga depois de `CENTRAL_DEVICE_MAX_AGE` (30 dias). |
| Pimenta de workspace | hoje não gira (o vault a mantém). `reindex_personal_data --schema` já cobre um futuro `rotate_workspace_key --pepper`. |

## 10. Retenção e expurgo

`purge_personal_data [--schema …] [--dry-run]` percorre um registro. Cada app
declara suas regras num módulo `personal_data.py`, descoberto como os módulos
de admin, então o vault não importa app nenhum. Regras públicas rodam uma vez,
regras de tenant rodam em todo schema ativo. Também chama o
`ai_purge_content`. Agende uma vez por dia (cron ou o worker). Cada
configuração mora no `conf.py` do seu app.

| Dado | Configuração | Padrão | Ação |
|---|---|---|---|
| `CentralSession`, `CentralDevice` expirados | `CENTRAL_RETENTION_DAYS` | 0 (ao expirar) | apaga |
| `CentralCode`, `EntryPass` | expurgos existentes (1 dia / 24 h) | — | apaga |
| `TrustedDevice` expirado ou inativo | `TRUSTED_DEVICE_RETENTION_DAYS` | 30 | apaga |
| `Invitation` aceito, revogado ou expirado | `INVITATION_RETENTION_DAYS` | 90 | apaga |
| `NoticeEmail` não confirmado | `BACKLOG_PENDING_NOTICE_RETENTION_DAYS` | 30 | apaga |
| `WorkspaceEvent.ip_address` | `AUDIT_IP_RETENTION_DAYS` | 180 | esvazia |
| `WorkspaceEvent.actor_email`, `detail` | `AUDIT_ACTOR_RETENTION_DAYS` | 0 (mantém) | esvazia a cópia; o índice fica (trilha pseudonimizada; `keep_without_source`, então o reindex e o `--check` não mexem nele) |
| conteúdo de `AIEvent` | retenção por workspace existente | — | `ai_purge_content` |
| execuções de agente terminadas em `django_tasks_db_dbtaskresult` | `AI_TASK_RESULT_RETENTION_HOURS` | 24 | apaga |

Backups feitos antes da migração ainda têm valores em claro. O
`docs/privacy.md` diz para expirá-los no mesmo prazo.

## 11. Logs

- O `RedactSecretsFilter` também mascara `record.exc_text` / exceções
  formatadas (hoje só a mensagem: um erro de SMTP ou do Mailgun com o
  destinatário passa), documentos (`ddd.ddd.ddd-dd`, `dd.ddd.ddd/dddd-dd` e 11
  ou 14 dígitos soltos) e endereços IPv4/IPv6.
- Nomes não são pegos por um padrão. A regra (no CLAUDE.md e no
  `docs/privacy.md`) é nunca registrar um objeto de usuário, um nome ou o
  corpo de uma requisição. Um teste roda os fluxos de login, login central,
  convite, assento e auditoria com `caplog` e confere que nenhum e-mail, nome,
  documento ou token semeado aparece.
- Depois desta mudança, erros do banco mostram só textos cifrados ou índices,
  por exemplo a violação de unicidade `Key (email_index)=(…)`.
- O padrão de e-mail aceita todo caractere que a RFC 5322 permite na parte
  local (`o'brien@…`, `first&last@…`).
- Exceções do runtime de IA vão para o log pela classe e pelos quadros da
  pilha, sem a mensagem (ela pode repetir a entrada ou a resposta); o detalhe
  fica cifrado em `AIEvent.error_detail`. Uma execução enfileirada que falha
  registra só a classe.
- O log de acesso do gunicorn não passa pelo filtro do Django: o entrypoint
  do template dá a ele um formato sem o endereço do cliente, o user agent e o
  referer, e só com o caminho (sem query string, então sem token de convite).

## 12. Desempenho

AES-GCM e HMAC levam cerca de 1 µs por valor. As chaves são desembrulhadas uma
vez por processo. Uma lista de 5.000 membros decifra e ordena em
milissegundos; ordenar em memória serve até dezenas de milhares de linhas por
tela. O texto cifrado acrescenta cerca de 37% (base64 + nonce + tag) às
colunas de texto. `AIEvent` é a maior tabela, por isso o backfill trabalha em
lotes e pode retomar. As buscas continuam igualdade em B-tree sobre colunas de
64 caracteres.

## 13. Riscos

| Risco | Mitigação |
|---|---|
| `QuerySet.update(email=…)` / `bulk_update` sem o índice deixa um índice velho | documentado; helpers; `encrypt_personal_data --check` recalcula e relata divergências |
| Código do projeto com `email__icontains`, SQL cru, ferramentas de BI | `FieldError` na primeira execução; documentado nas notas de atualização do CHANGELOG |
| Dois usuários de um schema cujos e-mails diferem só em maiúsculas | a migração para com os ids; junção manual |
| Perder a `VAULT_MASTER_KEY` perde todos os e-mails, e ninguém entra | `docs/privacy.md` e o guia de deploy: guarde-a fora do servidor |
| Perder a pimenta global | reindexar a partir das cópias cifradas; linhas só de índice expiram |
| `migrate_schemas` num schema de tenant lendo `WorkspaceKey` (público) | o `search_path` inclui `public`; um teste da etapa A cobre |
| A ordenação sai da collation do banco para o `casefold` | mesma ordem para ASCII; aceito |
| Nomes de workspace podem ser o nome de uma pessoa (autônomo) | exceção documentada |

Em aberto para o dono do produto: (a) remover as colunas `email` esvaziadas de
`CentralCode`, `CentralSession`, `CentralDevice`, `EmailProof` e `EntryPass` no
próximo minor (D12); (b) chaves do storage sem o nome do arquivo são uma
mudança de comportamento para projetos que leem as chaves; (c) um comando
"esquecer esta pessoa" (apagamento da LGPD pelo índice global em todos os
schemas) está fora deste escopo.

## 14. Etapas

Cada etapa deixa verdes o `ruff`, a checagem de tamanho, o
`makemigrations --check` (SDK, template, exemplo) e a suíte. Nada sai em
release antes da C.

**A. Primitivas, User, buscas do accounts**
- novos: `vault/pii/{__init__,normalize,peppers,scope,index,crypto,lookups,validators,admin,migration_ops}.py`, `vault/pii/fields/{__init__,base,typed,blind}.py`, `vault/management/commands/generate_pii_pepper.py`
- alterados: `vault/conf.py` (`PII_INDEX_PEPPER`, `PII_PREVIOUS_INDEX_PEPPERS`, `PII_TAX_ID_VALIDATORS`), `vault/locale/pt_BR/…/django.po` (`vault/apps.py` sem mudança: o campo devolve os seus lookups)
- accounts: `models/user.py`, `models/managers.py` (`by_email`, `get_by_natural_key`), `admin/user.py`, `services/{registration,verification,passwords,admins,identity,members,profiles}.py`, `services/login/flow.py`, `management/commands/generate_recovery_codes.py`, `api/serializers/user.py`, `locale/pt_BR/…`
- `central/services/emails.py` (delega a normalização)
- trazidos da B porque ordenam ou serializam colunas do usuário: `backlog/api/views/common.py` (seletor de pessoas ordenado em memória), `backlog/api/serializers/settings.py` (`EmailField` explícito), `partners/services/owners.py` (donos que entraram, ordenados em memória), `accounts/admin/security.py` (`user__email` buscado pelo índice; as colunas pessoais desses modelos ficam para a B)
- migrações: `template/users/migrations/0002_personal_data.py`, `example/users/migrations/0002_personal_data.py`, `sdk/tests/project/users/migrations/0003_personal_data.py`
- testes: `sdk/tests/vault/test_pii_{normalize,index,fields,lookups,scope,migration_ops}.py`, `sdk/tests/accounts/test_user_{pii,lookup,admin_search}.py`; `sdk/tests/project/sample` ganha o `Dossier` (JSON, data e um campo indexado de escopo da plataforma; migração `0003_dossier`)

**B. Tabelas públicas, convites, dispositivos, backlog, IA, caches, logs**
- `vault/pii/network.py` (validação de IP, identificador de cache com hash), `core/throttling.py`, `settings/rest.py`, `core/logs/redaction.py`
- central: `models/{central_code,central_session,central_device,email_proof,entry_pass}.py`, `services/{challenge,flow,sessions,devices,directory,proofs,passes,support,limits}.py`, `admin/__init__.py`, `migrations/000N_personal_data.py`
- partners: `models/{partner,seat}.py`, `services/{seats,owners,clients,platform}.py`, `admin/__init__.py`, migração
- tenants: `models/workspace_event.py`, `services/audit.py`, `admin/workspace_event.py`, migração
- accounts: `models/{invitation,trusted_device,passkey,recovery_code}.py`, `services/{invitations,trusted_devices}.py`, `admin/security.py`, migração
- backlog: `models/{item,notice_email}.py`, `services/{notice_emails,trusted_domains}.py`, `api/views/common.py`, `admin/{items,settings}.py`, migração
- ai: `models/{event,key,skill}.py`, `admin/readonly.py`, migração
- storage: `services/keys.py`
- testes por app (`sdk/tests/{central,partners,tenants,accounts,backlog,ai}/test_*_pii.py`), `sdk/tests/test_redaction.py`, `sdk/tests/test_no_pii_in_logs.py`

**C. Dados existentes, comandos, template, documentação**
- `vault/services/personal_data/{__init__,registry,backfill,reindex,purge}.py`; comandos `encrypt_personal_data`, `reindex_personal_data`, `purge_personal_data`
- regras em `personal_data.py` de `accounts`, `central`, `partners`, `tenants`, `backlog`, `ai`; chaves de retenção no `conf.py` de cada um (novas em `tenants/conf.py`)
- migrações de dados `000N_encrypt_personal_data` nos seis apps; `template|example/users/migrations/0003_encrypt_personal_data.py`; `sdk/tests/project/users/migrations/0004_…`
- template: `.env.example.jinja`, `.env.prod.example.jinja`, `config/settings/base_parts/tripaulx.py.jinja`, `config/settings/prod.py` (`validate_index_pepper`), `start` (`ensure_pii_pepper`), `Dockerfile` (pimenta falsa no build), `entrypoint.sh` (`encrypt_personal_data --pending`), `CLAUDE.md.jinja`, `docs/deployment.md.jinja` + pt-BR; os mesmos arquivos no `example/`
- documentação: `docs/privacy.md` + `docs/pt-BR/privacy.md`, `docs/vault.md` + pt-BR, notas em `docs/accounts.md`/`central.md` + pt-BR, `docs/pt-BR/design/pii-encryption.md`
- `CHANGELOG.md` (`## [Unreleased]`: passos de atualização, ambiente novo, mudanças de comportamento)
- testes: `sdk/tests/vault/test_pii_{backfill,reindex,purge_public,purge_workspace,data_migrations}.py`, `sdk/tests/central/test_central_migration.py`, `sdk/tests/partners/test_seats_backfill.py` (idas e voltas de migração pelo `MigrationExecutor` em linhas gravadas em claro: ida, nova execução idempotente, volta)
