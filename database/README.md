# Banco de dados

A aplicação full stack utiliza PostgreSQL 16. Os modelos SQLAlchemy estão em `backend/app/models/entities.py`, e as migrações ficam em `backend/alembic/versions/`.

## Persistência local

O Docker Compose cria o volume `postgres_data` para preservar os dados entre reinicializações.

Para iniciar os serviços:

```bash
docker compose up --build
```

Para apagar os dados locais e recriar o banco:

```bash
docker compose down -v
```

> O comando de remoção apaga permanentemente o volume local do banco. Use somente quando desejar reiniciar o ambiente de demonstração.
