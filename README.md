# EDUCA (`v9.0.0-alpha`) — Plataforma Pedagógica Local + Fundação PostgreSQL

**EDUCA** é uma aplicação web educacional (Python + HTTP nativo + SQLite no runtime atual `8.2.0` e frontend HTML/CSS/JS puro com Canvas 2D) projetada para apoio docente no Ensino Fundamental — combinando **criação assistida de aulas com IA e pesquisa na Wikipédia**, **cenários visuais interativos alinhados às matérias**, **banco de questões**, **geração e impressão de provas A4 (Versão A/B + cartão-resposta)**, **correção em fila**, **indicadores pedagógicos por código BNCC**, **backup/restauração** e uma **fundação institucional em PostgreSQL 17 (`9.0.0-alpha`)** com migrations versionadas e Row-Level Security (`RLS`).

> **Estado exato da versão (`VERSION = 9.0.0-alpha`):** o navegador e as rotas HTTP ainda executam sobre **SQLite** (identificado no runtime como `8.2.0`). A camada PostgreSQL em `postgres/` é uma fundação estrutural separada nesta alpha — sem migração operacional automática das rotas HTTP nem importador SQLite → PostgreSQL. **Não utilize dados reais de estudantes/menores nem exponha o servidor local diretamente à rede.**

---

## O que o projeto faz (Módulos e Fluxo Funcional)

### Portal Docente (`frontend/index.html` + `frontend/app.js` + `backend/server.py`)
1. **Estúdio EDUCA IA (`/api/ai/generate`, `/api/ai/save-bundle`, `/api/ai/config`):**
   - Recebe tema/prompt do professor, infere disciplina (`infer_subject_from_prompt`) e código BNCC padrão (`Matemática`, `Língua Portuguesa`, `Ciências`, `História`, `Geografia`), e gera um pacote completo com **aula**, **resumo**, **exemplo resolvido**, **flashcards** e **questões inéditas**.
   - **Provedores suportados em `backend/ai_engine.py`:** motor **offline** determinístico integrado, **Wikipédia PT-BR** (consulta contextual via API pública), **Ollama** local (`http://127.0.0.1:11434/v1`), **Google Gemini** (`GEMINI_API_KEY`) ou API **OpenAI-compatível** (`OPENAI_API_KEY` / `EDUCA_AI_API_KEY`).
   - **Cenários visuais 2D (`SCENE_3D_CATALOG`):** seleciona automaticamente um tema visual (`paleolithic`, `ancient_egypt`, `medieval_navigation`, `industrial_tech`, `solar_system`, `dna_cells`, `water_cycle`, `ecosystem_forest`, `geometry_3d`, `earth_geography`, `literature_cosmos`, `constellation`) renderizado em Canvas no navegador.
2. **Aulas & Plano de Aula A4 (`/api/contents`, `/api/generator/lesson-presets`, `/api/generator/lesson-draft`, `/api/generator/lesson-plan`):**
   - Biblioteca de *presets* prontos por disciplina, assistente para transformar textos colados em aula estruturada e geração de Plano de Aula formatado para impressão A4.
3. **Banco Manual de Questões & Gerador Offline (`/api/questions`, `/api/generator/templates`, `/api/generator/questions`):**
   - CRUD completo de questões com filtro por disciplina/série/BNCC e gerador determinístico offline para Matemática, Língua Portuguesa, Ciências, História e Geografia (`backend/generator.py`).
4. **Provas A4 & Gabaritos (`/api/exams`):**
   - Montagem de avaliações para impressão A4 com opção de **Versão B** (embaralhada), cabeçalho configurável da escola (`/api/settings`) e cartão-resposta.
5. **Corretor em Fila (`/api/exams/{id}/grade-sheet`, `/api/exams/{id}/submissions`):**
   - Lançamento rápido por teclado pelo professor para registrar acertos/respostas das avaliações aplicadas em turma. *(O portal estudantil de autoatendimento e endpoints antigos por identificador aberto foram desativados no piloto docente, retornando HTTP `410 Gone`.)*
6. **Turmas, Indicadores BNCC, Reforço A4 & Coordenação (`/api/classrooms`, `/api/students`, `/api/analytics`, `/api/reinforcement-sheet`, `/api/teachers`, `/api/backup`, `/api/backup/restore`):**
   - Gestão de turmas e códigos BNCC, geração de folha de reforço A4, emissão/rotação/revogação de chaves docentes pela coordenação e exportação/restauração JSON de backups locais.

---

## Segurança e Proteção de Segredos (`backend/secrets.py` + `SECURITY_NOTES.md`)

- **Autenticação local sem credenciais fixas:** na 1ª execução em modo normal (`educa_app.py`), o banco é criado vazio e gera uma chave aleatória única de coordenação em `data/EDUCA_BOOTSTRAP_KEY.txt` (nunca exibida novamente em APIs).
- **Modo demonstração isolado (`--demo`):** utiliza um arquivo separado (`data/educa_demo.db`) com dados fictícios e credenciais conhecidas apenas para demonstração, sem ler o arquivo de chaves de IA do modo normal.
- **Chaves docentes & sessões:** senhas/chaves armazenadas com **PBKDF2-HMAC-SHA256** + salt individual; sessões em cookie `HttpOnly` + `SameSite=Strict` (validade 8h, apenas o hash do token vai para o SQLite), invalidadas ao reiniciar o servidor, com rate limit por IP no login (`/api/auth/login`) e validação de origem em escritas.
- **Chaves de IA fora do navegador e do banco:** a rota `PUT /api/ai/config` rejeita chaves enviadas pelo navegador; segredos legados são migrados para arquivo local (`data/ai-provider.env`, POSIX `0600`) ou gerenciados via CLI (`scripts/configure_ai_secret.py`) ou variáveis de ambiente (`.env.example`).

