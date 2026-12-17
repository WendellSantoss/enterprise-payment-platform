# Enterprise Payment Platform (MVP)

MVP executável de uma API de pagamentos com checkout, processamento **simulado**,
idempotência persistida e ledger de partidas dobradas. O projeto usa somente a
biblioteca padrão do Python e SQLite.

> **Limite importante:** este projeto não processa pagamentos reais, não recebe
> dados de cartão e não é certificado PCI-DSS. Não envie PAN, CVV ou outros dados
> de cartão para a API. Os resultados `approved` e `declined` são apenas cenários
> de simulação.

## Requisitos e execução

- Python 3.10+

```bash
python -m payment_platform
```

Por padrão a API escuta em `http://127.0.0.1:8080` e cria `payments.sqlite3` no
diretório atual. Configure `PAYMENT_API_HOST`, `PAYMENT_API_PORT` e
`PAYMENT_DATABASE` para alterar host, porta e caminho do banco.

## API

Valores monetários são inteiros em unidades mínimas (por exemplo, `1099` = R$ 10,99).
Toda operação `POST` exige o header `Idempotency-Key` (1–128 caracteres).

### Criar checkout

```bash
curl -sS http://127.0.0.1:8080/v1/checkouts \
  -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: pedido-123' \
  -d '{"merchant_id":"loja-1","amount_minor":1099,"currency":"BRL","description":"Pedido 123"}'
```

### Simular pagamento

Use o `id` retornado na criação. `outcome` aceita `approved` ou `declined`.

```bash
curl -sS http://127.0.0.1:8080/v1/checkouts/CHECKOUT_ID/payments \
  -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: pagamento-123' \
  -d '{"outcome":"approved"}'
```

### Consultar checkout e ledger

```text
GET /v1/checkouts/{checkout_id}
GET /v1/ledger/{payment_id}
GET /health
```

Um pagamento aprovado grava atomicamente dois lançamentos de igual valor:
`debit` em `asset:processor-clearing:{currency}` e `credit` em
`liability:merchant:{merchant_id}:{currency}`. Pagamentos recusados não geram
lançamentos. Uma chave de idempotência repetida com o mesmo conteúdo devolve a
resposta original; reutilizá-la com outro conteúdo retorna `409`.

## Testes

```bash
python -m unittest discover -s tests -v
```

## Escopo do MVP

Inclui API HTTP, validação básica, persistência SQLite, checkout, uma tentativa
simulada por checkout, idempotência e ledger balanceado. Não inclui integrações
com adquirentes, autenticação/autorização, webhooks, captura ou estorno, payout,
conformidade PCI-DSS, alta disponibilidade nem deploy em nuvem.
