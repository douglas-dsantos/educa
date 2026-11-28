# EDUCA PostgreSQL — fundação v9.0 alpha

Esta pasta contém a primeira estrutura PostgreSQL normalizada para a evolução institucional do EDUCA.

**Importante:** a aplicação web ainda executa com o backend Python/SQLite da v8.2.0. O schema PostgreSQL é uma fundação isolada para validação; ele ainda não substitui o banco utilizado pelas rotas existentes, e não há importador SQLite → PostgreSQL nesta versão.

## Requisitos

- Docker Compose ou Podman Compose compatível.
- Python 3.10+.
- Dependência opcional `psycopg` 3.

## Ambiente local

1. Copie `.env.postgres.example` para `.env.postgres`.
2. Troque as duas senhas de exemplo por segredos fortes e diferentes.
3. Inicie o banco:

```bash
docker compose --env-file .env.postgres -f compose.postgres.yaml up -d
```

4. Instale o driver opcional:

```bash
python3 -m pip install -r requirements-postgres.txt
```

5. Carregue as variáveis para a sessão atual do terminal:

```bash
set -a
source .env.postgres
set +a
```

6. Confira a sequência das migrations sem conectar:

```bash
python3 scripts/pg_migrate.py --dry-run
```

7. Aplique as migrations usando o usuário proprietário/migrador:

```bash
python3 scripts/pg_migrate.py
```

8. Crie um usuário de runtime sem privilégios de superusuário ou proprietário:

```bash
python3 scripts/create_postgres_app_role.py
```

9. Verifique a estrutura:

```bash
python3 scripts/verify_postgres.py
```

## Contexto de segurança e RLS

As policies usam variáveis de transação `educa.institution_id`, `educa.profile_id`, `educa.membership_id` e `educa.membership_role` e, após verificar o escopo docente, `educa.can_publish=true` quando a publicação direta estiver autorizada. O backend confiável deverá:

1. autenticar o usuário fora do banco;
2. validar a associação e o papel consultando `memberships`;
3. iniciar uma transação;
4. definir o contexto com `SELECT set_config('educa.institution_id', %s, true)` e equivalentes;
5. definir `educa.can_publish=true` somente quando a permissão direta tiver sido validada no escopo;
6. executar as consultas dentro da mesma transação;
7. encerrar a transação, descartando as variáveis `LOCAL`.

Nunca aceite `institution_id`, `profile_id`, `membership_role` ou `can_publish` diretamente do navegador sem verificar a associação e as permissões no servidor. Nunca exponha `EDUCA_MIGRATION_DATABASE_URL` ou `EDUCA_APP_DATABASE_URL` ao frontend.

O papel `educa_app` é separado do dono/migrador e não tem `SELECT` direto em `answer_keys`. Nesta alpha o backend ainda não utiliza o PostgreSQL; portanto, as funções controladas de gravação/validação foram criadas, mas a camada de aplicação ainda precisa integrá-las e testá-las antes do uso.

## Limites desta versão

- Não migra dados do SQLite.
- Não conecta as rotas HTTP atuais ao PostgreSQL.
- Não implementa ainda autorização completa por turma/escopo no banco.
- As variáveis de contexto RLS precisam ser definidas pelo backend autenticado.
- O schema e as migrations ainda precisam de execução e teste em uma instância PostgreSQL real antes de qualquer uso institucional.
- A view de distribuição mostra contagens e precisa de validação no serviço para garantir que a soma de alternativas seja igual ao número de respostas válidas.

Use somente dados fictícios durante a validação.
