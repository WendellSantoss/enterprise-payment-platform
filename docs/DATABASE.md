# Modelo de dados

Entidades mapeadas: merchants, customers, checkouts, payments, ledger_entries, webhook_endpoints, webhook_deliveries e audit_logs.

Valores monetários são armazenados em unidades mínimas inteiras. Identificadores públicos são UUIDs. O ledger usa lançamentos debit/credit. A aplicação de sandbox cria o esquema automaticamente em desenvolvimento; migrações versionadas devem ser usadas em ambientes controlados.

O ledger e as políticas multi-tenant precisam de testes adicionais antes de qualquer uso além de sandbox.
