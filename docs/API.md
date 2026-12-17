# Referência da API

A documentação interativa gerada pelo FastAPI fica disponível em `/docs` quando o backend está em execução.

## Autenticação

As rotas de lojista exigem o cabeçalho `X-API-Key`. As rotas administrativas exigem `X-Admin-API-Key`.

As credenciais padrão são destinadas somente ao ambiente local de demonstração.

## Endpoints

| Método | Caminho | Finalidade | Autenticação |
|---|---|---|---|
| GET | `/health` | Verificar disponibilidade da API | Não |
| GET | `/` | Consultar informações básicas | Não |
| POST | `/api/v1/admin/merchants` | Criar lojista e emitir chave | Administrativa |
| POST | `/api/v1/admin/merchants/{id}/disable` | Desativar lojista | Administrativa |
| POST | `/api/v1/checkouts` | Criar checkout | Lojista |
| GET | `/api/v1/checkouts` | Listar checkouts do lojista | Lojista |
| POST | `/api/v1/checkouts/{checkout_id}/payments` | Simular pagamento | Lojista |
| POST | `/api/v1/webhooks/endpoints` | Cadastrar destino de eventos | Lojista |
| GET | `/api/v1/webhooks/endpoints` | Listar destinos cadastrados | Lojista |
| GET | `/api/v1/webhooks/deliveries` | Consultar eventos na fila de saída | Lojista |

## Criar checkout

Exemplo de corpo:

```json
{
  "amount_minor": 12990,
  "currency": "BRL",
  "description": "Pedido de demonstração"
}
```

O valor é informado em centavos. O endpoint valida valores positivos e limita o tamanho da descrição.

## Simular pagamento

Corpo permitido:

```json
{
  "outcome": "approved"
}
```

O campo `outcome` aceita `approved` ou `declined`. O resultado é inteiramente simulado.

Para repetir uma chamada sem duplicar o pagamento, envie `Idempotency-Key` com uma chave entre 8 e 128 caracteres. A chave é única por lojista. Uma reutilização incompatível retorna HTTP 409.

## Códigos de resposta relevantes

- `201`: recurso criado.
- `200`: operação concluída.
- `401`: credencial ausente, inválida ou desativada.
- `404`: checkout ou lojista não encontrado.
- `409`: conflito de estado ou chave de idempotência reutilizada.
- `422`: dados de entrada inválidos.

## Eventos de webhook em modo de demonstração

Ao criar um checkout ou simular um pagamento, a API registra um evento pendente para cada destino habilitado do lojista. Os eventos ficam armazenados para consulta em `GET /api/v1/webhooks/deliveries`. Esta versão implementa somente a caixa de saída (outbox): não realiza chamadas HTTP para os destinos, não possui trabalhador de entrega e não faz retentativas automáticas. O segredo é emitido uma única vez e armazenado como hash; a assinatura HMAC será utilizada quando o mecanismo de entrega for implementado.

Esta API não é uma integração de pagamentos reais e não deve receber dados de cartão.
