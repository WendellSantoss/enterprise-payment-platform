# Segurança e limites da aplicação

Este repositório é um laboratório de engenharia de software. Não processa dinheiro real, não se conecta a adquirentes, não recebe nem armazena número de cartão ou código de segurança e não possui certificação PCI DSS. Todos os resultados de pagamento são simulados.

## Controles existentes

- A API exige a chave `X-API-Key` para operações de lojista.
- Cada lojista provisionado recebe uma chave aleatória de sandbox.
- A aplicação armazena o hash SHA-256 da chave, não o valor original.
- As consultas de checkout são filtradas pelo lojista autenticado.
- O acesso pode ser desativado pelo endpoint administrativo.
- A chave de idempotência tem restrição única por lojista no banco.
- Ações de criação e desativação de lojistas são registradas para auditoria.
- Eventos de checkout e pagamento são registrados em uma caixa de saída (outbox) por lojista.
- O segredo do destino de webhook é exibido somente no cadastro e armazenado como hash.

## Configuração local

As chaves padrão `dev-sandbox-key` e `dev-admin-key` são públicas e servem somente para desenvolvimento local. Não as utilize em ambientes compartilhados ou publicados. Configure valores próprios no arquivo `.env` e não versione segredos.

## Itens necessários antes de qualquer uso real

- Identidade administrativa robusta, autenticação multifator e autorização por papéis.
- Cofre de segredos e rotação individual de credenciais.
- HTTPS obrigatório, limitação de requisições e proteção contra abuso.
- Política de retenção, privacidade, auditoria e monitoramento.
- Tratamento transacional de conflitos concorrentes na idempotência.
- Testes de segurança, revisão independente e plano de resposta a incidentes.
- Integração certificada com provedores de pagamento e avaliação de requisitos regulatórios.

A caixa de saída ainda não envia requisições HTTP, não assina mensagens HMAC e não executa retentativas. O segredo de webhook ainda não participa de um fluxo de entrega. A aplicação não deve ser implantada em produção nem utilizada para dados financeiros reais.
