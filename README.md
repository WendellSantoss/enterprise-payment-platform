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

O container do backend aplica as migrations Alembic antes de iniciar a API.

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
PYTHONPATH=. alembic upgrade head
PYTHONPATH=. pytest tests -q
```

O CI executa migrations em PostgreSQL 16, testes do backend e build do frontend em cada push/PR.

## Idempotência de pagamentos

O endpoint `POST /api/v1/checkouts/{checkout_id}/payments` aceita o header opcional `Idempotency-Key` (8 a 128 caracteres). Repetir a mesma solicitação com a mesma chave e lojista retorna o pagamento já criado, sem duplicar lançamentos no ledger. Reutilizar a chave com outro checkout ou resultado retorna HTTP 409. Sem a chave, a proteção existente contra pagar um checkout encerrado continua retornando HTTP 409.

## Estrutura

```text
backend/       API, configuração, modelos SQLAlchemy, Alembic e testes
frontend/      dashboard React/TypeScript
database/      notas do modelo relacional
docs/          arquitetura e segurança
payment_platform/ MVP original preservado
tests/         testes do MVP original
```

## Limitações conhecidas

A aplicação full stack permanece uma base de sandbox. A chave de API é uma credencial única de demonstração, não há cadastro real de lojistas, worker de webhooks, reembolsos, conciliação, RBAC, rate limiting ou observabilidade. A idempotência na API reduz repetições de chamadas, mas ainda requer testes de concorrência e tratamento operacional antes de qualquer uso além do sandbox. Não implante em produção.
