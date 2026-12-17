# Arquitetura

O repositório mantém o MVP Python/SQLite em `payment_platform/` e adiciona uma aplicação full stack em `backend/` e `frontend/`.

```mermaid
flowchart LR
  U[Operador] --> FE[React Dashboard]
  FE --> API[FastAPI]
  API --> ORM[SQLAlchemy]
  ORM --> DB[(PostgreSQL)]
```

## Backend
FastAPI, Pydantic, SQLAlchemy 2 e PostgreSQL. Rotas, configuração, sessão de banco, modelos e schemas separados. A API exige `X-API-Key` e filtra checkouts pelo lojista associado à chave configurada.

## Frontend
React + TypeScript + Vite. Dashboard para criar checkouts, consultar atividade e simular resultados.

## Limitações
A chave única configurada é adequada apenas ao ambiente local de demonstração. Para uso multi-tenant real, cada lojista precisa de credencial individual, rotação e revogação, RBAC e testes de isolamento.