---

## Fundação PostgreSQL 17 (`v9.0.0-alpha`)

Separada do runtime SQLite atual, localizada em `postgres/` e `scripts/`:
- **6 migrations SQL versionadas** em `postgres/migrations/`:
  1. `001_initial_schema.sql` — instituições, perfis, memberships, etapas/12 séries, currículo BNCC, aulas/questões versionadas, gabaritos separados (`educa.answer_keys`), avaliações/aplicações, 3 formatos de resultados e intervenções pedagógicas.
  2. `002_tenant_rls.sql` — políticas iniciais de Row-Level Security (`RLS`) por instituição e bloqueio fail-closed quando o contexto transacional (`docs/architecture/POSTGRES_CONTEXT.md`) não está definido.
  3. `003_indexes_and_immutability.sql` — índices e triggers que congelam snapshots de questões publicadas ao serem vinculadas à avaliação.
  4. `004_result_integrity.sql`, `005_assessment_rules.sql` e `006_protected_answer_functions.sql` — integridade de resultados, conferência de série/disciplina e gravação/validação controlada de gabaritos sem conceder `SELECT` direto ao papel de runtime `educa_app`.
- **Docker Compose local (`compose.postgres.yaml`):** sobe `postgres:17-alpine` em `127.0.0.1:${EDUCA_PG_PORT:-54329}`.

---

## Estrutura do Repositório

| Caminho | Descrição |
| :--- | :--- |
| `educa_app.py` / `start.sh` | Launcher CLI da aplicação web local (`--host`, `--port`, `--db`, `--demo`, `--open`, `--no-browser`). |
| `backend/server.py` | Servidor HTTP Python padrão, rotas `/api/*`, autenticação/cookies, rate limit e entrega segura de arquivos estáticos. |
| `backend/db.py` | Schema SQLite, seeds iniciais neutros (`Minha escola`), consultas e persistência local. |
| `backend/ai_engine.py` | Engine de geração pedagógica (offline, Wikipédia, Ollama, Gemini, OpenAI-compatível) e catálogo de cenários Canvas 2D. |
| `backend/generator.py` | Banco determinístico offline de questões, presets de aulas e planos A4. |
| `backend/secrets.py` | Cofre local para externalização de chaves de IA (`ai-provider.env`, permissões POSIX restritas) sem expor segredos no SQLite. |
| `frontend/` | Interface PWA leve (`index.html`, `app.js`, `styles.css`, `manifest.json`, `sw.js`, `icon.svg`). |
| `postgres/` | Migrations SQL (`001`–`006`) e documentação da base PostgreSQL (`postgres/README.md`). |
| `scripts/` | Utilitários CLI: `configure_ai_secret.py`, `check_postgres_env.py`, `pg_migrate.py`, `create_postgres_app_role.py`, `verify_postgres.py`. |
| `docs/` | Arquitetura e guias: `POSTGRESQL_MIGRATION_PLAN.md`, `POSTGRES_CONTEXT.md`, `UPGRADE_FROM_8.1.1.md`, `BUILD_VALIDATION.md`. |
| `tests/` | Suíte `unittest` cobrindo API, segurança, ambiente PostgreSQL e contrato do schema SQL (`test_api.py`, `test_security.py`, `test_postgres_env.py`, `test_postgres_schema_contract.py`). |

---

## Como Executar

### 1. Aplicação Web Local (SQLite)

**Modo normal (banco limpo + chave aleatória gerada na 1ª execução):**
```bash
python3 educa_app.py --open
```

**Modo demonstração (dados fictícios isolados em `data/educa_demo.db`):**
```bash
python3 educa_app.py --demo --open
```

Principais opções CLI de `educa_app.py`:
- `--host` (padrão `127.0.0.1` ou `EDUCA_HOST`)
- `--port` (padrão `8090` ou `EDUCA_PORT`, busca porta livre caso ocupada)
- `--db <caminho>` (banco SQLite customizado)
- `--no-browser` (não abre navegador; ou `EDUCA_NO_BROWSER=1`)

Para configurar opcionalmente uma chave de IA sem enviá-la pelo navegador:
```bash
python3 scripts/configure_ai_secret.py
```
Ou exporte `GEMINI_API_KEY` / `OPENAI_API_KEY` / `EDUCA_AI_API_KEY` conforme `.env.example`.

### 2. Fundação PostgreSQL 17 (Opcional / Experimentação)

Crie um `.env.postgres` local (ignorado pelo Git) definindo `EDUCA_PG_ADMIN_PASSWORD`, `EDUCA_PG_APP_PASSWORD`, `EDUCA_MIGRATION_DATABASE_URL` e `EDUCA_PG_PORT` (ex.: `54329`):

```bash
set -a && source .env.postgres && set +a
python3 scripts/check_postgres_env.py
docker compose --env-file .env.postgres -f compose.postgres.yaml up -d
python3 -m pip install -r requirements-postgres.txt
python3 scripts/pg_migrate.py --dry-run
python3 scripts/pg_migrate.py
python3 scripts/create_postgres_app_role.py
python3 scripts/verify_postgres.py
```

### 3. Testes Automatizados

```bash
python3 -m unittest discover -s tests -p "test_*.py" -v
```

Consulte também `SECURITY_NOTES.md`, `CHANGELOG.md`, `postgres/README.md` e `docs/architecture/POSTGRESQL_MIGRATION_PLAN.md`.
