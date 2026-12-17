# Modelo de dados

Entidades mapeadas: merchants, customers, checkouts, payments, ledger_entries, webhook_endpoints, webhook_deliveries e audit_logs.

Valores monetários são armazenados em unidades mínimas inteiras. Identificadores públicos são UUIDs. O ledger usa lançamentos debit/credit. O backend versiona a estrutura do banco com Alembic; a migration inicial está em `backend/alembic/versions/`.

## Idempotência

A tabela `payments` armazena `merchant_id` e `idempotency_key`, com restrição única composta. Isso limita a reutilização de uma chave ao mesmo lojista e permite retornar o resultado original em tentativas repetidas. A chave é opcional na API de sandbox.

O ledger e as políticas multi-tenant precisam de testes adicionais antes de qualquer uso além de sandbox.
