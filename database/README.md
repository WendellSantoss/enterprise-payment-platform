# Banco de dados

A aplicação full stack usa PostgreSQL 16. Os modelos SQLAlchemy estão em `backend/app/models/entities.py`. O volume Docker `postgres_data` persiste os dados de demonstração. Para apagar o banco local: `docker compose down -v`.
