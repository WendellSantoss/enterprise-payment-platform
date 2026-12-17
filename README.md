# Enterprise Payment Platform

Repositório com duas implementações independentes para fins educacionais:

- **MVP original**: API Python/SQLite em `payment_platform/`, com autenticação de lojistas, idempotência e ledger.
- **Aplicação full stack**: FastAPI + SQLAlchemy + PostgreSQL em `backend/` e dashboard React + TypeScript em `frontend/`.

> **Sandbox:** nenhum componente processa pagamentos reais, integra adquirentes ou recebe dados de cartão. Não envie PAN/CVV. Os estados de pagamento são simulados.

## Subir a aplicação full stack

Requer Docker e Docker Compose.

```bash
cp .env.example .env
docker compose up --build
```

- Dashboard: http://localhost:5173
- API: http://localhost:8000
- OpenAPI/Swagger: http://localhost:8000/docs
- Health: http://localhost:8000/health

A chave padrão `dev-sandbox-key` é exclusivamente local. Configure uma chave própria em `.env`; não publique segredos nem use essa configuração em produção.

## Testes

MVP legado:

```bash
python -m unittest discover -s tests -v
```

Backend full stack:

```bash
cd backend
pip install -r requirements.txt
PYTHONPATH=. pytest tests -q
```

O CI executa testes do backend e build do frontend em cada push/PR.

## Estrutura

```text
backend/       API, configuração, modelos SQLAlchemy e schemas
frontend/      dashboard React/TypeScript
database/      notas do modelo relacional
docs/          arquitetura e segurança
payment_platform/ MVP original preservado
tests/         testes do MVP original
```

## Limitações conhecidas

A aplicação full stack é uma base de sandbox. A chave de API é uma credencial única de demonstração, não há cadastro real de lojistas, idempotência na API nova, worker de webhooks, reembolsos, conciliação, RBAC, rate limiting ou observabilidade. A criação automática do schema é permitida apenas em desenvolvimento. Não implante em produção.
