# Enterprise Payment Platform

Plataforma full-stack de pagamentos para desenvolvimento e demonstração. O
repositório reúne uma API HTTP em Python, um painel web para lojistas e um banco
SQLite persistente. O fluxo cobre provisionamento de lojistas, checkout,
pagamento simulado, ledger de partidas dobradas, estorno parcial, saldo
disponível, repasses simulados, eventos em outbox e conciliação de extratos.

> [!WARNING]
> **Este projeto não processa pagamentos reais e não está pronto para produção.**
> As respostas `approved` e `declined` são cenários simulados. Não envie PAN,
> CVV, PIN, dados bancários sensíveis ou qualquer dado real de cartão. O projeto
> não é certificado PCI-DSS e não possui integração com adquirentes, autenticação
> de usuários humanos, TLS próprio, alta disponibilidade ou avaliação regulatória.

## Conteúdo

- [Visão geral](#visão-geral)
- [Componentes e estrutura](#componentes-e-estrutura)
- [Requisitos](#requisitos)
- [Executar localmente](#executar-localmente)
- [Configuração](#configuração)
- [Provisionar o primeiro lojista](#provisionar-o-primeiro-lojista)
- [Usar o painel web](#usar-o-painel-web)
- [Convenções da API](#convenções-da-api)
- [Referência de endpoints](#referência-de-endpoints)
- [Fluxos de negócio](#fluxos-de-negócio)
- [Liquidação e repasses](#liquidação-e-repasses)
- [Persistência e modelo de dados](#persistência-e-modelo-de-dados)
- [Testes e validação](#testes-e-validação)
- [Segurança e privacidade](#segurança-e-privacidade)
- [Limites conhecidos](#limites-conhecidos)
- [Próximas etapas](#próximas-etapas)
- [Solução de problemas](#solução-de-problemas)

## Visão geral

O projeto é uma aplicação integrada. O mesmo processo Python entrega a API e
os arquivos locais do painel; o SQLite é inicializado no primeiro uso e guarda
os dados entre reinicializações.

| Camada | Implementação atual |
| --- | --- |
| Backend | Python 3, biblioteca padrão, `http.server` |
| Front-end | HTML sem framework, CSS responsivo e JavaScript nativo |
| Banco de dados | SQLite, com transações e chaves estrangeiras habilitadas |
| Autenticação de lojista | API key Bearer, persistida como hash SHA-256 |
| Contabilidade | Lançamentos de débito e crédito no ledger |
| Idempotência | Chaves e respostas persistidas por operação e lojista |
| Eventos | Outbox persistente, consumida por polling e confirmação |
| Conciliação | Importação de registros JSON ou CSV pelo painel |

O objetivo é oferecer uma base executável, fácil de inspecionar e modificar. A
implementação prioriza fluxos locais verificáveis em vez de afirmar que já
oferece as garantias operacionais de uma instituição financeira.

## Componentes e estrutura

```text
enterprise-payment-platform/
├── frontend/
│   ├── app.js                 # Interações do painel e integração com a API
│   ├── index.html             # Interface do lojista
│   └── styles.css             # Layout responsivo
├── payment_platform/
│   ├── __init__.py
│   ├── __main__.py            # Entrada: python -m payment_platform
│   ├── api.py                 # Rotas HTTP, autenticação e arquivos web
│   └── store.py               # SQLite, validações e operações de domínio
├── tests/
│   └── test_api.py            # Testes de integração via HTTP local
├── .gitignore
└── README.md
```

### Responsabilidades principais

- `payment_platform/api.py` interpreta requests HTTP, valida autenticação,
  encaminha operações para o armazenamento e serializa respostas JSON.
- `payment_platform/store.py` mantém o esquema SQLite e as regras de
  checkout, pagamento, estorno, outbox, conciliação e ledger.
- `frontend/` oferece um painel responsivo servido pelo mesmo backend.
- `tests/` sobe servidores locais em portas temporárias e bancos descartáveis
  para validar os fluxos de ponta a ponta.

## Requisitos

- Python 3.10 ou superior.
- Nenhuma dependência Python externa é necessária.
- Node.js é opcional; serve apenas para verificar a sintaxe do JavaScript.
- `curl` é opcional para testar os endpoints manualmente.

O projeto usa exclusivamente módulos incluídos no Python, como `sqlite3`,
`http.server`, `json`, `hashlib` e `urllib`.

## Executar localmente

Na raiz do repositório, defina um segredo administrativo para provisionar
lojistas e inicie o servidor:

```bash
export PAYMENT_ADMIN_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
python -m payment_platform
```

Saída esperada:

```text
Payment API disponível em http://127.0.0.1:8080
```

O processo permanece em execução até receber `Ctrl+C`. A API e o painel
compartilham o mesmo host e porta:

- API de saúde: `http://127.0.0.1:8080/health`
- Painel web: `http://127.0.0.1:8080/dashboard`
- Raiz da aplicação: `http://127.0.0.1:8080/`

Por padrão o arquivo `payments.sqlite3` é criado no diretório de onde o comando
foi executado. Para executá-lo com outro banco, defina `PAYMENT_DATABASE` antes
de iniciar a aplicação.

## Configuração

| Variável | Padrão | Uso |
| --- | --- | --- |
| `PAYMENT_API_HOST` | `127.0.0.1` | Endereço de bind do servidor HTTP |
| `PAYMENT_API_PORT` | `8080` | Porta HTTP |
| `PAYMENT_DATABASE` | `payments.sqlite3` | Caminho para o arquivo SQLite |
| `PAYMENT_ADMIN_TOKEN` | não definido | Segredo Bearer para criar lojistas |

Exemplo de configuração local:

```bash
mkdir -p "$HOME/.local/share/enterprise-payments"
export PAYMENT_DATABASE="$HOME/.local/share/enterprise-payments/payments.sqlite3"
export PAYMENT_API_HOST="127.0.0.1"
export PAYMENT_API_PORT="8080"
export PAYMENT_ADMIN_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
python -m payment_platform
```

O diretório do banco precisa existir e ser gravável pelo usuário que executa o
processo. Guarde `PAYMENT_ADMIN_TOKEN` fora do código e não o envie ao navegador.
Um token vazio ou ausente impede a criação administrativa de lojistas.

O bind padrão é local. Expor o serviço numa rede exige uma camada TLS e controles
de acesso apropriados; não exponha diretamente o servidor de desenvolvimento
em uma rede pública.

## Provisionar o primeiro lojista

A rota administrativa `POST /v1/merchants` usa o `PAYMENT_ADMIN_TOKEN`. A
resposta inclui a API key do lojista **uma única vez**:

```bash
curl -sS http://127.0.0.1:8080/v1/merchants \
  -H "Authorization: Bearer $PAYMENT_ADMIN_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"name":"Loja Exemplo"}'
```

Resposta ilustrativa:

```json
{
  "id": "merchant-uuid",
  "name": "Loja Exemplo",
  "api_key": "ep_test_chave-gerada"
}
```

Guarde o valor de `api_key` com segurança. O banco contém apenas o hash SHA-256
da chave; não há endpoint para recuperar uma chave já emitida. A chave `ep_test_`
é uma credencial deste ambiente de demonstração e **não** é uma credencial de
adquirente.

Defina a credencial para os exemplos abaixo:

```bash
export MERCHANT_API_KEY="ep_test_chave-gerada"
```

Todas as rotas do lojista usam:

```http
Authorization: Bearer SUA_API_KEY
```

O identificador do lojista é derivado da credencial validada. A API não aceita
que o cliente escolha outro `merchant_id` no corpo do checkout.

## Usar o painel web

Abra `http://127.0.0.1:8080/dashboard` e entre com a API key `ep_test_...`.
O painel oferece:

- Identificação da loja autenticada.
- Contadores de checkouts, aprovados, pendentes, recusados e estornos.
- Criação de checkout com moeda e descrição.
- Simulação de aprovação ou recusa para checkouts pendentes.
- Consulta de saldos por moeda e solicitação de repasse simulado.
- Histórico de repasses feitos pela loja.
- Consulta dos lançamentos do ledger.
- Solicitação de estorno parcial do saldo disponível.
- Visualização e confirmação de eventos pendentes da outbox.
- Importação de extratos para conciliação.

A chave fica em `sessionStorage` durante a sessão do navegador. Ao sair do
painel, a chave é removida da sessão. O painel não usa CDN nem recursos de
terceiros; o servidor entrega HTML, CSS e JavaScript locais.

O formulário de conciliação aceita uma linha por registro:

```text
sim_referencia_1,1099,BRL
sim_referencia_2,2500,BRL
```

O formato é `referência,valor_em_centavos,moeda`. Não inclua cabeçalho, aspas ou
separadores adicionais. A referência precisa corresponder ao valor
`provider_reference` devolvido pelo pagamento simulado.

## Convenções da API

### Base URL e formato

Os exemplos usam:

```text
http://127.0.0.1:8080
```

Os endpoints de negócio recebem e retornam JSON. Para requests `POST`, envie
`Content-Type: application/json`. Erros são retornados como:

```json
{"error":"Descrição do problema"}
```

O servidor rejeita corpos maiores que 16 KiB. Isso também limita o tamanho
prático de um lote de conciliação, mesmo que a regra de domínio permita até
1000 registros.

### Valores monetários

Todos os valores são inteiros na menor unidade da moeda. Não envie números
decimais para a API:

| Valor | `amount_minor` em BRL |
| --- | ---: |
| R$ 1,00 | `100` |
| R$ 10,99 | `1099` |
| R$ 250,00 | `25000` |

O backend valida que `amount_minor` é um inteiro positivo. Booleanos, floats,
zero e valores negativos não são aceitos.

### Idempotência

As operações de criação de checkout, pagamento, estorno, repasse e importação de
extrato exigem `Idempotency-Key` com 1 a 128 caracteres.

- A chave é guardada por escopo de operação e lojista.
- A primeira chamada persiste o hash da requisição e sua resposta.
- Repetir a mesma chave com o mesmo conteúdo devolve a resposta persistida.
- Reutilizar a chave com conteúdo diferente retorna `409 Conflict`.
- A operação e o registro idempotente são gravados na mesma transação SQLite.

Exemplo:

```http
Idempotency-Key: pedido-2026-0001
```

Use uma chave estável durante as tentativas de repetição da **mesma** operação.
Gere uma chave nova para uma operação intencionalmente diferente.

### Isolamento por lojista

As rotas que consultam checkouts, ledger, outbox ou conciliação filtram os dados
pela loja associada à API key. Uma tentativa de consultar um recurso de outra
loja retorna `404`, sem revelar sua existência. Credenciais ausentes ou
inválidas retornam `401`.

### Códigos HTTP

| Código | Significado |
| ---: | --- |
| `200` | Consulta ou confirmação concluída |
| `201` | Recurso criado |
| `400` | JSON, campos, moeda, valor ou parâmetro inválido |
| `401` | Credencial Bearer ausente ou inválida |
| `404` | Rota ou recurso não encontrado para a loja autenticada |
| `409` | Conflito de estado, chave idempotente conflitante ou saldo insuficiente |

## Referência de endpoints

### Saúde e painel

| Método | Rota | Auth | Descrição |
| --- | --- | --- | --- |
| `GET` | `/health` | Não | Verifica se o servidor responde |
| `GET` | `/` | Não | Entrega o painel web |
| `GET` | `/dashboard` | Não | Entrega o painel web |
| `GET` | `/assets/app.js` | Não | JavaScript do painel |
| `GET` | `/assets/styles.css` | Não | CSS do painel |
| `GET` | `/v1/dashboard` | Lojista | Contadores e volumes agregados |
| `GET` | `/v1/merchants/me` | Lojista | Identidade da loja autenticada |
| `GET` | `/v1/balances` | Lojista | Saldos disponíveis agrupados por moeda |
| `GET` | `/v1/payouts?limit=25` | Lojista | Lista repasses recentes |

`/health` é um endpoint de disponibilidade do processo; não verifica a saúde
de serviços externos porque não há integrações externas nesta versão.

### Lojistas

| Método | Rota | Auth | Descrição |
| --- | --- | --- | --- |
| `POST` | `/v1/merchants` | Admin | Cria lojista e emite sua API key |

Corpo:

```json
{"name":"Loja Exemplo"}
```

O header administrativo é `Authorization: Bearer $PAYMENT_ADMIN_TOKEN`.
Somente o campo `name` é aceito; o nome pode ter de 1 a 120 caracteres após
remoção de espaços nas extremidades.

### Checkouts e pagamentos

| Método | Rota | Auth | Descrição |
| --- | --- | --- | --- |
| `POST` | `/v1/checkouts` | Lojista | Cria checkout |
| `GET` | `/v1/checkouts?limit=25` | Lojista | Lista checkouts recentes |
| `GET` | `/v1/checkouts/{checkout_id}` | Lojista | Consulta um checkout |
| `POST` | `/v1/checkouts/{checkout_id}/payments` | Lojista | Simula pagamento |

O parâmetro de listagem `limit` aceita inteiros de 1 a 100. O padrão é 25.

Exemplo de criação:

```bash
curl -sS http://127.0.0.1:8080/v1/checkouts \
  -H "Authorization: Bearer $MERCHANT_API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: checkout-0001" \
  -d '{"amount_minor":1099,"currency":"BRL","description":"Pedido 0001"}'
```

Campos:

| Campo | Tipo | Obrigatório | Regra |
| --- | --- | --- | --- |
| `amount_minor` | inteiro | Sim | Maior que zero |
| `currency` | string | Sim | Três letras maiúsculas, por exemplo `BRL` |
| `description` | string | Não | Até 500 caracteres; padrão vazio |

O lojista é definido pela API key. Campos extras, inclusive `merchant_id`, são
rejeitados.

Para simular a tentativa, use o `id` do checkout:

```bash
curl -sS http://127.0.0.1:8080/v1/checkouts/CHECKOUT_ID/payments \
  -H "Authorization: Bearer $MERCHANT_API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: pagamento-0001" \
  -d '{"outcome":"approved"}'
```

`outcome` aceita exatamente `approved` ou `declined`. Um checkout permite uma
única tentativa. Uma tentativa recusada muda o checkout para `failed`; não há
reprocessamento ou retentativa neste MVP.

### Ledger

| Método | Rota | Auth | Descrição |
| --- | --- | --- | --- |
| `GET` | `/v1/ledger/{transaction_id}` | Lojista | Consulta lançamentos de pagamento, estorno ou repasse |

O `transaction_id` pode ser o identificador do pagamento, do estorno ou do repasse. O
endpoint retorna `{"entries":[...]}`; transações sem lançamentos (por exemplo,
pagamentos recusados) têm uma lista vazia.

### Estornos

| Método | Rota | Auth | Idempotência | Descrição |
| --- | --- | --- | --- | --- |
| `POST` | `/v1/payments/{payment_id}/refunds` | Lojista | Obrigatória | Cria estorno parcial ou total |

Corpo:

```json
{"amount_minor":500}
```

O pagamento precisa ter sido aprovado. O valor deve ser positivo e o acumulado
dos estornos não pode ultrapassar o valor original do checkout. Um estorno acima
do saldo restante retorna `409 Conflict`.

Exemplo:

```bash
curl -sS http://127.0.0.1:8080/v1/payments/PAYMENT_ID/refunds \
  -H "Authorization: Bearer $MERCHANT_API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: refund-0001" \
  -d '{"amount_minor":500}'
```

A resposta contém o ID do estorno, pagamento associado, valor, moeda, status e
`ledger_transaction_id`.

### Liquidação e repasses

| Método | Rota | Auth | Idempotência | Descrição |
| --- | --- | --- | --- | --- |
| `GET` | `/v1/balances` | Lojista | — | Consulta saldo disponível por moeda |
| `GET` | `/v1/payouts?limit=25` | Lojista | — | Lista repasses simulados recentes |
| `POST` | `/v1/payouts` | Lojista | Obrigatória | Registra repasse simulado |

O saldo disponível é calculado a partir do saldo líquido da conta de passivo do
lojista: pagamentos aprovados aumentam o valor devido, enquanto estornos e
repasses anteriores o reduzem. A consulta agrupa o saldo por moeda e não mistura
BRL, USD, EUR ou outras moedas.

Exemplo de consulta:

```bash
curl -sS http://127.0.0.1:8080/v1/balances \
  -H "Authorization: Bearer $MERCHANT_API_KEY"
```

Resposta ilustrativa:

```json
{
  "balances": [
    {"currency":"BRL","available_minor":9500}
  ]
}
```

Solicite um repasse com valor em unidades mínimas:

```bash
curl -sS http://127.0.0.1:8080/v1/payouts \
  -H "Authorization: Bearer $MERCHANT_API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: repasse-0001" \
  -d '{"amount_minor":2500,"currency":"BRL"}'
```

O backend valida o saldo dentro de uma transação de escrita. Se o valor
solicitado exceder o saldo naquela moeda, retorna `409 Conflict` e não grava
repasse nem lançamentos.

Um repasse aceito tem `status` igual a `simulated`: isso significa que o fluxo
foi registrado localmente, não que houve uma transferência bancária. A
idempotência impede que a repetição da mesma solicitação debite o saldo duas
vezes. O histórico é consultado com `GET /v1/payouts?limit=25`; o parâmetro
`limit` aceita de 1 a 100 registros.

### Eventos da outbox para webhooks

| Método | Rota | Auth | Descrição |
| --- | --- | --- | --- |
| `GET` | `/v1/webhooks/events?limit=50` | Lojista | Lista eventos pendentes |
| `POST` | `/v1/webhooks/events/{event_id}/ack` | Lojista | Confirma consumo de um evento |

O limite de consulta aceita de 1 a 100, com padrão 50. O corpo da confirmação
deve ser o objeto vazio `{}`:

```bash
curl -sS http://127.0.0.1:8080/v1/webhooks/events/EVENT_ID/ack \
  -X POST \
  -H "Authorization: Bearer $MERCHANT_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{}'
```

Eventos gerados:

| `event_type` | Produzido quando |
| --- | --- |
| `payment.approved` | Pagamento simulado aprovado |
| `payment.declined` | Pagamento simulado recusado |
| `payment.refunded` | Estorno parcial ou total registrado |
| `payout.simulated` | Repasse simulado registrado |

O evento inclui `id`, `type`, `created_at` e `data`. A outbox é persistida na
mesma transação de negócio, isolada por lojista e mantém eventos pendentes até
serem confirmados. O consumidor pode repetir a confirmação; o estado final
permanece `acknowledged`.

**Atenção:** a implementação atual usa polling e confirmação. Não há assinatura
HMAC, URL configurável por lojista, envio HTTP automático, retentativas
exponenciais ou dead-letter queue nesta versão.

### Conciliação

| Método | Rota | Auth | Idempotência | Descrição |
| --- | --- | --- | --- | --- |
| `POST` | `/v1/reconciliation/import` | Lojista | Obrigatória | Importa até 1000 registros |
| `GET` | `/v1/reconciliation/imports/{import_id}` | Lojista | — | Consulta resultado e itens |

Formato JSON:

```json
{
  "records": [
    {
      "reference": "sim_REFERENCIA",
      "amount_minor": 1099,
      "currency": "BRL"
    }
  ]
}
```

Cada registro exige exatamente `reference`, `amount_minor` e `currency`:

- `reference`: string não vazia de até 128 caracteres.
- `amount_minor`: inteiro maior que zero.
- `currency`: código de três letras maiúsculas.
- `records`: lista com pelo menos um item e no máximo 1000 itens.

O sistema cruza a referência com `provider_reference` de pagamentos aprovados
daquela loja e compara valor e moeda.

| Resultado | Significado |
| --- | --- |
| `matched` | Referência, valor e moeda correspondem |
| `mismatch` | Referência encontrada, mas valor ou moeda difere |
| `unmatched` | Não foi encontrado pagamento aprovado para a referência |
| `duplicate` | A referência aparece mais de uma vez no mesmo lote |

Exemplo:

```bash
curl -sS http://127.0.0.1:8080/v1/reconciliation/import \
  -H "Authorization: Bearer $MERCHANT_API_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: extrato-2026-01-15" \
  -d '{"records":[{"reference":"sim_REFERENCIA","amount_minor":1099,"currency":"BRL"}]}'
```

Use o `id` da resposta para buscar o relatório:

```bash
curl -sS http://127.0.0.1:8080/v1/reconciliation/imports/IMPORT_ID \
  -H "Authorization: Bearer $MERCHANT_API_KEY"
```

O painel oferece o mesmo fluxo por linhas CSV sem cabeçalho:

```text
sim_REFERENCIA,1099,BRL
sim_OUTRA_REFERENCIA,2500,BRL
```

Este importador recebe linhas JSON já analisadas pelo backend ou conteúdo CSV
colado na interface. Não lê arquivos bancários proprietários, CNAB, OFX ou
formatos específicos de adquirentes.

## Fluxos de negócio

### Checkout e pagamento aprovado

1. Um lojista autenticado envia `POST /v1/checkouts`.
2. O servidor valida valor, moeda, descrição e `Idempotency-Key`.
3. O checkout é gravado com status `created`.
4. O lojista envia `POST /v1/checkouts/{id}/payments`.
5. O resultado de simulação é persistido como aprovado ou recusado.
6. Se aprovado, o checkout muda para `paid` e os lançamentos são gravados.
7. Um evento `payment.approved` é adicionado à outbox na mesma transação.
8. A resposta idempotente fica persistida junto com os dados do pagamento.

O uso de `BEGIN IMMEDIATE` serializa operações de escrita relevantes no
SQLite. A validação de estado, criação do pagamento, ledger, evento e
idempotência são concluídos dentro da mesma transação de banco.

### Pagamento recusado

1. O checkout deve estar em `created`.
2. A simulação `declined` grava o resultado do pagamento.
3. O checkout passa para `failed`.
4. Nenhuma linha é criada no ledger.
5. O evento `payment.declined` é armazenado na outbox.

O modelo permite apenas uma tentativa por checkout. Não existe retentativa
inteligente, roteamento multiadquirente ou recuperação de falha de provedor.

### Estorno

1. O lojista escolhe um pagamento aprovado.
2. O servidor calcula o saldo reembolsável dentro da transação de escrita.
3. O estorno é recusado se ultrapassar esse saldo.
4. O estorno e dois lançamentos de ledger são gravados atomicamente.
5. O evento `payment.refunded` também é persistido na outbox.

A verificação transacional evita que duas solicitações simultâneas reembolsem
mais que o total aprovado, desde que todas as escritas usem o mesmo banco SQLite.

### Repasse simulado

1. A API calcula o saldo líquido do lojista para cada moeda.
2. O lojista solicita valor e moeda em `POST /v1/payouts`.
3. A validação de saldo e a gravação são feitas sob a mesma transação de escrita.
4. O repasse reduz o passivo devido ao lojista por meio de lançamentos balanceados.
5. Um evento `payout.simulated` é criado e a resposta idempotente é persistida.

Pagamentos aprovados aumentam o saldo disponível; estornos e repasses anteriores
o diminuem. A operação não transfere dinheiro: `simulated` representa somente o
fluxo local de liquidação.

### Conciliação

1. O lojista envia os registros do extrato com uma chave idempotente.
2. O servidor valida o lote inteiro antes de iniciar a gravação.
3. Cada linha é comparada com um pagamento aprovado do mesmo lojista.
4. Os totais e os itens são persistidos juntos.
5. O lojista consulta o resultado por ID de importação.

## Persistência e modelo de dados

### Arquivo de banco

SQLite é criado e inicializado automaticamente por `PaymentStore`. Defina um
caminho explícito para persistir os dados fora do diretório de trabalho:

```bash
mkdir -p "$HOME/.local/share/enterprise-payments"
export PAYMENT_DATABASE="$HOME/.local/share/enterprise-payments/payments.sqlite3"
```

O SQLite não exige serviço separado. Cada operação abre sua própria conexão,
habilita `foreign_keys` e define timeout para lock. A aplicação executa
`CREATE TABLE IF NOT EXISTS` ao iniciar.

### Tabelas

| Tabela | Finalidade |
| --- | --- |
| `merchants` | Identidade do lojista e hash da API key |
| `checkouts` | Valor, moeda, descrição e estado do checkout |
| `payments` | Tentativa simulada e referência do provedor fictício |
| `ledger_entries` | Lançamentos contábeis de débito e crédito |
| `payouts` | Repasses simulados realizados para o lojista |
| `idempotency_keys` | Hash da entrada e resposta estável por operação |
| `refunds` | Estornos parciais ligados a pagamento e lojista |
| `webhook_events` | Eventos pendentes ou confirmados da outbox |
| `reconciliation_imports` | Resumo e contadores de cada lote importado |
| `reconciliation_items` | Resultado de conciliação de cada linha |

As tabelas de domínio usam UUIDs para identificadores externos. `ledger_entries`
usa uma chave sequencial interna e associa a transação por `transaction_id`.
Esse campo pode apontar para um pagamento, estorno ou repasse.

### Ledger de partidas dobradas

Para um pagamento aprovado de 1099 BRL:

| Conta | Lado | Valor |
| --- | --- | ---: |
| `asset:processor-clearing:BRL` | `debit` | 1099 |
| `liability:merchant:{merchant_id}:BRL` | `credit` | 1099 |

Para um estorno de 500 BRL:

| Conta | Lado | Valor |
| --- | --- | ---: |
| `liability:merchant:{merchant_id}:BRL` | `debit` | 500 |
| `asset:processor-clearing:BRL` | `credit` | 500 |

Para um repasse simulado de 2500 BRL:

| Conta | Lado | Valor |
| --- | --- | ---: |
| `liability:merchant:{merchant_id}:BRL` | `debit` | 2500 |
| `asset:processor-clearing:BRL` | `credit` | 2500 |

Cada pagamento aprovado, estorno ou repasse cria dois lançamentos de igual
valor. Pagamento recusado não cria lançamentos. A interface de consulta permite
inspecionar os lançamentos pelo ID da transação.

### Backup e disponibilidade

O banco local não replica dados e não fornece failover. Mantenha backups fora
do diretório do processo e valide periodicamente a restauração. Para ambientes
mais avançados, considere migrar para PostgreSQL e adotar migrações versionadas,
backup gerenciado e monitoramento do banco.

Não copie o arquivo SQLite enquanto a aplicação está escrevendo sem seguir um
procedimento consistente de backup. Para desenvolvimento simples, pare o
processo antes de copiar o arquivo.

## Testes e validação

Execute os testes de integração:

```bash
python -m unittest discover -s tests -v
```

Verifique a sintaxe dos módulos Python e do JavaScript:

```bash
python -m compileall -q payment_platform tests
node --check frontend/app.js
```

Os testes criam um banco temporário e um servidor HTTP em uma porta local
temporária. Os cenários cobrem:

- Provisionamento de lojista e rejeição de credenciais administrativas ausentes.
- Autenticação de API key e isolamento entre lojistas.
- Checkout e pagamento aprovado com ledger balanceado.
- Repetição idempotente de operações e conflito quando o conteúdo diverge.
- Pagamento recusado sem lançamentos no ledger.
- Estorno parcial, replay idempotente e bloqueio de valor acima do saldo.
- Saldo por moeda, repasse idempotente e rejeição de saldo insuficiente.
- Persistência, isolamento e confirmação de eventos da outbox.
- Conciliação de linhas correspondentes, divergentes, desconhecidas e duplicadas.
- Entrega dos assets do painel com cabeçalhos de segurança.

## Segurança e privacidade

### Controles incluídos

- API keys de lojista são geradas com entropia criptográfica e armazenadas como
  hash SHA-256.
- O segredo administrativo não é embutido no repositório.
- A autenticação usa `Authorization: Bearer`.
- As operações de lojista são filtradas pelo ID associado à credencial.
- O backend usa parâmetros SQL para consultas e gravações.
- O tamanho do corpo HTTP é limitado a 16 KiB.
- As rotas JSON definem `X-Content-Type-Options: nosniff` e `Cache-Control:
  no-store`.
- O painel é servido com Content Security Policy e constrói conteúdo dinâmico
  com `textContent` em vez de interpretar dados do lojista como HTML.
- Os assets são locais e não dependem de terceiros.

### Controles que ainda faltam

O projeto é uma base de desenvolvimento, não um sistema de produção. Ele ainda
precisa de uma revisão de segurança abrangente e não inclui:

- TLS, proxy reverso ou certificados.
- Rate limiting, WAF, proteção contra abuso ou bloqueio de credenciais.
- Rotação, revogação e expiração de API keys.
- Usuários, sessões, RBAC, MFA ou trilha de auditoria administrativa.
- Criptografia de banco em repouso ou gestão de chaves por KMS.
- Webhook push assinado, allowlist de destinos e retentativas com DLQ.
- Segregação de rede, secrets manager e hardening de host.
- Auditoria de conformidade, política de retenção ou resposta a incidentes.
- Controles necessários para armazenar ou processar dados de cartão.

Não use dados pessoais ou financeiros reais neste repositório. Não substitua o
aviso de simulação por uma alegação de conformidade PCI.

## Limites conhecidos

- O processamento é simulado; não há Stripe, Adyen, Cielo, Rede, Pix/SPI/DICT ou
  integração bancária.
- O servidor é `http.server`, apropriado para desenvolvimento, não um servidor
  de aplicação de produção.
- O SQLite funciona como banco local de uma instância; não há cluster, réplica
  ou particionamento.
- Cada checkout aceita uma tentativa; captura, cancelamento e retentativa não
  estão implementados.
- A outbox expõe polling e confirmação; não realiza chamadas HTTP externas.
- O importador de conciliação opera sobre registros normalizados, não interpreta
  arquivos bancários ou padrões CNAB.
- Repasses são simulados e não transferem fundos. Split de pagamento,
  antecipação, cobrança recorrente e gestão de chargebacks não estão
  implementados.
- Não há microserviços distribuídos, Kafka, Kubernetes, Terraform, observabilidade
  distribuída nem auto-scaling.
- Não há suite de browser automatizada nem frontend framework.

## Próximas etapas

Uma evolução segura pode ser feita em incrementos independentes:

1. Migrar persistência para PostgreSQL com migrações de esquema versionadas.
2. Separar módulos de domínio e camadas HTTP, persistência e integração.
3. Adicionar um dispatcher de webhooks com assinatura HMAC, retries com backoff,
   limites de destino, timeout e DLQ.
4. Integrar uma instituição de pagamento em ambiente sandbox para processar
   repasses; manter adaptador separado e idempotência de ponta a ponta.
5. Implementar autenticação administrativa real, rotação de chaves e permissões.
6. Construir importadores de extrato específicos, com arquivos de exemplo e
   tratamento de duplicatas entre importações.
7. Adicionar testes de concorrência, testes de navegador e verificações de carga.
8. Preparar deployment com TLS, secrets management, métricas e alertas.
9. Fazer análise de risco, privacidade e conformidade antes de processar dados
   reais.

Cada etapa exige decisões de operação, segurança e conformidade. A presença de
pastas, serviços-base ou código de demonstração não equivale a uma plataforma
financeira pronta para produção.

## Solução de problemas

### `Address already in use`

Outra aplicação já está usando a porta configurada. Escolha outra antes de
iniciar:

```bash
export PAYMENT_API_PORT="8081"
python -m payment_platform
```

### `401` ao criar lojista

Confirme que `PAYMENT_ADMIN_TOKEN` foi definido no processo do servidor e envie
exatamente o mesmo valor no header Bearer. Não confunda essa credencial com a
API key do lojista.

### `401` em uma rota de lojista

Envie `Authorization: Bearer ep_test_...` com a chave completa recebida no
provisionamento. A API key não pode ser recuperada do banco; se perdida, este
MVP não tem rota de rotação. Recrie o lojista para um ambiente descartável ou
implemente rotação antes de usar em qualquer ambiente persistente.

### `409` ao repetir uma operação

Uma chave idempotente foi usada anteriormente com outro conteúdo ou o estado do
recurso já não permite a operação. Reutilize a chave original somente para
repetir a mesma requisição. Para uma operação nova, gere uma chave nova.

### `database is locked`

Confirme que o diretório e o arquivo são acessíveis, evite abrir o mesmo banco
com ferramentas que escrevem em paralelo e encerre processos de teste antigos.
O backend aplica timeout, mas SQLite continua sendo um banco local de escritor
concorrente limitado.

### Painel em branco ou sem dados

Confirme que o servidor está em execução, use `/dashboard`, confira a chave da
loja e verifique a aba de rede do navegador. A API precisa responder a
`/v1/merchants/me`, `/v1/dashboard` e `/v1/checkouts`.

## Licença e uso

Este repositório não declara por si só certificação financeira, autorização
regulatória ou permissão para processar cartões. Atualmente não há arquivo
`LICENSE` neste repositório; defina uma licença apropriada antes de redistribuir
o projeto. Faça também a avaliação jurídica e de segurança necessária antes de
qualquer implantação.
