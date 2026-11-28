# EDUCA v9.0 alpha — Fundação PostgreSQL e arquitetura institucional

O pacote v9.0 alpha preserva a aplicação web local da v8.2.0 (Python + SQLite) e adiciona a primeira fundação PostgreSQL para a futura versão institucional: schema normalizado, migrations com checksum, RLS inicial, papel de runtime separado e documentação de contexto de segurança.

> **Estado exato:** o navegador e as rotas ainda usam o SQLite da v8.2.0. O PostgreSQL é uma fundação separada nesta alpha. Não há integração das rotas com PostgreSQL, importador SQLite → PostgreSQL nem autorização completa por turma. Não utilize dados reais de estudantes e não exponha a aplicação atual à rede.

## O que está incluído

### Aplicação preservada

- Estúdio EDUCA IA.
- Aulas, resumos, exemplos e flashcards.
- Banco manual de questões.
- Montagem de avaliações A4, versões e gabaritos.
- Correção de avaliações impressas.
- Gestão de turmas e escopo docente legado.
- Indicadores pedagógicos e materiais de reforço.
- Cenas temáticas em Canvas 2D.
- Controles de segurança introduzidos na v8.1.1 e v8.2.0.

O runtime continua identificando a aplicação como v8.2.0 porque ainda executa a camada SQLite antiga. O identificador v9.0 alpha identifica o pacote de fundação institucional, não uma migração operacional concluída.

### Nova fundação PostgreSQL

- Schema inicial em `postgres/migrations/`.
- Instituições, perfis e memberships separados.
- Catálogo de etapas e 12 séries escolares.
- Currículo por série, disciplina, tópico e habilidade.
- Aulas e questões versionadas.
- Gabarito separado das alternativas.
- Avaliações e aplicações por turma.
- Três formatos de resultados: agregado, distribuição por alternativa e individual pseudonimizado.
- Triggers que verificam correspondência de série/turma, questão/disciplina e congelam o snapshot da questão publicada ao adicionar a avaliação.
- Intervenções pedagógicas e avaliações de acompanhamento.
- RLS inicial por instituição e tabelas sensíveis com políticas mais restritas.
- Funções controladas para gravar e validar gabaritos sem conceder leitura direta da tabela de respostas corretas.
- Runner de migrations com checksum e advisory lock.
- Ferramenta para criar papel PostgreSQL de runtime sem superusuário.
- Verificador de tabelas e postura básica de RLS.

## Requisitos do PostgreSQL local

- Docker Compose ou Podman Compose compatível.
- Python 3.10+.
- Driver opcional `psycopg` 3.

### 1. Criar arquivo de ambiente

```bash
cp .env.postgres.example .env.postgres
```

Edite `.env.postgres` e substitua as duas senhas de exemplo por valores fortes e diferentes, com pelo menos 24 caracteres alfanuméricos. Não compartilhe esse arquivo e não o envie ao GitHub.

### 2. Carregar e validar a configuração

```bash
set -a
source .env.postgres
set +a
python3 scripts/check_postgres_env.py
```

O verificador confere as senhas, usuários, banco, porta e URLs sem imprimir os segredos. Não prossiga se houver erro.

### 3. Iniciar PostgreSQL

```bash
docker compose --env-file .env.postgres -f compose.postgres.yaml up -d
```

A porta é publicada apenas em `127.0.0.1`.

### 4. Instalar o driver opcional

```bash
python3 -m pip install -r requirements-postgres.txt
```

### 5. Conferir as migrations sem conectar

```bash
python3 scripts/pg_migrate.py --dry-run
```

### 6. Aplicar o schema

```bash
python3 scripts/pg_migrate.py
```

Use `EDUCA_MIGRATION_DATABASE_URL` com o usuário proprietário/migrador, nunca com o papel de runtime.

### 7. Criar papel de aplicação limitado

```bash
python3 scripts/create_postgres_app_role.py
```

O script cria/atualiza `educa_app` sem superusuário, sem criação de bancos e sem criação de papéis. Ele não concede `SELECT` direto em `educa.answer_keys`.

Após aplicar futuras migrations, execute novamente o script para conceder os privilégios das novas tabelas e reaplicar a revogação do gabarito.

### 8. Verificar schema e RLS

```bash
python3 scripts/verify_postgres.py
```

Este verificador consulta a instância PostgreSQL e verifica tabelas, migrations e RLS. Ele não é uma auditoria de segurança.

## Contexto RLS obrigatório para integração futura

Consulte `docs/architecture/POSTGRES_CONTEXT.md`. O backend deverá autenticar o usuário, verificar sua membership e definir `educa.institution_id`, `educa.profile_id`, `educa.membership_id` e `educa.membership_role` dentro de cada transação e `educa.can_publish=true` apenas quando a permissão de publicação direta tiver sido confirmada. Nunca confie nesses valores se vierem diretamente do navegador.

As policies da alpha são uma barreira inicial de isolamento por instituição, não a autorização completa por professor/turma/disciplina. A aplicação atual ainda não utiliza essas policies porque não se conecta ao PostgreSQL.

## Limitações conhecidas

- Nenhuma rota HTTP foi migrada para PostgreSQL nesta alpha.
- Não há importador de dados SQLite.
- Não há migração automática de dados existentes.
- O runtime segue local e monoprocesso.
- A RLS por turma/escopo docente ainda precisa ser concluída e testada.
- O gabarito está deliberadamente sem acesso direto pelo papel `educa_app`; a camada de correção segura ainda será integrada.
- Não foi possível executar as migrations em um servidor PostgreSQL nesta sessão de construção. A validação feita aqui é estática e por testes de contrato; antes de integrar, execute-as em uma instância PostgreSQL local e corrija qualquer incompatibilidade específica do servidor.
- Não utilizar dados reais de menores nesta alpha.

## Próximos passos

1. Executar e validar as migrations em PostgreSQL real.
2. Testar isolamento com duas instituições e tentativas cruzadas.
3. Implementar repositórios e contexto transacional no backend.
4. Construir importador SQLite → PostgreSQL com dry-run e relatório.
5. Migrar módulo por módulo, mantendo fallback de desenvolvimento.
6. Validar backup, restauração, privacidade e segurança antes de um piloto.

Leia também `SECURITY_NOTES.md`, `postgres/README.md` e `docs/architecture/POSTGRESQL_MIGRATION_PLAN.md`.
