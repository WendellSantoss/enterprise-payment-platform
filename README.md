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
`PAYMENT_DATABASE` contém lojistas, checkouts, tentativas de pagamento, chaves de
idempotência e lançamentos contábeis. Para persistir dados entre reinicializações,
aponte a variável para um caminho durável, por exemplo:

```bash
mkdir -p "$HOME/.local/share/enterprise-payments"
export PAYMENT_DATABASE="$HOME/.local/share/enterprise-payments/payments.sqlite3"
```

Garanta que o diretório exista e seja acessível pelo processo da API. SQLite é
adequado para desenvolvimento e demonstração; esta configuração não oferece
replicação nem alta disponibilidade.

## API

Valores monetários são inteiros em unidades mínimas (por exemplo, `1099` = R$ 10,99).
As rotas de lojista exigem `Authorization: Bearer <api_key>`. Toda operação de
pagamento `POST` exige o header `Idempotency-Key` (1–128 caracteres).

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
GET /v1/ledger/{payment_id}
GET /health
```

Um pagamento aprovado grava atomicamente dois lançamentos de igual valor:
`debit` em `asset:processor-clearing:{currency}` e `credit` em
`liability:merchant:{merchant_id}:{currency}`. Pagamentos recusados não geram
lançamentos. Uma chave de idempotência repetida com o mesmo conteúdo devolve a
resposta original; reutilizá-la com outro conteúdo retorna `409`.
Todas as consultas e operações são isoladas por lojista; credenciais ausentes
ou inválidas são rejeitadas.

## Testes

```bash
python -m unittest discover -s tests -v
```

## Escopo do MVP

Inclui API HTTP, painel web, provisionamento administrativo de lojistas, chaves
de API armazenadas como hash, isolamento entre lojistas, persistência SQLite,
checkout, uma tentativa simulada por checkout, idempotência e ledger balanceado.
Ainda não inclui integrações com adquirentes, entrega de webhooks, captura ou
estorno, reconciliação, payout, conformidade PCI-DSS, alta disponibilidade nem
deploy em nuvem.
