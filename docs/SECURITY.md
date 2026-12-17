# Segurança e limites

Este repositório é um laboratório de engenharia de software. Não processa dinheiro real, não recebe nem armazena PAN/CVV, não integra adquirentes e não possui certificação PCI DSS. Os estados de pagamento são simulações.

A API full stack permite provisionar lojistas por um endpoint administrativo protegido por `X-Admin-API-Key`. Cada lojista recebe uma chave de sandbox exibida somente na criação; a API armazena o hash SHA-256 e permite desativar o lojista. O dashboard local continua usando a credencial global de demonstração, disponível somente no ambiente development.

As chaves padrão `dev-sandbox-key` e `dev-admin-key` são públicas e servem exclusivamente para desenvolvimento local. Antes de qualquer exposição pública, implemente autenticação administrativa real, armazenamento de segredos em cofre, rotação/revogação individual de credenciais, RBAC, HTTPS, rate limiting, proteção contra abuso, auditoria de acesso administrativo e testes de segurança. Também são necessários testes de concorrência para idempotência e observabilidade operacional.
