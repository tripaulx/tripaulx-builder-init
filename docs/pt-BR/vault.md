# Vault: uma chave por workspace

O `tripaulx.vault` dá a cada workspace a própria chave para cifrar campos
sensíveis (documentos, dados bancários, certificados) e a própria pimenta para
índices cegos. O vazamento da chave de um workspace expõe só aquele workspace,
e uma chave pode ser trocada sem mexer nas outras.

English version: [../vault.md](../vault.md).

## Como as chaves são guardadas

- Cada workspace tem uma **chave de dados** e uma **pimenta de busca**, de 32
  bytes aleatórios cada, criadas junto com o workspace.
- Elas ficam no schema público **embrulhadas** (AES-256-GCM) pela
  `VAULT_MASTER_KEY`. A chave mestra fica só no ambiente, nunca no banco. O
  workspace e a versão são o dado associado do embrulho: uma chave embrulhada
  levada para outra linha não desembrulha.
- Sem `VAULT_MASTER_KEY`, uma chave é derivada da `SECRET_KEY`, só para
  desenvolvimento. O `prod.py` do template se recusa a subir sem uma chave de
  verdade, e o `./start setup` gera uma localmente.

## Cifrar um campo

```python
from tripaulx.vault.fields import EncryptedTextField
from tripaulx.vault.services import blind_index


class Company(BaseModel):
    tax_id = EncryptedTextField(blank=True, default="")
    tax_id_index = models.CharField(max_length=64, blank=True, db_index=True)

    def save(self, *args, **kwargs):
        digits = "".join(ch for ch in self.tax_id if ch.isdigit())
        self.tax_id_index = blind_index(digits)
        super().save(*args, **kwargs)


Company.objects.filter(tax_id_index=blind_index("12345678000190"))
```

- O campo cifra ao salvar e decifra ao ler, com a chave do schema em que a
  conexão está. Use-o em apps instalados nos schemas dos workspaces; o schema
  público não tem chave de workspace e recusa. Para dados pessoais use os
  campos de `tripaulx.vault.pii`: eles funcionam também no schema público
  (chave da plataforma) e comparam as buscas pelo índice
  ([privacidade](privacy.md)).
- O valor gravado é `tv1.<versão>.<base64>`: AES-256-GCM com o schema do
  workspace como dado associado. Ele só decifra no workspace que o gravou.
  Com `context=` (`encrypt(value, context="tabela|coluna")`) o valor é `tv2` e
  o contexto entra no dado associado: ele só decifra com o mesmo contexto. Os
  campos pessoais prendem cada valor à sua tabela e coluna.
- Não dá para filtrar por uma coluna cifrada. Mantenha ao lado um índice cego:
  um HMAC-SHA256 do valor **normalizado** com a pimenta do workspace. Valores
  iguais batem dentro de um workspace; nada bate entre workspaces.
- Um valor que não decifra (outro workspace, valor forjado, chave ausente)
  levanta `VaultError`. Ele nunca vira um valor vazio.

As mesmas funções servem sem campo de modelo: `encrypt(value)`,
`decrypt(token)` e `blind_index(value)`, cada uma com `schema=` opcional.

## Trocar a chave de um workspace

```bash
uv run python manage.py rotate_workspace_key --schema acme
```

Uma versão nova cifra os valores novos; as versões antigas continuam para
decifrar o que cifraram. A pimenta é mantida, então os índices cegos seguem
valendo. `manage.py encrypt_personal_data --reencrypt --schema acme` regrava os
dados pessoais daquele schema na versão nova, para aposentar uma chave vazada.

Os dados pessoais do schema público usam uma chave do escopo reservado
`@platform` (`@` nunca é válido num nome de schema): troque-a com
`rotate_workspace_key --schema @platform`.

## Trocar a chave mestra

1. `manage.py generate_vault_key` imprime uma chave nova.
2. Mova a chave atual para `VAULT_PREVIOUS_MASTER_KEYS` e coloque a nova em
   `VAULT_MASTER_KEY`.
3. `manage.py rewrap_workspace_keys` embrulha todas as chaves de workspace com
   a chave mestra nova.
4. Tire a chave antiga de `VAULT_PREVIOUS_MASTER_KEYS`.

Guarde a chave mestra também fora do servidor (num gerenciador de senhas).
Perdê-la é perder todo valor cifrado com uma chave de workspace.

## Admin

O admin do schema público lista as versões de chave de cada workspace,
somente leitura, sem o material da chave. Não dá para criar, alterar nem apagar
chave à mão: apagar uma destruiria todo valor que ela cifrou.

## Campos cifrados antes do 0.7

O `tripaulx.core.crypto` (uma chave para o deploy inteiro,
`FIELD_ENCRYPTION_KEY`) continua cifrando os segredos do próprio SDK (TOTP,
chaves de provedores de IA, Mailgun). Use o vault para dados que pertencem a
um workspace.
