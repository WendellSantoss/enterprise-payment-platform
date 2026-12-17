# Enterprise Payment Platform (MVP)

MVP executável de uma API de pagamentos com lojistas, autenticação por chaves,
checkout, processamento **simulado**, idempotência persistida e ledger de partidas
dobradas. O projeto usa somente a biblioteca padrão do Python e SQLite.

> **Limite importante:** este projeto não processa pagamentos reais, não recebe
> dados de cartão e não é certificado PCI-DSS. Não envie PAN, CVV ou outros dados
> de cartão para a API. Os resultados `approved` e `declined` são apenas cenários
> de simulação.

## Requisitos e execução

- Python 3.10+

```bash
export PAYMENT_ADMIN_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
python -m payment_platform
```

Por padrão a API escuta em `http://127.0.0.1:8080` e cria `payments.sqlite3` no
diretório atual. Configure `PAYMENT_API_HOST`, `PAYMENT_API_PORT` e
`PAYMENT_DATABASE` para alterar host, porta e caminho do banco. `PAYMENT_ADMIN_TOKEN`
é obrigatório para criar lojistas; mantenha-o em um gerenciador de segredos fora
de ambientes locais.

## Front-end do lojista

Abra `http://127.0.0.1:8080/dashboard` para acessar o painel web. A interface
permite autenticar com a chave de API de teste, consultar métricas, criar
checkouts, simular aprovação/recusa e inspecionar lançamentos do ledger. A chave
fica em `sessionStorage` durante a sessão do navegador; o servidor entrega os
assets locais sem dependências de CDN.

## Banco de dados

SQLite é inicializado automaticamente pelo backend. O arquivo configurado em
`PAYMENT_DATABASE` contém lojistas, checkouts, tentativas de pagamento,
estornos, eventos da outbox, importações de conciliação, chaves de idempotência
e lançamentos contábeis. Para persistir dados entre reinicializações, aponte a
variável para um caminho durável, por exemplo:

```bash
mkdir -p "$HOME/.local/share/enterprise-payments"
export PAYMENT_DATABASE="$HOME/.local/share/enterprise-payments/payments.sqlite3"
```

Garanta que o diretório exista e seja acessível pelo processo da API. SQLite é
adequado para desenvolvimento e demonstração; esta configuração não oferece
replicação nem alta disponibilidade.

## API

Valores monetários são inteiros em unidades mínimas (por exemplo, `1099` = R$ 10,99).
As rotas de lojista exigem `Authorization: Bearer <api_key>`. Criação de
checkout, pagamento, estorno e importação de extrato exigem `Idempotency-Key`
(1–128 caracteres).

### Provisionar lojista (administrador)

```bash
curl -sS http://127.0.0.1:8080/v1/merchants \
  -H 'Authorization: Bearer SEU_PAYMENT_ADMIN_TOKEN' \
  -H 'Content-Type: application/json' \
  -d '{"name":"Loja Exemplo"}'
```

A resposta contém `api_key` uma única vez. Guarde-a com segurança; o banco
armazena somente o hash SHA-256. A chave `ep_test_...` identifica credenciais
de ambiente de teste, não uma credencial de adquirente.

### Criar checkout

```bash
curl -sS http://127.0.0.1:8080/v1/checkouts \
  -H 'Authorization: Bearer SUA_API_KEY' \
  -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: pedido-123' \
  -d '{"amount_minor":1099,"currency":"BRL","description":"Pedido 123"}'
```

### Simular pagamento

Use o `id` retornado na criação. `outcome` aceita `approved` ou `declined`.

```bash
curl -sS http://127.0.0.1:8080/v1/checkouts/CHECKOUT_ID/payments \
  -H 'Authorization: Bearer SUA_API_KEY' \
  -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: pagamento-123' \
  -d '{"outcome":"approved"}'
```

### Consultar checkout e ledger

```text
GET /v1/merchants/me
GET /v1/checkouts/{checkout_id}
GET /v1/checkouts?limit=25
GET /v1/ledger/{payment_id}
GET /v1/dashboard
GET /health
```

Um pagamento aprovado grava atomicamente dois lançamentos de igual valor:
`debit` em `asset:processor-clearing:{currency}` e `credit` em
`liability:merchant:{merchant_id}:{currency}`. Pagamentos recusados não geram
lançamentos. Uma chave de idempotência repetida com o mesmo conteúdo devolve a
resposta original; reutilizá-la com outro conteúdo retorna `409`.
Todas as consultas e operações são isoladas por lojista; credenciais ausentes
ou inválidas são rejeitadas.

### Estornar pagamento

Estornos podem ser parciais. O total acumulado não pode ultrapassar o valor
aprovado; cada estorno grava uma transação balanceada no ledger.

```bash
curl -sS http://127.0.0.1:8080/v1/payments/PAYMENT_ID/refunds \
  -H 'Authorization: Bearer SUA_API_KEY' \
  -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: estorno-123' \
  -d '{"amount_minor":500}'
```

### Eventos para webhooks

Eventos `payment.approved`, `payment.declined` e `payment.refunded` são
registrados na mesma transação do pagamento/estorno. Consumidores do lojista
consultam a outbox e confirmam o processamento:

```text
GET  /v1/webhooks/events?limit=50
POST /v1/webhooks/events/{event_id}/ack
```

O `POST` de confirmação recebe `{}` como corpo. A fila é persistida e isolada
por lojista. Nesta versão, a entrega é feita por polling e confirmação; não há
dispatcher de HTTP para URLs externas.

### Importar extrato para conciliação

Envie até 1000 registros por importação. O backend cruza referência do provedor,
valor e moeda com pagamentos aprovados e classifica itens como `matched`,
`mismatch`, `unmatched` ou `duplicate`.

```bash
curl -sS http://127.0.0.1:8080/v1/reconciliation/import \
  -H 'Authorization: Bearer SUA_API_KEY' \
  -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: extrato-2026-01' \
  -d '{"records":[{"reference":"sim_REFERENCIA","amount_minor":1099,"currency":"BRL"}]}'
```

Consulte os itens e totais com `GET /v1/reconciliation/imports/{import_id}`.
O painel também aceita linhas CSV no formato
`referência,valor_em_centavos,moeda`.

## Testes

```bash
python -m unittest discover -s tests -v
```

## Escopo do MVP

Inclui API HTTP, painel web, provisionamento administrativo de lojistas, chaves
de API armazenadas como hash, isolamento entre lojistas, persistência SQLite,
checkout, pagamentos simulados, idempotência, ledger balanceado, estornos
parciais, outbox persistente para eventos, importação e conciliação de extratos.
Ainda não inclui integrações com adquirentes, entrega HTTP automática de
webhooks, captura, payouts, conformidade PCI-DSS, alta disponibilidade nem
deploy em nuvem.
