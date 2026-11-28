# EDUCA v9.0 alpha — registro de validação do pacote

## Verificações executadas nesta construção

- 33 testes automatizados da aplicação, segurança, contrato do schema PostgreSQL e pré-validação de ambiente: aprovados.
- Compilação sintática dos módulos Python: aprovada.
- Verificação sintática de `frontend/app.js` com Node.js: aprovada.
- Verificação sintática dos scripts shell: aprovada.
- Leitura/parsing do `compose.postgres.yaml`: aprovada.
- `scripts/pg_migrate.py --dry-run`: sequência 001–006 reconhecida e checksums calculados sem conexão.
- Verificação estática das entidades e referências relacionais do schema: concluída.
- ZIP final: integridade verificada com `unzip -t`.

## O que não foi validado

Não havia cliente/servidor PostgreSQL, Docker, Podman ou driver psycopg disponível no ambiente de construção. Portanto, nenhuma migration foi executada em PostgreSQL real. Os testes de contrato verificam a presença de estruturas e regras esperadas, mas não substituem a execução do SQL no servidor.

Antes de integrar o backend, execute as migrations em um PostgreSQL local, rode `scripts/verify_postgres.py` e faça testes negativos com duas instituições, memberships e tentativas de acesso cruzado. Corrija qualquer incompatibilidade encontrada antes de usar dados reais.

## Estado do produto

O runtime HTTP ainda utiliza Python + SQLite da v8.2.0. A fundação PostgreSQL está isolada e não recebe tráfego da aplicação. Não há importador SQLite → PostgreSQL nem cutover de produção nesta alpha.
