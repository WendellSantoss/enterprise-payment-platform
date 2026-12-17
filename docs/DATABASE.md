# Modelo de dados

O PostgreSQL mantém as entidades da aplicação full stack. Os nomes físicos das tabelas permanecem em inglês para manter consistência com os modelos e com o código.

| Tabela | Responsabilidade |
|---|---|
| `merchants` | Lojistas e credenciais de acesso |
| `customers` | Clientes vinculados a um lojista |
| `checkouts` | Solicitações de pagamento |
| `payments` | Resultados simulados de pagamentos |
| `ledger_entries` | Lançamentos contábeis |
| `webhook_endpoints` | Endereços cadastrados para eventos futuros |
| `webhook_deliveries` | Histórico/fila de entregas de eventos |
| `audit_logs` | Registro de ações relevantes |

## Regras de persistência

- Valores monetários são armazenados como inteiros na menor unidade da moeda (por exemplo, centavos).
- Identificadores públicos de checkouts e pagamentos são UUIDs.
- Cada checkout pertence a um lojista.
- As consultas da API filtram os registros pelo lojista autenticado.
- A tabela `payments` armazena `merchant_id` e `idempotency_key`, com restrição única composta.
- Pagamentos aprovados geram dois lançamentos de mesmo valor: débito e crédito.
- A estrutura é versionada com Alembic; a migração inicial está em `backend/alembic/versions/`.

## Migrações

Aplicar as migrações:

```bash
cd backend
PYTHONPATH=. alembic upgrade head
```

Consultar a versão aplicada:

```bash
PYTHONPATH=. alembic current
```

O uso de `Base.metadata.create_all` fica restrito a testes e desenvolvimento; alterações estruturais devem ser registradas por migrações.

## Idempotência

Uma chave é única por lojista. Quando uma solicitação repetida corresponde ao mesmo checkout e ao mesmo resultado, a API retorna o pagamento original. Reutilizar a chave com dados incompatíveis retorna HTTP 409. Testes de concorrência e recuperação de conflito de unicidade ainda são necessários.
