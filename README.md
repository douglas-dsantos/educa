<div align="center">

# 🎓 EDUCA (`v9.0.0-alpha`)

**Plataforma pedagógica local para apoio docente no Ensino Fundamental (Estúdio IA, cenários Canvas 2D, planos/provas A4 e indicador BNCC) com fundação institucional em PostgreSQL 17 + Row-Level Security (`RLS`).**

[![CI](https://github.com/douglas-dsantos/educa/actions/workflows/ci.yml/badge.svg)](https://github.com/douglas-dsantos/educa/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![SQLite](https://img.shields.io/badge/Runtime%20Atual-SQLite%208.2.0-003B57?logo=sqlite&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/Funda%C3%A7%C3%A3o-PostgreSQL%2017%20%2B%20RLS-4169E1?logo=postgresql&logoColor=white)
![Tests](https://img.shields.io/badge/Tests-33%2F33%20Passing-2EA44F)
![AI-Assisted](https://img.shields.io/badge/Co--Developed%20with-AI%20Assistance-8A2BE2?logo=openai&logoColor=white)

</div>

> [!IMPORTANT]
> **Estado exato da `v9.0.0-alpha`:** a interface web e todas as rotas HTTP (`/api/*`) operam sobre **SQLite** (identificado no runtime como `8.2.0`). A pasta `postgres/` entrega a **fundação institucional PostgreSQL 17** (schema normalizado, 6 migrations com checksum, funções protegidas de gabarito e policies iniciais de `RLS`), sem migração automática das rotas nesta alpha. **Não insira dados reais de menores nem exponha o servidor diretamente à rede.**

> [!NOTE]
> **Transparência sobre autoria e IA:** Este projeto foi concebido e validado com **desenvolvimento assistido por Inteligência Artificial (AI-Assisted Engineering)** — combinando requisitos reais de prática escolar, segurança LGPD/isolamento de segredos e validação de uso docente pelo autor com geração modular, SQL/RLS e suíte de testes co-escritas com IA.

---

## 🎯 O que o projeto faz

```mermaid
flowchart LR
    UI["Frontend PWA + Canvas 2D (Estúdio IA / Aulas / Provas A4 / Corretor / Turmas BNCC)"] <--> API["Backend HTTP Python (PBKDF2 + Cookie HttpOnly + Rate Limit)"]
    API <--> DB[("SQLite Local 8.2.0 (Educa Normal / --demo isolado)")]
    API --> AI["Motor Pedagógico (Offline / Wikipédia PT / Ollama / Gemini / OpenAI-compat)"]
    API -. "Chaves fora do SQLite" .-> ENV["data/ai-provider.env (0600) ou Env Vars"]
    PG["Fundação v9.0-alpha: postgres/migrations 001..006"] --> PGDB[("PostgreSQL 17 + RLS + answer_keys isolada")]
```

| Visão no Portal Docente | Rotas Principais | O que faz |
| :--- | :--- | :--- |
| **1. Estúdio IA** | `/api/ai/generate`, `/api/ai/save-bundle`, `/api/ai/config` | Infere disciplina e código BNCC a partir do prompt, gera aula + resumo + exemplo resolvido + flashcards + questões (via motor offline, Wikipédia, Ollama, Gemini ou API compatível OpenAI) e associa cenário temático Canvas 2D (`SCENE_3D_CATALOG`). |
| **2. Aulas & Plano A4** | `/api/contents`, `/api/generator/lesson-presets`, `/api/generator/lesson-draft`, `/api/generator/lesson-plan` | Presets prontos, assistente para transformar textos colados em aula estruturada e impressão de plano de aula A4. |
| **3. Provas A4** | `/api/exams`, `/api/settings` | Monta avaliações imprimíveis em A4 com **Versão B** embaralhada, gabarito e cartão-resposta. |
| **4. Corretor em Fila** | `/api/exams/{id}/grade-sheet`, `/api/exams/{id}/submissions` | Lançamento rápido por teclado pelo professor; rotas estudantis legadas de autoatendimento ficam desativadas (`410 Gone`). |
| **5. Banco Manual** | `/api/questions`, `/api/generator/questions`, `/api/generator/templates` | CRUD de questões e gerador offline determinístico para 5 disciplinas do Ensino Fundamental. |
| **6. Turmas, BNCC & Coordenação** | `/api/classrooms`, `/api/students`, `/api/analytics`, `/api/reinforcement-sheet`, `/api/teachers`, `/api/backup` | Radar BNCC, folha de reforço A4, rotação/revogação de chaves docentes pela coordenação e exportação/restauração de backup JSON. |

---

## 🔒 Segurança & Fundação PostgreSQL 17

<details>
<summary><strong>🛡️ Controles de Segurança do Runtime & Arquitetura PostgreSQL (clique para expandir)</strong></summary>

### Controles no Runtime Local (`backend/secrets.py`, `backend/server.py`, `SECURITY_NOTES.md`)
- **Bootstrap seguro sem senha hardcoded:** na 1ª execução normal, cria banco vazio e grava chave única aleatória de coordenação em `data/EDUCA_BOOTSTRAP_KEY.txt`. O modo `--demo` usa banco separado (`data/educa_demo.db`) e não lê segredos de IA do modo normal.
- **Autenticação e sessão:** chaves docentes com **PBKDF2-HMAC-SHA256** + salt individual; sessões em cookie `HttpOnly` + `SameSite=Strict` (validade 8h, apenas o hash do token é salvo no SQLite), invalidação ao reiniciar o servidor, rate limit por IP e validação de origem em escritas.
- **Isolamento de chaves de IA:** `PUT /api/ai/config` rejeita chaves vindas do navegador. Chaves devem ser definidas por variáveis de ambiente (`.env.example`) ou pela CLI local `python3 scripts/configure_ai_secret.py` (salvas em `data/ai-provider.env`, POSIX `0600`).

### Fundação PostgreSQL 17 (`postgres/migrations/001` a `006`)
- `001_initial_schema.sql`: instituições, perfis, memberships, etapas/12 séries, currículo BNCC, versões de aulas/questões, gabaritos isolados (`educa.answer_keys`), avaliações e 3 formatos de resultados (agregado, por alternativa, individual pseudonimizado).
- `002_tenant_rls.sql`: isolamento inicial multi-instituição com **fail-closed RLS** (requer contexto transacional `educa.*` descrito em `docs/architecture/POSTGRES_CONTEXT.md`).
- `003`–`006`: índices, triggers que congelam snapshots de questões publicadas em avaliações, integridade de notas e funções controladas para gravar/validar gabarito sem conceder `SELECT` direto ao papel de runtime `educa_app`.

</details>

---

## 🚀 Como Executar e Testar

### 1. Subir a Aplicação Web Local (SQLite)

```bash
# Modo normal (banco limpo + chave de coordenação gerada em data/EDUCA_BOOTSTRAP_KEY.txt)
python3 educa_app.py --open

# Ou modo demonstração isolado (somente dados fictícios)
python3 educa_app.py --demo --open
```

<details>
<summary><strong>⚙️ Opções CLI, configuração de IA e passo a passo PostgreSQL 17</strong></summary>

- Opções de `educa_app.py`: `--host` (padrão `127.0.0.1`), `--port` (padrão `8090`), `--db <arquivo>`, `--demo`, `--open`, `--no-browser`.
- Configurar chave de IA local sem usar navegador:
  ```bash
  python3 scripts/configure_ai_secret.py
  ```
- Experimentar a fundação PostgreSQL 17 (`compose.postgres.yaml` + migrations `001`–`006`):
  ```bash
  # Defina em .env.postgres: EDUCA_PG_ADMIN_PASSWORD, EDUCA_PG_APP_PASSWORD,
  # EDUCA_MIGRATION_DATABASE_URL e EDUCA_PG_PORT (ex.: 54329)
  set -a && source .env.postgres && set +a
  python3 scripts/check_postgres_env.py
  docker compose --env-file .env.postgres -f compose.postgres.yaml up -d
  python3 -m pip install -r requirements-postgres.txt
  python3 scripts/pg_migrate.py --dry-run
  python3 scripts/pg_migrate.py
  python3 scripts/create_postgres_app_role.py
  python3 scripts/verify_postgres.py
  ```

</details>

### 2. Testes Automatizados (`33/33` aprovados)

```bash
python3 -m py_compile educa_app.py backend/*.py scripts/*.py tests/*.py
node --check frontend/app.js
python3 -m unittest discover -s tests -p "test_*.py" -v
```

---

## 📂 Estrutura de Diretórios

<details>
<summary><strong>📁 Ver todos os pacotes e documentos</strong></summary>

| Caminho | Descrição |
| :--- | :--- |
| `educa_app.py` / `start.sh` | Launcher CLI da aplicação local SQLite/Demo. |
| `backend/` | `server.py` (rotas HTTP), `db.py` (SQLite), `ai_engine.py` (IA + Canvas 2D), `generator.py` (banco offline), `secrets.py` (cofre local). |
| `frontend/` | SPA/PWA leve em HTML/CSS/JS puro + Canvas 2D (`index.html`, `app.js`, `styles.css`, `manifest.json`, `sw.js`, `icon.svg`). |
| `postgres/` | `README.md` + 6 migrations SQL (`001`–`006`) com RLS e gabarito isolado. |
| `scripts/` | CLI para PostgreSQL (`check_postgres_env.py`, `pg_migrate.py`, `create_postgres_app_role.py`, `verify_postgres.py`) e segredo IA (`configure_ai_secret.py`). |
| `docs/` | Plano de migração PostgreSQL, contrato de contexto RLS e notas de build/upgrade. |
| `tests/` | `test_api.py`, `test_security.py`, `test_postgres_env.py`, `test_postgres_schema_contract.py`. |

</details>

---

## 🤖 Desenvolvimento Assistido por IA & Papel do Autor

Este projeto foi construído com **engenharia assistida por Inteligência Artificial (AI-Assisted Software Engineering)**:
- **Papel humano (Autor):** concepção pedagógica alinhada ao Ensino Fundamental e à BNCC, requisitos de sala de aula (provas A4 Versão B, correção em fila, offline-first), diretrizes de privacidade/LGPD para menores e validação funcional completa.
- **Papel da IA:** apoio na arquitetura modular Python/JS/SQL, implementação de controles de segurança (DPAPI/PBKDF2/HttpOnly/RLS), geração de testes automatizados e documentação técnica.
