from __future__ import annotations

import contextlib
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "educa_app.db"
LEGACY_PIN_SALT = "educa-app-local-pin-v5"
PBKDF2_ITERATIONS = 310_000


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def hash_pin(pin: str) -> str:
    """Hash an access key using PBKDF2-HMAC-SHA256 and a random per-key salt.

    The input remains case-insensitive for compatibility with the v8.0 access
    keys, but the resulting hash is no longer deterministic.
    """
    clean = pin.strip().upper()
    if not clean:
        return ""
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", clean.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_pin(pin: str, encoded_hash: str) -> tuple[bool, bool]:
    """Return (valid, needs_upgrade); supports legacy v8.0 SHA-256 hashes."""
    clean = pin.strip().upper()
    if not clean or not encoded_hash:
        return False, False
    if encoded_hash.startswith("pbkdf2_sha256$"):
        try:
            _algorithm, iterations, salt_hex, digest_hex = encoded_hash.split("$", 3)
            iterations_i = int(iterations)
            if iterations_i < 100_000 or iterations_i > 2_000_000:
                return False, False
            salt = bytes.fromhex(salt_hex)
            expected = bytes.fromhex(digest_hex)
            actual = hashlib.pbkdf2_hmac("sha256", clean.encode("utf-8"), salt, iterations_i)
            return hmac.compare_digest(actual, expected), False
        except (ValueError, TypeError):
            return False, False
    # Legacy v8.0 hash. Accepted once, then upgraded after successful login.
    legacy = hashlib.sha256(f"{LEGACY_PIN_SALT}:{clean}".encode("utf-8")).hexdigest()
    return hmac.compare_digest(legacy, encoded_hash), True


