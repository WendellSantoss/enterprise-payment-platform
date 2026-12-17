# Plataforma de Pagamentos Corporativos

Projeto educacional de engenharia de software que reúne um MVP original em Python/SQLite e uma aplicação full stack com API, interface web e PostgreSQL.

> **Ambiente de demonstração:** nenhum pagamento real é processado. A aplicação não se conecta a adquirentes e não recebe nem armazena dados de cartão. Não informe PAN ou CVV.

## Tecnologias

| Camada | Tecnologias |
|---|---|
| Backend | Python 3.12, FastAPI, Pydantic, SQLAlchemy |
| Banco de dados | PostgreSQL 16, Alembic |
| Frontend | React, TypeScript, Vite |
| Infraestrutura local | Docker, Docker Compose |
| Qualidade | Pytest, Vitest, GitHub Actions |

## Executar localmente

Requisitos: Docker e Docker Compose.

```bash
cp .env.example .env
docker compose up --build
```

Endereços locais:

- Interface web: http://localhost:5173
- API: http://localhost:8000
- Documentação interativa: http://localhost:8000/docs
- Verificação de saúde: http://localhost:8000/health

O backend aplica as migrações Alembic antes de iniciar. As chaves padrão `dev-sandbox-key` e `dev-admin-key` são públicas e destinadas exclusivamente ao ambiente local. Substitua-as no arquivo `.env` e nunca publique credenciais.

## Funcionalidades disponíveis

- Cadastro administrativo de lojistas com emissão de chave de sandbox.
- Desativação de credenciais de lojistas.
- Isolamento de checkouts por lojista.
- Criação e consulta de checkouts.
- Simulação de pagamentos aprovados e recusados.
- Idempotência opcional por meio do cabeçalho `Idempotency-Key`.
- Lançamentos de débito e crédito para pagamentos aprovados.
- Registro de auditoria.
- Cadastro de destinos de webhook e registro de eventos pendentes em uma caixa de saída (outbox), sem envio HTTP automático.
- Painel web com indicadores e atividade recente.

## Organização do repositório

```text
.
├── backend/
│   ├── alembic/                 # Migrações do banco
│   ├── app/
│   │   ├── api/
│   │   │   ├── dependencies.py  # Autenticação e dependências
│   │   │   └── routes/          # Rotas por domínio
│   │   ├── core/                # Configurações
│   │   ├── db/                  # Conexão e sessão
│   │   ├── models/              # Entidades SQLAlchemy
│   │   └── schemas/             # Validação de dados
│   ├── tests/                   # Testes da API
│   └── Dockerfile
├── frontend/
│   └── src/
│       ├── components/          # Componentes reutilizáveis
│       ├── pages/               # Páginas da aplicação
│       ├── services/            # Comunicação com a API
│       ├── types/               # Tipos TypeScript
│       └── utils/               # Funções utilitárias
├── database/                    # Documentação do banco
├── docs/                        # Arquitetura e segurança
├── payment_platform/            # MVP original preservado
├── tests/                       # Testes do MVP original
├── .github/workflows/           # Integração contínua
└── docker-compose.yml
```

## Testes e validações

MVP original:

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

Frontend:

```bash
cd frontend
npm install
npm test
npm run build
```

A integração contínua executa as migrações em PostgreSQL 16, os testes automatizados do backend, os testes do frontend e a compilação de produção.

## Credenciais e lojistas

O endpoint administrativo `POST /api/v1/admin/merchants` cria um lojista e retorna uma chave `ep_test_...` uma única vez. A chave deve ser enviada no cabeçalho `X-API-Key`. O endpoint `POST /api/v1/admin/merchants/{id}/disable` desativa a credencial. Ambos exigem `X-Admin-API-Key`.

## Idempotência

O endpoint `POST /api/v1/checkouts/{checkout_id}/payments` aceita o cabeçalho opcional `Idempotency-Key`, com 8 a 128 caracteres. Repetir a mesma solicitação com a mesma chave e lojista retorna o pagamento original. Reutilizar a chave com outro checkout ou resultado retorna HTTP 409.

## Limitações conhecidas

A aplicação permanece um ambiente de demonstração. A chave administrativa é compartilhada e não representa autenticação administrativa de produção. Ainda faltam controle de acesso por papéis, rotação avançada de chaves, execução automática e assinatura HMAC de webhooks, reembolsos, conciliação, limitação de requisições, observabilidade e testes de concorrência. Não implante em produção.
