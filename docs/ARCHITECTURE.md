# Arquitetura da plataforma

O repositório preserva o MVP original em Python/SQLite (`payment_platform/`) e mantém a aplicação full stack em módulos independentes.

## Visão geral

```mermaid
flowchart TD
  Operador[Pessoa usuária] --> Interface[Interface React]
  Interface --> Cliente[Serviço HTTP]
  Cliente --> API[API FastAPI]
  API --> Autenticacao[Dependências de autenticação]
  API --> Servicos[Rotas e regras de aplicação]
  Servicos --> ORM[SQLAlchemy]
  ORM --> Banco[(PostgreSQL)]
  Servicos --> Auditoria[Registro de auditoria]
```

## Organização do backend

- `app/api/dependencies.py`: autenticação de lojistas e administradores.
- `app/api/routes/`: endpoints separados por domínio.
- `app/core/`: configurações e variáveis de ambiente.
- `app/db/`: conexão, sessão e metadados do banco.
- `app/models/`: entidades persistidas.
- `app/schemas/`: validação de entrada e saída.
- `app/services/`: serviços de domínio, como registro de eventos na caixa de saída.
- `alembic/`: histórico de migrações.
- `tests/`: testes da API e integração com o banco.

## Organização do frontend

- `src/components/`: componentes reutilizáveis da interface.
- `src/pages/`: páginas e composição das telas.
- `src/services/`: comunicação HTTP com o backend.
- `src/types/`: tipos compartilhados do TypeScript.
- `src/utils/`: funções utilitárias, como formatação monetária.
- `src/styles.css`: estilos globais.

## Fluxos principais

1. O painel envia uma chave de sandbox no cabeçalho `X-API-Key`.
2. A API identifica o lojista e limita a consulta aos seus próprios checkouts.
3. A criação de checkout registra o evento de auditoria.
4. A simulação de pagamento atualiza o estado do checkout.
5. Pagamentos aprovados geram lançamentos de débito e crédito no livro-razão.
6. A chave `Idempotency-Key` permite reconhecer repetições da mesma solicitação.

## Decisões e limites

A arquitetura é um monólito modular para facilitar execução, estudo e evolução. O provisionamento administrativo usa uma chave compartilhada de demonstração; não representa uma solução de identidade administrativa para produção. A idempotência possui restrição única no banco, mas ainda requer tratamento específico de conflitos concorrentes. Não existe processamento de dinheiro real.