@contextlib.contextmanager
def get_connection(db_path: Path | str = DEFAULT_DB_PATH) -> Iterator[sqlite3.Connection]:
    path = Path(db_path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if os.name == "posix":
        # Tighten an existing directory too; mkdir(mode=...) only affects new paths.
        try:
            os.chmod(path.parent, 0o700)
        except OSError:
            pass
    conn = sqlite3.connect(str(path), timeout=10)
    if os.name == "posix":
        # Database records include teacher accounts and may include school data.
        # Restrict the local file to the account running EDUCA.
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 10000;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path | str = DEFAULT_DB_PATH, seed: bool = True) -> None:
    with get_connection(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS teachers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                subject TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'TEACHER',
                access_key_hash TEXT NOT NULL UNIQUE,
                key_hint TEXT NOT NULL DEFAULT '',
                assigned_grades_json TEXT NOT NULL DEFAULT '["ALL"]',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                teacher_id INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT,
                FOREIGN KEY (teacher_id) REFERENCES teachers(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS classrooms (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                grade TEXT NOT NULL,
                shift TEXT NOT NULL DEFAULT 'Manhã',
                teacher_name TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                classroom_id INTEGER NOT NULL,
                display_name TEXT NOT NULL,
                access_code TEXT NOT NULL DEFAULT '',
                avatar_color TEXT NOT NULL DEFAULT '#4f46e5',
                created_at TEXT NOT NULL,
                FOREIGN KEY (classroom_id) REFERENCES classrooms(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS contents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                subject TEXT NOT NULL,
                grade TEXT NOT NULL,
                bncc_code TEXT NOT NULL DEFAULT 'GERAL',
                title TEXT NOT NULL,
                summary TEXT NOT NULL,
                body TEXT NOT NULL,
                worked_example TEXT NOT NULL DEFAULT '',
                flashcards_json TEXT NOT NULL DEFAULT '[]',
                scene_3d_json TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS lesson_progress (
                student_id INTEGER NOT NULL DEFAULT 1,
                content_id INTEGER NOT NULL,
                completed_at TEXT NOT NULL,
                PRIMARY KEY (student_id, content_id),
                FOREIGN KEY (content_id) REFERENCES contents(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS questions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                subject TEXT NOT NULL,
                grade TEXT NOT NULL,
                bncc_code TEXT NOT NULL DEFAULT 'GERAL',
                level TEXT NOT NULL DEFAULT 'Básico',
                qtype TEXT NOT NULL DEFAULT 'MULTIPLA',
                stem TEXT NOT NULL,
                options_json TEXT NOT NULL DEFAULT '[]',
                correct_index INTEGER,
                answer_text TEXT NOT NULL,
                explanation TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS exams (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                school_name TEXT NOT NULL DEFAULT 'Minha escola',
                teacher_name TEXT NOT NULL DEFAULT '',
                subject TEXT NOT NULL DEFAULT 'Multidisciplinar',
                grade TEXT NOT NULL DEFAULT '5º Ano',
                instructions TEXT NOT NULL DEFAULT '',
                question_ids_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS quiz_attempts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL DEFAULT 1,
                subject TEXT NOT NULL,
                grade TEXT NOT NULL,
                total_questions INTEGER NOT NULL,
                correct_answers INTEGER NOT NULL,
                score_pct INTEGER NOT NULL,
                duration_sec INTEGER NOT NULL DEFAULT 0,
                details_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL
            );
            """
        )

        # Migrações seguras para bancos anteriores
        t_cols = {row["name"] for row in conn.execute("PRAGMA table_info(teachers)").fetchall()}
        if "assigned_grades_json" not in t_cols:
            conn.execute("ALTER TABLE teachers ADD COLUMN assigned_grades_json TEXT NOT NULL DEFAULT '[\"ALL\"]';")
            conn.execute("UPDATE teachers SET assigned_grades_json = '[\"5º Ano\"]' WHERE role != 'COORD' AND assigned_grades_json = '[\"ALL\"]';")

        session_cols = {row["name"] for row in conn.execute("PRAGMA table_info(sessions)").fetchall()}
        if "expires_at" not in session_cols:
            conn.execute("ALTER TABLE sessions ADD COLUMN expires_at TEXT;")
        # Invalidate old, non-expiring sessions. Users must sign in again.
        conn.execute("DELETE FROM sessions WHERE expires_at IS NULL;")

        # Remove plaintext key hints left by v8.0. They were never needed to
        # authenticate; the hash is sufficient. Existing hints are upgraded.
        teacher_rows = conn.execute("SELECT id, key_hint, access_key_hash FROM teachers").fetchall()
        for teacher_row in teacher_rows:
            hint = str(teacher_row["key_hint"] or "").strip()
            stored_hash = str(teacher_row["access_key_hash"] or "")
            if hint:
                conn.execute(
                    "UPDATE teachers SET access_key_hash = ?, key_hint = '' WHERE id = ?",
                    (hash_pin(hint), teacher_row["id"]),
                )
            elif stored_hash and not stored_hash.startswith("pbkdf2_sha256$"):
                # Legacy hash will be upgraded after its next successful login.
                pass

        c_cols = {row["name"] for row in conn.execute("PRAGMA table_info(contents)").fetchall()}
        if "scene_3d_json" not in c_cols:
            conn.execute("ALTER TABLE contents ADD COLUMN scene_3d_json TEXT NOT NULL DEFAULT '';")

        qa_cols = {row["name"] for row in conn.execute("PRAGMA table_info(quiz_attempts)").fetchall()}
        if "duration_sec" not in qa_cols:
            conn.execute("ALTER TABLE quiz_attempts ADD COLUMN duration_sec INTEGER NOT NULL DEFAULT 0;")
        if "student_id" not in qa_cols:
            conn.execute("ALTER TABLE quiz_attempts ADD COLUMN student_id INTEGER NOT NULL DEFAULT 1;")

        lp_cols = {row["name"] for row in conn.execute("PRAGMA table_info(lesson_progress)").fetchall()}
        if "student_id" not in lp_cols:
            old_rows = conn.execute("SELECT content_id, completed_at FROM lesson_progress").fetchall()
            conn.execute("DROP TABLE lesson_progress;")
            conn.execute(
                """
                CREATE TABLE lesson_progress (
                    student_id INTEGER NOT NULL DEFAULT 1,
                    content_id INTEGER NOT NULL,
                    completed_at TEXT NOT NULL,
                    PRIMARY KEY (student_id, content_id),
                    FOREIGN KEY (content_id) REFERENCES contents(id) ON DELETE CASCADE
                );
                """
            )
            for r in old_rows:
                conn.execute(
                    "INSERT OR IGNORE INTO lesson_progress (student_id, content_id, completed_at) VALUES (1, ?, ?)",
                    (r["content_id"], r["completed_at"]),
                )

        conn.execute("INSERT OR IGNORE INTO app_settings (key, value) VALUES ('school_name', 'Minha escola')")
        conn.execute("INSERT OR IGNORE INTO app_settings (key, value) VALUES ('teacher_pin_hash', '')")

        if seed:
            if conn.execute("SELECT COUNT(*) FROM teachers").fetchone()[0] == 0:
                _seed_teachers(conn)
            if conn.execute("SELECT COUNT(*) FROM classrooms").fetchone()[0] == 0:
                _seed_classrooms_and_students(conn)
            if conn.execute("SELECT COUNT(*) FROM contents").fetchone()[0] == 0:
                _seed_initial_data(conn)


def get_setting(conn: sqlite3.Connection, key: str, default: str = "") -> str:
    row = conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute("INSERT OR REPLACE INTO app_settings (key, value) VALUES (?, ?)", (key, value))


def _seed_teachers(conn: sqlite3.Connection) -> None:
    now = utc_now_iso()
    default_teachers = [
        ("Coordenação Pedagógica", "ALL", "COORD", "COORD-2026", "COORD-2026", ["ALL"]),
        ("Prof. de Matemática (5º Ano)", "Matemática", "TEACHER", "MAT-2026", "MAT-2026", ["5º Ano"]),
        ("Prof. de Matemática (6º Ano)", "Matemática", "TEACHER", "MAT6-2026", "MAT6-2026", ["6º Ano"]),
        ("Prof. de Geografia (5º Ano)", "Geografia", "TEACHER", "GEO-2026", "GEO-2026", ["5º Ano"]),
        ("Prof. de Língua Portuguesa (5º Ano)", "Língua Portuguesa", "TEACHER", "PORT-2026", "PORT-2026", ["5º Ano"]),
        ("Prof. de Ciências (5º Ano)", "Ciências", "TEACHER", "CIEN-2026", "CIEN-2026", ["5º Ano"]),
        ("Prof. de História (5º Ano)", "História", "TEACHER", "HIST-2026", "HIST-2026", ["5º Ano"]),
    ]
    conn.executemany(
        """
        INSERT INTO teachers (name, subject, role, access_key_hash, key_hint, assigned_grades_json, created_at)
        VALUES (?, ?, ?, ?, '', ?, ?)
        """,
        [
            (name, subj, role, hash_pin(key), json.dumps(grades, ensure_ascii=False), now)
            for name, subj, role, key, hint, grades in default_teachers
        ],
    )


def _seed_classrooms_and_students(conn: sqlite3.Connection) -> None:
    now = utc_now_iso()
    conn.executemany(
        "INSERT INTO classrooms (name, grade, shift, teacher_name, created_at) VALUES (?, ?, ?, ?, ?)",
        [
            ("5º Ano A", "5º Ano", "Manhã", "Equipe Docente 5º Ano", now),
            ("5º Ano B", "5º Ano", "Tarde", "Equipe Docente 5º Ano", now),
            ("6º Ano A", "6º Ano", "Manhã", "Equipe Docente 6º Ano", now),
            ("6º Ano B", "6º Ano", "Tarde", "Equipe Docente 6º Ano", now),
        ],
    )
    conn.executemany(
        "INSERT INTO students (classroom_id, display_name, access_code, avatar_color, created_at) VALUES (?, ?, ?, ?, ?)",
        [
            (1, "Estudante Demo 01", "5A-01", "#4f46e5", now),
            (1, "Estudante Demo 02", "5A-02", "#0ea5e9", now),
            (2, "Estudante Demo 03", "5B-01", "#10b981", now),
            (2, "Estudante Demo 04", "5B-02", "#06b6d4", now),
            (3, "Estudante Demo 05", "6A-01", "#f59e0b", now),
            (3, "Estudante Demo 06", "6A-02", "#ec4899", now),
            (4, "Estudante Demo 07", "6B-01", "#8b5cf6", now),
            (4, "Estudante Demo 08", "6B-02", "#ea580c", now),
        ],
    )


def _seed_initial_data(conn: sqlite3.Connection) -> None:
    now = utc_now_iso()

    contents_seed = [
        (
            "Matemática", "5º Ano", "EF05MA07",
            "Operações com Números Naturais e Decimais",
            "Como organizar cálculos em duas etapas e alinhar vírgulas em problemas do dia a dia (dinheiro, compras e medidas).",
            "Para resolver problemas com dinheiro ou medidas, o primeiro passo é alinhar vírgula embaixo de vírgula.\n\nQuando o problema possui duas etapas (por exemplo: somar os gastos e depois calcular o troco), escreva cada etapa separadamente antes de responder.\n\nDica de ouro: sempre releia a pergunta final para confirmar se o resultado faz sentido com o valor inicial.",
            "Exemplo resolvido: Uma turma comprou cartolinas (R$ 18,50) e canetinhas (R$ 14,75), pagando com R$ 50,00.\n1º passo: 18,50 + 14,75 = R$ 33,25.\n2º passo: 50,00 - 33,25 = R$ 16,75 de troco.",
            json.dumps([
                {"q": "Qual a regra principal para somar números decimais?", "a": "Alinhar vírgula embaixo de vírgula (inteiros com inteiros, décimos com décimos)."},
                {"q": "Quanto é 12,5 + 12,5?", "a": "25,0 (ou simplesmente 25)."},
            ], ensure_ascii=False),
            now, now,
        ),
        (
            "Matemática", "5º Ano", "EF05MA04",
            "Frações Equivalentes na Prática",
            "Entenda por que frações escritas de formas diferentes (como 1/2, 2/4 e 4/8) representam exatamente a mesma quantidade.",
            "Duas frações são equivalentes quando representam a mesma parte de um inteiro.\n\nVocê encontra frações equivalentes multiplicando ou dividindo o numerador (parte de cima) e o denominador (parte de baixo) pelo mesmo número diferente de zero.",
            "Exemplo resolvido: Se uma barra tem 8 quadradinhos e você come 4 (4/8), dividindo numerador e denominador por 4 temos 1/2 — ou seja, exatamente a metade.",
            json.dumps([
                {"q": "Qual fração simples equivale a 4/8?", "a": "1/2 (metade)."},
                {"q": "Como gerar uma fração equivalente a 1/3?", "a": "Multiplicando cima e baixo pelo mesmo número: ex. ×2 = 2/6, ×3 = 3/9."},
            ], ensure_ascii=False),
            now, now,
        ),
        (
            "Matemática", "6º Ano", "EF06MA13",
            "Porcentagem no Cotidiano (10%, 25%, 50%)",
            "Cálculo mental rápido de descontos, acréscimos e leitura de gráficos em porcentagem.",
            "Porcentagem significa 'por cem' (parte de 100).\n- 50% = metade (divida por 2).\n- 25% = um quarto (divida por 4).\n- 10% = um décimo (divida por 10).",
            "Exemplo resolvido: Uma mochila custa R$ 120,00 com 25% de desconto.\n25% de 120 = 120 ÷ 4 = R$ 30,00. Valor final: R$ 90,00.",
            json.dumps([
                {"q": "Quanto é 25% de 80?", "a": "20 (pois 80 ÷ 4 = 20)."},
                {"q": "Quanto é 10% de 250?", "a": "25 (basta dividir por 10)."},
            ], ensure_ascii=False),
            now, now,
        ),
        (
            "Língua Portuguesa", "5º Ano", "EF35LP03",
            "Identificando a Ideia Central do Texto",
            "Estratégias rápidas para encontrar o assunto principal de notícias, textos informativos e narrativas curtas.",
            "Todo parágrafo organizado gira em torno de uma ideia principal, apoiada por detalhes ou exemplos.\n\nPara achar a ideia central, pergunte após a leitura: 'Sobre o que este texto fala do começo ao fim?'",
            "Exemplo resolvido: Em um texto sobre árvores que reduzem o calor e abrigam aves nas cidades, o tema central é 'os benefícios das árvores urbanas'.",
            json.dumps([
                {"q": "Como diferenciar ideia central de detalhe?", "a": "A ideia central resume o texto todo; o detalhe explica apenas uma parte."},
                {"q": "O título ajuda na interpretação?", "a": "Sim, normalmente antecipa o assunto principal do texto."},
            ], ensure_ascii=False),
            now, now,
        ),
        (
            "Língua Portuguesa", "5º Ano", "EF05LP05",
            "Tempos Verbais: Passado, Presente e Futuro",
            "Como reconhecer ações já ocorridas, ações atuais e ações futuras sem confundir terminações (-am / -ão).",
            "Os verbos indicam quando a ação acontece:\n- Pretérito (Passado): já aconteceu (-am: estudaram ontem).\n- Presente: acontece agora (organizam).\n- Futuro: ainda vai acontecer (-ão: visitarão amanhã).",
            "Exemplo resolvido: 'Os alunos apresentaram ontem' (passado) vs. 'Os alunos apresentarão amanhã' (futuro).",
            json.dumps([
                {"q": "Qual a diferença entre 'falaram' e 'falarão'?", "a": "'Falaram' é passado (ontem); 'falarão' é futuro (amanhã)."},
                {"q": "Em 'A turma organiza a horta agora', qual é o tempo verbal?", "a": "Presente."},
            ], ensure_ascii=False),
            now, now,
        ),
        (
            "Ciências", "5º Ano", "EF05CI02",
            "Ciclo da Água e Consumo Consciente",
            "As transformações físicas da água na natureza: evaporação, condensação, precipitação e infiltração no solo.",
            "A água circula continuamente pelo planeta impulsionada pelo calor do Sol:\n1. Evaporação: água líquida vira vapor.\n2. Condensação: vapor esfria formando nuvens.\n3. Precipitação: chuva, granizo ou neve.\n4. Infiltração: retorno aos lençóis freáticos e rios.",
            "Exemplo resolvido: Quando a roupa seca no varal em um dia ensolarado, ocorre evaporação da água líquida para o ar em forma de vapor.",
            json.dumps([
                {"q": "Como se chama a formação das nuvens a partir do vapor?", "a": "Condensação."},
                {"q": "Por que a mata ciliar protege os rios?", "a": "Porque as raízes seguram o solo e ajudam a infiltração sem causar erosão."},
            ], ensure_ascii=False),
            now, now,
        ),
        (
            "Ciências", "5º Ano", "EF05CI05",
            "Ecossistemas, Fotossíntese e Sustentabilidade",
            "Como produtores, consumidores e decompositores mantêm o equilíbrio ambiental e como evitar desperdícios.",
            "Todo ecossistema depende do equilíbrio entre seres vivos (plantas produtoras, animais consumidores, fungos e bactérias decompositores) e o ambiente.\n\nCuidar do descarte correto de resíduos e economizar água protege toda a cadeia alimentar.",
            "Exemplo resolvido: Numa horta escolar, as plantas (produtores) captam luz solar, insetos polinizadores atuam na reprodução e a compostagem devolve nutrientes ao solo.",
            json.dumps([
                {"q": "Qual é o papel das plantas verdes na cadeia alimentar?", "a": "São produtores: produzem alimento por meio da fotossíntese."},
                {"q": "Por que reciclar óleo de cozinha?", "a": "Para evitar a contaminação dos rios e do solo."},
            ], ensure_ascii=False),
            now, now,
        ),
        (
            "História", "5º Ano", "EF05HI04",
            "Cidadania, Direitos e Deveres na Comunidade",
            "Como os direitos sociais se conectam aos deveres coletivos na escola, no bairro e no município.",
            "Exercer a cidadania significa participar da vida em comunidade com respeito às leis, aos direitos humanos e ao patrimônio público.\n\nNa escola pública, todos têm direito a um ensino acolhedor e o dever de cuidar dos espaços coletivos.",
            "Exemplo resolvido: Organizar uma campanha de cuidado com a biblioteca e respeitar o turno de fala em assembleias de turma são práticas concretas de cidadania.",
            json.dumps([
                {"q": "O que é patrimônio público?", "a": "Bens e espaços que pertencem a toda a coletividade, como escolas e praças."},
                {"q": "Cidadania envolve só direitos?", "a": "Não! Envolve direitos e também deveres de respeito e cuidado com o coletivo."},
            ], ensure_ascii=False),
            now, now,
        ),
        (
            "História", "5º Ano", "EF05HI07",
            "Fontes Históricas e Memória do Bairro",
            "Como fotografias, documentos, construções antigas e relatos orais ajudam a reconstruir a história local.",
            "Historiadores investigam o passado utilizando fontes escritas (jornais, atas), materiais (prédios, objetos), visuais (fotos, mapas) e orais (entrevistas com moradores antigos).\n\nCada bairro e cada escola possui uma trajetória única construída pela sua comunidade.",
            "Exemplo resolvido: Entrevistar ex-alunos e consultar fotos antigas da escola permite montar uma linha do tempo real do bairro.",
            json.dumps([
                {"q": "Dê dois exemplos de fontes históricas.", "a": "Fotografias antigas e relatos orais de moradores."},
                {"q": "O que é história oral?", "a": "O registro das memórias e vivências contadas pelas pessoas da comunidade."},
            ], ensure_ascii=False),
            now, now,
        ),
        (
            "Geografia", "5º Ano", "EF05GE05",
            "Tecnologia, Trabalho e Organização das Cidades",
            "Como ferramentas digitais, mapas e meios de comunicação transformam o trabalho urbano, escolar e comunitário.",
            "As tecnologias de informação e a cartografia ajudam a planejar bairros, organizar serviços públicos e aproximar pessoas.\n\nLer legendas de mapas e usar sistemas digitais com responsabilidade (LGPD) são competências essenciais no mundo atual.",
            "Exemplo resolvido: Uma secretaria escolar que utiliza painel digital organizado reduz o retrabalho manual e atende as famílias com mais agilidade.",
            json.dumps([
                {"q": "Para que serve a legenda em um mapa?", "a": "Para explicar o significado das cores, linhas e símbolos representados."},
                {"q": "O que significa privacidade digital?", "a": "Proteger dados pessoais contra exposição indevida (LGPD)."},
            ], ensure_ascii=False),
            now, now,
        ),
    ]

    conn.executemany(
        """
        INSERT INTO contents (subject, grade, bncc_code, title, summary, body, worked_example, flashcards_json, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        contents_seed,
    )

    questions_seed = [
        ("Matemática", "5º Ano", "EF05MA07", "Básico", "MULTIPLA",
         "A biblioteca da escola tinha 148 livros infantis e recebeu uma doação de 75 novos exemplares. Quantos livros infantis passou a ter?",
         json.dumps(["213 livros", "223 livros", "233 livros", "198 livros"], ensure_ascii=False), 1,
         "B (223 livros)", "148 + 75 = 223 livros.", now),
        ("Matemática", "5º Ano", "EF05MA07", "Intermediário", "MULTIPLA",
         "Para a feira de ciências, uma turma gastou R$ 18,50 em cartolinas e R$ 14,75 em canetinhas, pagando com R$ 50,00. Qual foi o troco?",
         json.dumps(["R$ 16,75", "R$ 17,25", "R$ 15,75", "R$ 16,25"], ensure_ascii=False), 0,
         "A (R$ 16,75)", "Gasto total: 18,50 + 14,75 = 33,25. Troco: 50,00 - 33,25 = 16,75.", now),
        ("Matemática", "5º Ano", "EF05MA04", "Básico", "MULTIPLA",
         "Ana dividiu uma barra de chocolate em 8 pedaços iguais e comeu 4 pedaços. Qual fração equivalente representa o que ela comeu?",
         json.dumps(["1/4", "2/8", "1/2", "3/4"], ensure_ascii=False), 2,
         "C (1/2)", "4/8 simplificado por 4 resulta em 1/2 (exatamente metade).", now),
        ("Matemática", "5º Ano", "EF05MA04", "Intermediário", "MULTIPLA",
         "Qual das frações abaixo é equivalente a 2/3?",
         json.dumps(["4/9", "6/9", "3/6", "2/6"], ensure_ascii=False), 1,
         "B (6/9)", "Multiplicando numerador e denominador de 2/3 por 3, obtemos 6/9.", now),
        ("Matemática", "5º Ano", "EF05MA07", "Desafio", "DISSERTATIVA",
         "Um ônibus escolar percorre 12,5 km na ida e 12,5 km na volta diariamente. Quantos quilômetros percorre em 5 dias letivos? Mostre o cálculo.",
         "[]", None, "125 km (25 km/dia × 5 dias).", "Problema multiplicativo/aditivo com números decimais.", now),
        ("Matemática", "6º Ano", "EF06MA13", "Básico", "MULTIPLA",
         "Uma mochila escolar custa R$ 120,00 e está com 25% de desconto à vista. Qual é o valor do desconto?",
         json.dumps(["R$ 20,00", "R$ 25,00", "R$ 30,00", "R$ 40,00"], ensure_ascii=False), 2,
         "C (R$ 30,00)", "25% corresponde a 1/4: 120 ÷ 4 = R$ 30,00.", now),
        ("Matemática", "6º Ano", "EF06MA13", "Intermediário", "MULTIPLA",
         "Em uma turma de 6º Ano com 40 estudantes, 50% participaram da oficina de robótica. Quantos estudantes participaram?",
         json.dumps(["10 estudantes", "15 estudantes", "20 estudantes", "30 estudantes"], ensure_ascii=False), 2,
         "C (20 estudantes)", "50% representa exatamente a metade: 40 ÷ 2 = 20 estudantes.", now),
        ("Língua Portuguesa", "5º Ano", "EF35LP03", "Básico", "MULTIPLA",
         "Leia: 'As árvores urbanas ajudam a reduzir o calor das ruas e oferecem abrigo para várias espécies de aves.' Qual é a ideia principal?",
         json.dumps(["O preço das mudas de árvores", "Os benefícios das árvores nas cidades", "Como construir parques infantis", "A migração de aves no inverno"], ensure_ascii=False), 1,
         "B (Os benefícios das árvores nas cidades)", "O texto destaca dois benefícios diretos das árvores no ambiente urbano.", now),
        ("Língua Portuguesa", "5º Ano", "EF35LP03", "Intermediário", "MULTIPLA",
         "Ao ler uma notícia sobre a ampliação da biblioteca do bairro, qual estratégia ajuda mais a identificar o assunto central?",
         json.dumps(["Contar quantas vírgulas existem", "Observar o título e perguntar sobre o que todo o texto fala", "Ler apenas a última palavra", "Ignorar o primeiro parágrafo"], ensure_ascii=False), 1,
         "B (Observar o título e perguntar sobre o que todo o texto fala)", "O título e a síntese geral dos parágrafos revelam a ideia central.", now),
        ("Língua Portuguesa", "5º Ano", "EF05LP05", "Básico", "MULTIPLA",
         "Assinale a frase em que o verbo indica uma ação no FUTURO:",
         json.dumps(["Os alunos entregaram o trabalho ontem.", "A turma organiza a biblioteca agora.", "Nós visitaremos o planetário na próxima semana.", "A professora corrigiu as provas cedo."], ensure_ascii=False), 2,
         "C (Nós visitaremos o planetário na próxima semana.)", "'Visitaremos' está no futuro do presente do indicativo.", now),
        ("Língua Portuguesa", "5º Ano", "EF05LP05", "Intermediário", "MULTIPLA",
         "Complete corretamente indicando algo que já ocorreu ontem: 'Os estudantes ______ o cartaz da campanha de leitura.'",
         json.dumps(["pintarão", "pintaram", "pintam", "pintar"], ensure_ascii=False), 1,
         "B (pintaram)", "A terminação -am indica passado ('ontem'), enquanto -ão indica futuro.", now),
        ("Ciências", "5º Ano", "EF05CI02", "Básico", "MULTIPLA",
         "No ciclo da água, como se chama a passagem da água líquida dos rios e mares para vapor sob o calor do Sol?",
         json.dumps(["Condensação", "Evaporação", "Precipitação", "Solidificação"], ensure_ascii=False), 1,
         "B (Evaporação)", "O aquecimento solar transforma a água líquida em vapor d'água.", now),
        ("Ciências", "5º Ano", "EF05CI02", "Intermediário", "MULTIPLA",
         "Quando o vapor d'água sobe, resfria na atmosfera e forma as nuvens, qual etapa do ciclo hidrológico acontece?",
         json.dumps(["Infiltração", "Evaporação", "Condensação", "Fusão"], ensure_ascii=False), 2,
         "C (Condensação)", "Condensação é a passagem do estado gasoso para gotículas líquidas que formam nuvens.", now),
        ("Ciências", "5º Ano", "EF05CI05", "Básico", "MULTIPLA",
         "Na cadeia alimentar, as plantas verdes produzem seu próprio alimento por meio da fotossíntese. Como são classificadas?",
         json.dumps(["Produtores", "Consumidores primários", "Decompositores", "Predadores"], ensure_ascii=False), 0,
         "A (Produtores)", "Plantas verdes são organismos produtores na base da cadeia alimentar.", now),
        ("Ciências", "5º Ano", "EF05CI02", "Desafio", "DISSERTATIVA",
         "Explique, com suas palavras, por que preservar as matas ciliares nas margens dos rios ajuda a manter o ciclo da água equilibrado.",
         "[]", None,
         "As raízes seguram o solo, evitam erosão/assoreamento e favorecem a infiltração da água da chuva no lençol freático.", "Relação entre vegetação e infiltração.", now),
        ("História", "5º Ano", "EF05HI04", "Intermediário", "MULTIPLA",
         "Qual atitude representa melhor o exercício da cidadania dentro do ambiente escolar?",
         json.dumps(["Desrespeitar regras coletivas", "Cuidar dos bens públicos e respeitar a diversidade dos colegas", "Ignorar opiniões diferentes em sala", "Deixar lixo nos corredores"], ensure_ascii=False), 1,
         "B (Cuidar dos bens públicos e respeitar a diversidade dos colegas)", "Cidadania envolve direitos, deveres e respeito mútuo.", now),
        ("História", "5º Ano", "EF05HI04", "Básico", "MULTIPLA",
         "Por que uma escola pública é considerada um patrimônio da comunidade?",
         json.dumps(["Porque pertence apenas a uma pessoa", "Porque é um espaço coletivo mantido para garantir o direito à educação de todos", "Porque só abre nos fins de semana", "Porque não possui regras de convivência"], ensure_ascii=False), 1,
         "B (Porque é um espaço coletivo mantido para garantir o direito à educação de todos)", "A escola pública é bem coletivo essencial.", now),
        ("História", "5º Ano", "EF05HI07", "Básico", "MULTIPLA",
         "Fotografias antigas do bairro, atas escolares e entrevistas com moradores são exemplos de:",
         json.dumps(["Fontes históricas", "Fenômenos climáticos", "Fórmulas matemáticas", "Elementos químicos"], ensure_ascii=False), 0,
         "A (Fontes históricas)", "Registros materiais, visuais e orais ajudam a reconstituir a memória local.", now),
        ("Geografia", "5º Ano", "EF05GE05", "Intermediário", "MULTIPLA",
         "Como a tecnologia digital auxilia no trabalho de secretarias escolares e pequenos serviços comunitários?",
         json.dumps(["Aumenta a perda de documentos em papel", "Agiliza cadastros, organização e reduz retrabalho manual", "Impede o atendimento às famílias", "Elimina a necessidade de educação básica"], ensure_ascii=False), 1,
         "B (Agiliza cadastros, organização e reduz retrabalho manual)", "Ferramentas digitais bem planejadas organizam fluxos.", now),
        ("Geografia", "5º Ano", "EF05GE05", "Básico", "MULTIPLA",
         "Ao usar sistemas digitais em escolas e serviços públicos, por que devemos respeitar a privacidade dos dados pessoais?",
         json.dumps(["Para proteger estudantes e famílias contra exposição indevida de informações", "Porque computadores não aceitam nomes completos", "Para impedir a emissão de documentos escolares", "Porque não existem leis de proteção de dados"], ensure_ascii=False), 0,
         "A (Para proteger estudantes e famílias contra exposição indevida de informações)", "A LGPD protege dados pessoais.", now),
        ("Geografia", "5º Ano", "EF05GE05", "Básico", "MULTIPLA",
         "Qual elemento de um mapa explica o significado das cores, linhas e ícones desenhados?",
         json.dumps(["A legenda", "O título do jornal", "A temperatura local", "O código de barras"], ensure_ascii=False), 0,
         "A (A legenda)", "A legenda decodifica os símbolos usados no mapa.", now),
    ]

    conn.executemany(
        """
        INSERT INTO questions (subject, grade, bncc_code, level, qtype, stem, options_json, correct_index, answer_text, explanation, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        questions_seed,
    )

    conn.executemany(
        """
        INSERT INTO exams (title, school_name, teacher_name, subject, grade, instructions, question_ids_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                "Avaliação Diagnóstica – Matemática (5º Ano)",
                "Minha escola", "Prof. de Matemática (5º Ano)", "Matemática", "5º Ano",
                "Resolva os cálculos com atenção e preencha o cartão-resposta.",
                json.dumps([1, 2, 3, 4, 5]), now,
            ),
            (
                "Avaliação de Porcentagem – Matemática (6º Ano)",
                "Minha escola", "Prof. de Matemática (6º Ano)", "Matemática", "6º Ano",
                "Leia atentamente os problemas de porcentagem e assinale o cartão-resposta.",
                json.dumps([6, 7]), now,
            ),
            (
                "Avaliação de Leitura e Verbos – Português",
                "Minha escola", "Prof. de Língua Portuguesa (5º Ano)", "Língua Portuguesa", "5º Ano",
                "Leia cada trecho com calma antes de assinalar.",
                json.dumps([8, 9, 10, 11]), now,
            ),
            (
                "Avaliação de Ciências – Água e Ecossistemas",
                "Minha escola", "Prof. de Ciências (5º Ano)", "Ciências", "5º Ano",
                "Marque uma única alternativa por questão objetiva.",
                json.dumps([12, 13, 14, 15]), now,
            ),
            (
                "Avaliação de História – Cidadania e Memória",
                "Minha escola", "Prof. de História (5º Ano)", "História", "5º Ano",
                "Leia as alternativas atentamente.",
                json.dumps([16, 17, 18]), now,
            ),
            (
                "Avaliação de Geografia – Tecnologia e Mapas",
                "Minha escola", "Prof. de Geografia (5º Ano)", "Geografia", "5º Ano",
                "Assinale a alternativa correta no cartão-resposta.",
                json.dumps([19, 20, 21]), now,
            ),
        ],
    )


def row_to_teacher(row: sqlite3.Row) -> dict[str, Any]:
    raw_grades = row["assigned_grades_json"] if "assigned_grades_json" in row.keys() else '["ALL"]'
    try:
        grades = json.loads(raw_grades or '["ALL"]')
        if not isinstance(grades, list) or not grades:
            grades = ["ALL"]
    except Exception:
        grades = ["ALL"]
    return {
        "id": row["id"],
        "name": row["name"],
        "subject": row["subject"],
        "role": row["role"],
        "key_configured": bool(row["access_key_hash"]),
        "assigned_grades": grades,
        "created_at": row["created_at"],
    }


def row_to_classroom(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "grade": row["grade"],
        "shift": row["shift"],
        "teacher_name": row["teacher_name"],
        "created_at": row["created_at"],
    }


def row_to_student(row: sqlite3.Row, classroom_map: dict[int, dict[str, Any]] | None = None) -> dict[str, Any]:
    cid = row["classroom_id"]
    cinfo = classroom_map.get(cid) if classroom_map else None
    return {
        "id": row["id"],
        "classroom_id": cid,
        "classroom_name": cinfo["name"] if cinfo else "",
        "classroom_grade": cinfo["grade"] if cinfo else "",
        "display_name": row["display_name"],
        # Student access codes are credentials and must never be returned by
        # staff listing APIs or serialized into browser responses.
        "avatar_color": row["avatar_color"],
        "created_at": row["created_at"],
    }


def row_to_content(row: sqlite3.Row, completed_ids: set[int] | None = None) -> dict[str, Any]:
    cid = row["id"]
    raw_scene = row["scene_3d_json"] if "scene_3d_json" in row.keys() else ""
    try:
        scene_3d = json.loads(raw_scene) if raw_scene else None
    except Exception:
        scene_3d = None
    return {
        "id": cid,
        "subject": row["subject"],
        "grade": row["grade"],
        "bncc_code": row["bncc_code"],
        "title": row["title"],
        "summary": row["summary"],
        "body": row["body"],
        "worked_example": row["worked_example"],
        "flashcards": json.loads(row["flashcards_json"] or "[]"),
        "scene_3d": scene_3d,
        "completed": (cid in completed_ids) if completed_ids is not None else False,
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def row_to_question(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "subject": row["subject"],
        "grade": row["grade"],
        "bncc_code": row["bncc_code"],
        "level": row["level"],
        "qtype": row["qtype"],
        "stem": row["stem"],
        "options": json.loads(row["options_json"] or "[]"),
        "correct_index": row["correct_index"],
        "answer_text": row["answer_text"],
        "explanation": row["explanation"],
        "created_at": row["created_at"],
    }


def row_to_exam(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "title": row["title"],
        "school_name": row["school_name"],
        "teacher_name": row["teacher_name"],
        "subject": row["subject"],
        "grade": row["grade"],
        "instructions": row["instructions"],
        "question_ids": json.loads(row["question_ids_json"] or "[]"),
        "created_at": row["created_at"],
    }


def row_to_attempt(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "student_id": row["student_id"] if "student_id" in row.keys() else 1,
        "subject": row["subject"],
        "grade": row["grade"],
        "total_questions": row["total_questions"],
        "correct_answers": row["correct_answers"],
        "score_pct": row["score_pct"],
        "duration_sec": row["duration_sec"] if "duration_sec" in row.keys() else 0,
        "details": json.loads(row["details_json"] or "[]"),
        "created_at": row["created_at"],
    }


def xp_to_level(xp: int) -> str:
    if xp >= 300:
        return "Mestre BNCC"
    if xp >= 160:
        return "Avançado"
    if xp >= 60:
        return "Aprendiz"
    return "Explorador"


def compute_analytics(
    conn: sqlite3.Connection,
    student_id: int | None = None,
    classroom_id: int | None = None,
    subject_scope: str | None = None,
    grade_scope: list[str] | None = None,
) -> dict[str, Any]:
    scoped_subj = subject_scope if subject_scope and subject_scope != "ALL" else None
    scoped_grades = [g for g in (grade_scope or []) if g and g != "ALL"] or None

    c_sql = "SELECT id FROM contents WHERE 1=1"
    c_params: list[Any] = []
    if scoped_subj:
        c_sql += " AND subject = ?"
        c_params.append(scoped_subj)
    if scoped_grades:
        c_sql += f" AND grade IN ({','.join('?' for _ in scoped_grades)})"
        c_params.extend(scoped_grades)
    scoped_content_ids = {r["id"] for r in conn.execute(c_sql, c_params).fetchall()}
    total_contents = len(scoped_content_ids)

    c_rows_all = conn.execute("SELECT * FROM classrooms ORDER BY id ASC").fetchall()
    allowed_c_ids = {
        r["id"] for r in c_rows_all
        if scoped_grades is None or r["grade"] in scoped_grades
    }

    if student_id is not None:
        student_filter_ids = [student_id]
    elif classroom_id is not None:
        if classroom_id not in allowed_c_ids:
            student_filter_ids = []
        else:
            student_filter_ids = [
                r["id"] for r in conn.execute("SELECT id FROM students WHERE classroom_id = ?", (classroom_id,)).fetchall()
            ]
    elif scoped_grades is not None:
        if not allowed_c_ids:
            student_filter_ids = []
        else:
            ph = ",".join("?" for _ in allowed_c_ids)
            student_filter_ids = [
                r["id"] for r in conn.execute(f"SELECT id FROM students WHERE classroom_id IN ({ph})", list(allowed_c_ids)).fetchall()
            ]
    else:
        student_filter_ids = None

    if student_filter_ids is not None:
        if not student_filter_ids:
            completed_rows = []
            attempts_rows = []
        else:
            placeholders = ",".join("?" for _ in student_filter_ids)
            completed_rows = conn.execute(
                f"SELECT DISTINCT content_id FROM lesson_progress WHERE student_id IN ({placeholders})",
                student_filter_ids,
            ).fetchall()
            attempts_rows = conn.execute(
                f"SELECT * FROM quiz_attempts WHERE student_id IN ({placeholders}) ORDER BY id DESC",
                student_filter_ids,
            ).fetchall()
    else:
        completed_rows = conn.execute("SELECT DISTINCT content_id FROM lesson_progress").fetchall()
        attempts_rows = conn.execute("SELECT * FROM quiz_attempts ORDER BY id DESC").fetchall()

    completed_ids = [
        r["content_id"] for r in completed_rows
        if scoped_content_ids is None or r["content_id"] in scoped_content_ids
    ]
    attempts = [row_to_attempt(r) for r in attempts_rows]

    q_rows = conn.execute("SELECT id, subject, bncc_code FROM questions").fetchall()
    q_meta = {r["id"]: {"subject": r["subject"], "bncc_code": r["bncc_code"]} for r in q_rows}

    subject_stats: dict[str, dict[str, int]] = {}
    bncc_stats: dict[str, dict[str, Any]] = {}
    wrong_question_counts: dict[int, int] = {}
    total_correct_all = 0
    total_answered_all = 0
    scoped_attempts_count = 0

    for att in attempts:
        matched_in_att = False
        for d in att["details"]:
            qid = d.get("question_id")
            meta = q_meta.get(qid, {})
            subj = d.get("subject") or meta.get("subject") or att["subject"] or "Geral"
            if scoped_subj and subj != scoped_subj:
                continue
            matched_in_att = True
            bncc = d.get("bncc_code") or meta.get("bncc_code") or "GERAL"
            is_ok = bool(d.get("is_correct"))

            total_answered_all += 1
            if is_ok:
                total_correct_all += 1
            elif qid is not None:
                wrong_question_counts[int(qid)] = wrong_question_counts.get(int(qid), 0) + 1

            s_entry = subject_stats.setdefault(subj, {"answered": 0, "correct": 0})
            s_entry["answered"] += 1
            if is_ok:
                s_entry["correct"] += 1

            b_entry = bncc_stats.setdefault(bncc, {"bncc_code": bncc, "subject": subj, "answered": 0, "correct": 0})
            b_entry["answered"] += 1
            if is_ok:
                b_entry["correct"] += 1
        if matched_in_att:
            scoped_attempts_count += 1

    by_subject = []
    for subj, st in sorted(subject_stats.items()):
        pct = round((st["correct"] / st["answered"]) * 100) if st["answered"] else 0
        by_subject.append({"subject": subj, "answered": st["answered"], "correct": st["correct"], "accuracy_pct": pct})

    by_bncc = []
    for code, st in sorted(bncc_stats.items()):
        pct = round((st["correct"] / st["answered"]) * 100) if st["answered"] else 0
        status = "Dominada" if pct >= 70 else ("Em Evolução" if pct >= 50 else "Precisa Reforço")
        by_bncc.append(
            {
                "bncc_code": code,
                "subject": st["subject"],
                "answered": st["answered"],
                "correct": st["correct"],
                "accuracy_pct": pct,
                "status": status,
                "needs_reinforcement": pct < 70,
            }
        )
    by_bncc.sort(key=lambda x: x["accuracy_pct"])

    c_map = {r["id"]: row_to_classroom(r) for r in c_rows_all if r["id"] in allowed_c_ids}
    if classroom_id is not None:
        if classroom_id in allowed_c_ids:
            students_rows = conn.execute("SELECT * FROM students WHERE classroom_id = ? ORDER BY id ASC", (classroom_id,)).fetchall()
        else:
            students_rows = []
    elif scoped_grades is not None:
        if allowed_c_ids:
            ph = ",".join("?" for _ in allowed_c_ids)
            students_rows = conn.execute(f"SELECT * FROM students WHERE classroom_id IN ({ph}) ORDER BY classroom_id ASC, id ASC", list(allowed_c_ids)).fetchall()
        else:
            students_rows = []
    else:
        students_rows = conn.execute("SELECT * FROM students ORDER BY classroom_id ASC, id ASC").fetchall()

    student_summaries = []
    for sr in students_rows:
        sid = sr["id"]
        st_done = [
            r["content_id"] for r in conn.execute("SELECT content_id FROM lesson_progress WHERE student_id = ?", (sid,)).fetchall()
            if scoped_content_ids is None or r["content_id"] in scoped_content_ids
        ]
        st_att_rows = conn.execute("SELECT details_json, subject FROM quiz_attempts WHERE student_id = ?", (sid,)).fetchall()
        s_correct = 0
        s_total = 0
        s_att_cnt = 0
        for ar in st_att_rows:
            det = json.loads(ar["details_json"] or "[]")
            hit = False
            for d in det:
                meta = q_meta.get(d.get("question_id"), {})
                ds = d.get("subject") or meta.get("subject") or ar["subject"]
                if scoped_subj and ds != scoped_subj:
                    continue
                hit = True
                s_total += 1
                if d.get("is_correct"):
                    s_correct += 1
            if hit:
                s_att_cnt += 1
        s_avg = round((s_correct / s_total) * 100) if s_total else 0
        s_xp = len(st_done) * 25 + s_correct * 10
        student_summaries.append(
            {
                **row_to_student(sr, c_map),
                "completed_contents": len(st_done),
                "total_contents": total_contents,
                "attempts_count": s_att_cnt,
                "accuracy_pct": s_avg,
                "xp": s_xp,
                "level_name": xp_to_level(s_xp),
            }
        )

    xp = len(completed_ids) * 25 + total_correct_all * 10
    weak_question_ids = [qid for qid, _ in sorted(wrong_question_counts.items(), key=lambda kv: -kv[1])]
    completion_pct = round((len(completed_ids) / total_contents) * 100) if total_contents else 0
    overall_accuracy = round((total_correct_all / total_answered_all) * 100) if total_answered_all else 0

    return {
        "student_id": student_id,
        "classroom_id": classroom_id,
        "subject_scope": scoped_subj or "ALL",
        "total_contents": total_contents,
        "completed_contents": len(completed_ids),
        "completion_pct": completion_pct,
        "completed_ids": completed_ids,
        "total_attempts": scoped_attempts_count,
        "total_answered": total_answered_all,
        "total_correct": total_correct_all,
        "overall_accuracy_pct": overall_accuracy,
        "xp": xp,
        "level_name": xp_to_level(xp),
        "by_subject": by_subject,
        "by_bncc": by_bncc,
        "weak_question_ids": weak_question_ids,
        "students_summary": student_summaries,
    }
