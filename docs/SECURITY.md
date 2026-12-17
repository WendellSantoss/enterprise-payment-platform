# Segurança e limites

Este repositório é um laboratório de engenharia de software. Não processa dinheiro real, não recebe nem armazena PAN/CVV, não integra adquirentes e não possui certificação PCI DSS. Os estados de pagamento são simulações.

A API full stack exige uma chave de sandbox em `X-API-Key`. O valor padrão é público e serve somente para desenvolvimento local. A idempotência de pagamentos é opcional e limitada à chave e ao lojista de demonstração configurado.

Antes de qualquer exposição pública, implemente credenciais individuais por lojista, armazenamento seguro de hashes, rotação/revogação, autorização RBAC, HTTPS, rate limiting, proteção contra abuso, gestão de segredos e testes de segurança. Também são necessários testes de concorrência e observabilidade operacional.
