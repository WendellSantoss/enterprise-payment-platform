# Guia de contribuição

## Organização

Mantenha cada responsabilidade no diretório correspondente:

- Backend: rotas, dependências, modelos, esquemas e migrações em módulos separados.
- Frontend: componentes, páginas, serviços, tipos e utilitários separados.
- Testes: próximos ao domínio testado, sem misturar testes do MVP legado com a API full stack.
- Documentação: guias e decisões técnicas em `docs/`.

## Padrões

- Escreva documentação, títulos e descrições de Pull Requests em português.
- Prefira nomes de variáveis e funções em português nos módulos novos, mantendo compatibilidade dos contratos HTTP já publicados.
- Não altere nomes de campos ou caminhos da API sem documentar a mudança e atualizar os testes.
- Não armazene segredos, tokens ou dados de cartão no repositório.
- Toda alteração de estrutura do banco deve ter migração Alembic.
- Toda funcionalidade nova deve incluir testes automatizados.

## Verificações antes de abrir uma Pull Request

Backend:

```bash
cd backend
PYTHONPATH=. pytest tests -q
```

Frontend:

```bash
cd frontend
npm test
npm run build
```

Descreva na Pull Request o objetivo, alterações, testes executados, limitações e riscos. Não marque a PR como pronta enquanto as verificações estiverem pendentes.
