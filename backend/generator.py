from __future__ import annotations

import random
import re
from typing import Any


LETTERS = ["A", "B", "C", "D"]

TEMPLATES = [
    {"id": "math_decimals", "label": "Matemática — Decimais e Troco (EF05MA07)", "subject": "Matemática", "grade": "5º Ano", "bncc_code": "EF05MA07"},
    {"id": "math_fractions", "label": "Matemática — Frações Equivalentes (EF05MA04)", "subject": "Matemática", "grade": "5º Ano", "bncc_code": "EF05MA04"},
    {"id": "math_percent", "label": "Matemática — Porcentagem no Cotidiano (EF06MA13)", "subject": "Matemática", "grade": "6º Ano", "bncc_code": "EF06MA13"},
    {"id": "math_twostep", "label": "Matemática — Problemas em Duas Etapas (EF05MA07)", "subject": "Matemática", "grade": "5º Ano", "bncc_code": "EF05MA07"},
    {"id": "port_verbs", "label": "Língua Portuguesa — Tempos Verbais -am/-ão (EF05LP05)", "subject": "Língua Portuguesa", "grade": "5º Ano", "bncc_code": "EF05LP05"},
    {"id": "port_idea", "label": "Língua Portuguesa — Ideia Central e Interpretação (EF35LP03)", "subject": "Língua Portuguesa", "grade": "5º Ano", "bncc_code": "EF35LP03"},
    {"id": "sci_water", "label": "Ciências — Ciclo da Água e Estados Físicos (EF05CI02)", "subject": "Ciências", "grade": "5º Ano", "bncc_code": "EF05CI02"},
    {"id": "sci_eco", "label": "Ciências — Ecossistemas e Consumo Consciente (EF05CI05)", "subject": "Ciências", "grade": "5º Ano", "bncc_code": "EF05CI05"},
    {"id": "hist_citizenship", "label": "História — Cidadania, Direitos e Patrimônio (EF05HI04)", "subject": "História", "grade": "5º Ano", "bncc_code": "EF05HI04"},
    {"id": "geo_society", "label": "Geografia — Tecnologia, Cidades e Território (EF05GE05)", "subject": "Geografia", "grade": "5º Ano", "bncc_code": "EF05GE05"},
]

TEMPLATE_SUBJECT_MAP = {t["id"]: t["subject"] for t in TEMPLATES}

LESSON_PRESETS: dict[str, list[dict[str, Any]]] = {
    "Matemática": [
        {
            "preset_id": "mat_mult_div",
            "title": "Multiplicação e Divisão em Situações do Dia a Dia",
            "grade": "5º Ano",
            "bncc_code": "EF05MA08",
            "summary": "Como usar a multiplicação para contar grupos iguais e a divisão para repartir quantidades igualmente.",
            "body": "A multiplicação agiliza somas repetidas (ex.: 6 caixas com 12 lápis cada = 6 × 12 = 72 lápis).\n\nA divisão responde a duas perguntas: quantos cabem em cada grupo (repartição igual) ou quantos grupos conseguimos formar.\n\nDica prática: sempre faça a prova real — multiplique o resultado da divisão pelo divisor para conferir!",
            "worked_example": "Exemplo resolvido: Uma escola recebeu 96 livros para dividir igualmente entre 4 turmas.\nCálculo: 96 ÷ 4 = 24 livros por turma.\nProva real: 24 × 4 = 96.",
            "flashcards": [
                {"q": "Como fazer a prova real de uma divisão exata?", "a": "Multiplicando o quociente (resultado) pelo divisor."},
                {"q": "Quanto é 8 × 7?", "a": "56."},
            ],
        },
        {
            "preset_id": "mat_area_perim",
            "title": "Perímetro e Área de Figuras Planas",
            "grade": "5º Ano",
            "bncc_code": "EF05MA20",
            "summary": "Diferença prática entre cercar um espaço (perímetro) e cobrir sua superfície (área).",
            "body": "Perímetro é a soma de todos os lados do contorno de uma figura (pense em uma cerca em volta da quadra).\n\nÁrea é a medida da superfície interna (pense em quantos pisos quadrados cabem no chão da sala).\n\nPara retângulos: Área = comprimento × largura.",
            "worked_example": "Exemplo resolvido: Uma horta retangular mede 6 m por 4 m.\nPerímetro: 6 + 4 + 6 + 4 = 20 m.\nÁrea: 6 × 4 = 24 m².",
            "flashcards": [
                {"q": "O que é perímetro?", "a": "A soma das medidas de todos os lados (contorno) de uma figura."},
                {"q": "Qual a área de um retângulo de 5 m por 3 m?", "a": "15 m² (5 × 3)."},
            ],
        },
    ],
    "Língua Portuguesa": [
        {
            "preset_id": "port_pontuacao",
            "title": "Pontuação Expressiva: Vírgula, Ponto Final, ? e !",
            "grade": "5º Ano",
            "bncc_code": "EF05LP04",
            "summary": "Como os sinais de pontuação organizam o ritmo da leitura e mudam o sentido das frases.",
            "body": "A pontuação orienta a entonação e evita ambiguidades na escrita:\n- Ponto final (.): encerra uma afirmação.\n- Ponto de interrogação (?): marca perguntas diretas.\n- Ponto de exclamação (!): expressa emoção, surpresa ou ênfase.\n- Vírgula (,): separa itens em enumerações e pequenas pausas organizadoras.",
            "worked_example": "Exemplo resolvido: 'Vamos estudar, turma!' (chamamento com vírgula) tem sentido completamente claro e organizado.",
            "flashcards": [
                {"q": "Para que serve a vírgula em listas?", "a": "Para separar os elementos de uma enumeração (ex.: caderno, lápis, borracha)."},
                {"q": "Qual sinal indica uma pergunta direta?", "a": "O ponto de interrogação (?)."},
            ],
        },
        {
            "preset_id": "port_generos",
            "title": "Gêneros Textuais: Notícia, Bilhete e Tirinha",
            "grade": "5º Ano",
            "bncc_code": "EF35LP01",
            "summary": "Reconhecendo a finalidade e a estrutura dos textos que circulam no cotidiano escolar e social.",
            "body": "Cada gênero textual cumpre uma função comunicativa:\n- Notícia: informa um fato real respondendo Quem, O quê, Quando e Onde.\n- Bilhete: mensagem curta e direta entre pessoas próximas.\n- Tirinha: combina imagem e balões de fala, geralmente com humor ou crítica social.",
            "worked_example": "Exemplo resolvido: Ao ler uma tirinha, observe tanto as expressões faciais dos personagens quanto o texto dos balões para captar o humor.",
            "flashcards": [
                {"q": "Qual o objetivo principal de uma notícia?", "a": "Informar acontecimentos reais de forma clara e objetiva."},
                {"q": "Que elementos formam uma tirinha?", "a": "Linguagem verbal (balões) e linguagem não verbal (desenhos/expressões)."},
            ],
        },
    ],
    "Ciências": [
        {
            "preset_id": "sci_sistema_solar",
            "title": "Sistema Solar, Rotação e Translação da Terra",
            "grade": "5º Ano",
            "bncc_code": "EF05CI11",
            "summary": "Por que existem dias, noites e estações do ano a partir dos movimentos do nosso planeta.",
            "body": "A Terra realiza dois movimentos principais:\n1. Rotação: giro em torno do próprio eixo (dura ~24 horas) e provoca a sucessão dos dias e das noites.\n2. Translação: volta completa ao redor do Sol (dura ~365 dias e 6 horas) e, combinada à inclinação do eixo terrestre, origina as estações do ano.",
            "worked_example": "Exemplo resolvido: Enquanto o Brasil está voltado para o Sol (dia), o lado oposto do planeta (como o Japão) está na sombra (noite).",
            "flashcards": [
                {"q": "Qual movimento da Terra causa o dia e a noite?", "a": "A rotação (giro em torno do próprio eixo em 24 horas)."},
                {"q": "Quanto tempo dura a translação da Terra?", "a": "Aproximadamente 365 dias (1 ano)."},
            ],
        },
        {
            "preset_id": "sci_alimentacao",
            "title": "Alimentação Saudável e Sistema Digestório",
            "grade": "5º Ano",
            "bncc_code": "EF05CI08",
            "summary": "Como o corpo transforma alimentos em nutrientes e energia para estudar e brincar.",
            "body": "Uma alimentação equilibrada combina alimentos in natura (frutas, verduras, legumes, arroz e feijão), evitando o excesso de ultraprocessados.\n\nO sistema digestório (boca, esôfago, estômago e intestinos) quebra os alimentos para que o sangue absorva os nutrientes.",
            "worked_example": "Exemplo resolvido: Mastigar bem os alimentos na boca facilita o trabalho do estômago e melhora a absorção de nutrientes.",
            "flashcards": [
                {"q": "Onde começa a digestão dos alimentos?", "a": "Na boca, com a mastigação e a ação da saliva."},
                {"q": "Por que devemos priorizar alimentos in natura?", "a": "Porque fornecem vitaminas, fibras e energia sem excesso de açúcar, sódio ou aditivos."},
            ],
        },
    ],
    "História": [
        {
            "preset_id": "hist_povos",
            "title": "Formação do Povo Brasileiro: Indígenas, Africanos e Imigrantes",
            "grade": "5º Ano",
            "bncc_code": "EF05HI01",
            "summary": "A diversidade cultural, linguística e histórica que formou o Brasil e o Rio Grande do Sul.",
            "body": "A cultura brasileira resulta do encontro histórico entre povos indígenas originários, povos africanos trazidos forçadamente durante a escravidão e imigrantes europeus e asiáticos.\n\nNo vocabulário, na culinária, na música e nas festas populares, carregamos marcas vivas dessa pluralidade que deve ser valorizada e respeitada.",
            "worked_example": "Exemplo resolvido: Palavras como 'pipoca', 'abacaxi' e 'Gravataí' têm origem tupi-guarani; 'moleque' e 'samba' têm raízes africanas.",
            "flashcards": [
                {"q": "Quais grandes matrizes formaram culturalmente o povo brasileiro?", "a": "Povos indígenas, povos africanos e imigrantes de diversas regiões."},
                {"q": "Qual a origem do nome Gravataí?", "a": "Origem indígena tupi-guarani (rio dos gravatás)."},
            ],
        },
    ],
    "Geografia": [
        {
            "preset_id": "geo_regioes",
            "title": "Regiões do Brasil e Paisagens do Rio Grande do Sul",
            "grade": "5º Ano",
            "bncc_code": "EF05GE01",
            "summary": "As 5 grandes regiões brasileiras segundo o IBGE e as características naturais e urbanas da Região Sul.",
            "body": "O IBGE divide o Brasil em 5 regiões: Norte, Nordeste, Centro-Oeste, Sudeste e Sul.\n\nO Rio Grande do Sul localiza-se na Região Sul, destacando-se pelos biomas Pampa e Mata Atlântica, clima subtropical (estações bem definidas) e forte integração entre campo e cidades da Região Metropolitana.",
            "worked_example": "Exemplo resolvido: Gravataí faz parte da Região Metropolitana de Porto Alegre, integrando polos industriais, comércio e áreas rurais.",
            "flashcards": [
                {"q": "Quantas grandes regiões o Brasil possui segundo o IBGE?", "a": "5 regiões: Norte, Nordeste, Centro-Oeste, Sudeste e Sul."},
                {"q": "Quais biomas existem no Rio Grande do Sul?", "a": "Pampa e Mata Atlântica."},
            ],
        },
    ],
}


def get_lesson_presets(subject: str | None = None) -> list[dict[str, Any]]:
    if not subject or subject == "ALL":
        out = []
        for subj, items in LESSON_PRESETS.items():
            for it in items:
                out.append({**it, "subject": subj})
        return out
    return [{**it, "subject": subject} for it in LESSON_PRESETS.get(subject, [])]


def build_lesson_draft(
    subject: str,
    grade: str = "5º Ano",
    topic: str = "",
    preset_id: str = "",
    raw_text: str = "",
) -> dict[str, Any]:
    # 1. Se o professor escolheu um modelo pronto (1 clique!)
    if preset_id:
        for subj, items in LESSON_PRESETS.items():
            for it in items:
                if it["preset_id"] == preset_id:
                    return {**it, "subject": subj}

    subj = subject if subject and subject != "ALL" else "Matemática"
    clean_topic = topic.strip()
    clean_raw = raw_text.strip()

    bncc_default = {
        "Matemática": "EF05MA07",
        "Língua Portuguesa": "EF35LP03",
        "Ciências": "EF05CI02",
        "História": "EF05HI04",
        "Geografia": "EF05GE05",
    }.get(subj, "GERAL")

    # 2. Se o professor colou um texto / anotação pronta -> estrutura automaticamente!
    if clean_raw:
        paragraphs = [p.strip() for p in re.split(r"\n+", clean_raw) if p.strip()]
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", clean_raw.replace("\n", " ")) if len(s.strip()) > 12]
        inferred_title = clean_topic or (paragraphs[0][:70].rstrip(".:;") if paragraphs else f"Aula de {subj}")
        summary = sentences[0][:170] if sentences else clean_raw[:150]

        example_lines = [p for p in paragraphs if re.search(r"exemplo|ex\.|prática|cálculo|passo", p, re.I)]
        worked_example = example_lines[0] if example_lines else (
            f"Exemplo de aplicação em sala: Discutir com a turma como '{inferred_title}' aparece no cotidiano e registrar 1 caso prático no caderno."
        )
        body_paragraphs = [p for p in paragraphs if p != worked_example] or paragraphs
        body = "\n\n".join(body_paragraphs)

        flashcards = []
        if sentences:
            flashcards.append({"q": f"Qual é a ideia principal sobre '{inferred_title}'?", "a": sentences[0][:160]})
        if len(sentences) > 1:
            flashcards.append({"q": f"Cite um ponto importante estudado em '{inferred_title}':", "a": sentences[1][:160]})
        if not flashcards:
            flashcards.append({"q": f"O que estudamos em {inferred_title}?", "a": summary})

        return {
            "subject": subj,
            "grade": grade,
            "bncc_code": bncc_default,
            "title": inferred_title,
            "summary": summary,
            "body": body,
            "worked_example": worked_example,
            "flashcards": flashcards,
        }

    # 3. Se o professor digitou apenas o Título -> cria estrutura pedagógica pronta para revisar!
    title = clean_topic or f"Nova Aula de {subj}"
    return {
        "subject": subj,
        "grade": grade,
        "bncc_code": bncc_default,
        "title": title,
        "summary": f"Conceitos essenciais, aplicação prática e revisão guiada sobre {title} ({subj} – {grade}).",
        "body": (
            f"1. O que é {title}:\nApresentação clara do conceito central conectado à realidade dos estudantes do {grade}.\n\n"
            f"2. Pontos-chave para memorizar:\n- Identifique os elementos principais envolvidos no tema.\n- Relacione com exemplos observados na escola, em casa ou no bairro.\n- Revise as etapas com calma antes de responder às atividades."
        ),
        "worked_example": f"Exemplo resolvido: Em uma atividade prática sobre {title}, comece destacando os dados importantes, aplique a regra estudada em sala e verifique se a resposta faz sentido.",
        "flashcards": [
            {"q": f"Qual é o conceito central de '{title}'?", "a": f"Compreender e aplicar {title} em situações cotidianas de {subj}."},
            {"q": f"Qual é o primeiro passo ao resolver uma atividade sobre '{title}'?", "a": "Ler com atenção, identificar os dados principais e organizar a resposta em etapas."},
        ],
    }


def get_templates(subject: str | None = None) -> list[dict[str, Any]]:
    if not subject or subject == "ALL":
        return list(TEMPLATES)
    return [t for t in TEMPLATES if t["subject"] == subject]


def _fmt_brl(cents: int) -> str:
    reais = cents // 100
    centavos = abs(cents) % 100
    return f"R$ {reais},{centavos:02d}"


def _build_mc(
    subject: str,
    grade: str,
    bncc_code: str,
    level: str,
    stem: str,
    correct_text: str,
    distractors: list[str],
    explanation: str,
    rng: random.Random,
) -> dict[str, Any]:
    unique_distractors = []
    for d in distractors:
        if d != correct_text and d not in unique_distractors:
            unique_distractors.append(d)
    options = [correct_text] + unique_distractors[:3]
    rng.shuffle(options)
    correct_idx = options.index(correct_text)
    return {
        "subject": subject,
        "grade": grade,
        "bncc_code": bncc_code,
        "level": level,
        "qtype": "MULTIPLA",
        "stem": stem,
        "options": options,
        "correct_index": correct_idx,
        "answer_text": f"{LETTERS[correct_idx]} ({correct_text})",
        "explanation": explanation,
    }


def _gen_math_decimals(rng: random.Random) -> dict[str, Any]:
    items = [("cadernos", "lápis de cor"), ("cartolinas", "canetinhas"), ("livros de leitura", "marcadores"), ("pincéis", "tintas guache"), ("pastas escolares", "borrachas")]
    item1, item2 = rng.choice(items)
    p1 = rng.choice([850, 1125, 1250, 1475, 1650, 1850, 2175])
    p2 = rng.choice([625, 750, 925, 1150, 1375, 1525])
    total = p1 + p2
    paid = 5000 if total < 4500 else 10000
    change = paid - total
    stem = f"Para um projeto na escola, a turma gastou {_fmt_brl(p1)} em {item1} e {_fmt_brl(p2)} em {item2}. Pagando com {_fmt_brl(paid)}, qual foi o troco recebido?"
    correct = _fmt_brl(change)
    distractors = [_fmt_brl(change + 100), _fmt_brl(max(50, change - 100)), _fmt_brl(change + 50), _fmt_brl(max(50, change - 50))]
    expl = f"1º passo: {_fmt_brl(p1)} + {_fmt_brl(p2)} = {_fmt_brl(total)}. 2º passo: {_fmt_brl(paid)} - {_fmt_brl(total)} = {_fmt_brl(change)}."
    return _build_mc("Matemática", "5º Ano", "EF05MA07", "Intermediário", stem, correct, distractors, expl, rng)


def _gen_math_fractions(rng: random.Random) -> dict[str, Any]:
    num, den = rng.choice([(1, 2), (1, 3), (2, 3), (1, 4), (3, 4), (2, 5), (3, 5)])
    mult = rng.choice([2, 3, 4, 5])
    eq_num, eq_den = num * mult, den * mult
    stem = f"Qual das frações abaixo é equivalente à fração {num}/{den}?"
    correct = f"{eq_num}/{eq_den}"
    candidates = [(eq_num + 1, eq_den), (eq_num, eq_den + mult), (num + mult, den + mult), (max(1, eq_num - 1), eq_den), (eq_num + 2, eq_den + 1)]
    distractors = [f"{cn}/{cd}" for cn, cd in candidates if cn * den != num * cd]
    expl = f"Multiplicando numerador e denominador de {num}/{den} por {mult}, obtemos {eq_num}/{eq_den}."
    return _build_mc("Matemática", "5º Ano", "EF05MA04", "Básico", stem, correct, distractors, expl, rng)


def _gen_math_percent(rng: random.Random) -> dict[str, Any]:
    pct = rng.choice([10, 20, 25, 50])
    base = rng.choice([60, 80, 100, 120, 160, 200, 240])
    part = (base * pct) // 100
    final_price = base - part
    product = rng.choice(["mochila", "kit de livros", "tênis esportivo", "calculadora científica", "dicionário ilustrado"])
    if rng.choice([True, False]):
        stem = f"Um(a) {product} custa R$ {base},00 e recebeu {pct}% de desconto à vista. Qual será o valor final a pagar?"
        correct = f"R$ {final_price},00"
        distractors = [f"R$ {part},00", f"R$ {final_price - 10},00", f"R$ {final_price + 10},00", f"R$ {base - pct},00"]
        expl = f"{pct}% de R$ {base},00 = R$ {part},00 de desconto. Valor final: {base} - {part} = R$ {final_price},00."
        level = "Intermediário"
    else:
        stem = f"Em uma atividade escolar com {base} estudantes inscritos, {pct}% escolheram a oficina de informática. Quantos estudantes escolheram essa oficina?"
        correct = f"{part} estudantes"
        distractors = [f"{part + 10} estudantes", f"{max(2, part - 5)} estudantes", f"{base - part} estudantes", f"{pct} estudantes"]
        expl = f"{pct}% de {base} corresponde a ({base} × {pct}) ÷ 100 = {part} estudantes."
        level = "Básico"
    return _build_mc("Matemática", "6º Ano", "EF06MA13", level, stem, correct, distractors, expl, rng)


def _gen_math_twostep(rng: random.Random) -> dict[str, Any]:
    start, added, removed = rng.randint(110, 260), rng.randint(35, 95), rng.randint(15, 55)
    res = start + added - removed
    scenario = rng.choice([
        ("A biblioteca escolar tinha", "livros infantis, recebeu uma doação de", "novos exemplares e emprestou", "para as turmas. Quantos livros permaneceram na estante?"),
        ("O estoque da secretaria tinha", "folhas de cartolina, recebeu mais", "da rede municipal e utilizou", "na feira cultural. Quantas cartolinas restaram?"),
        ("A horta comunitária colheu", "mudas na segunda-feira, mais", "na terça-feira e doou", "às famílias. Quantas mudas ficaram na escola?"),
    ])
    stem = f"{scenario[0]} {start} {scenario[1]} {added} {scenario[2]} {removed} {scenario[3]}"
    expl = f"1º passo: {start} + {added} = {start + added}. 2º passo: {start + added} - {removed} = {res}."
    return _build_mc("Matemática", "5º Ano", "EF05MA07", "Básico", stem, str(res), [str(start + added + removed), str(res + 10), str(max(1, res - 10)), str(start + added)], expl, rng)


def _gen_port_verbs(rng: random.Random) -> dict[str, Any]:
    inf, past, fut, pres = rng.choice([
        ("apresentar", "apresentaram", "apresentarão", "apresentam"),
        ("organizar", "organizaram", "organizarão", "organizam"),
        ("construir", "construíram", "construirão", "constroem"),
        ("estudar", "estudaram", "estudarão", "estudam"),
        ("visitar", "visitaram", "visitarão", "visitam"),
        ("plantar", "plantaram", "plantarão", "plantam"),
        ("escrever", "escreveram", "escreverão", "escrevem"),
    ])
    tense = rng.choice(["passado", "futuro", "presente"])
    if tense == "passado":
        return _build_mc("Língua Portuguesa", "5º Ano", "EF05LP05", "Intermediário", "Complete indicando ação que JÁ ACONTECEU ontem: 'Os alunos ______ a atividade com dedicação.'", past, [fut, pres, inf], f"Ontem indica passado (-am): '{past}'.", rng)
    if tense == "futuro":
        return _build_mc("Língua Portuguesa", "5º Ano", "EF05LP05", "Intermediário", "Complete indicando ação que AINDA VAI ACONTECER amanhã: 'As turmas ______ o projeto na mostra escolar.'", fut, [past, pres, inf], f"Amanhã indica futuro (-ão): '{fut}'.", rng)
    return _build_mc("Língua Portuguesa", "5º Ano", "EF05LP05", "Intermediário", "Complete indicando ação que acontece AGORA: 'Neste momento, os colegas ______ juntos na sala.'", pres, [past, fut, inf], f"Neste momento indica presente: '{pres}'.", rng)


def _gen_port_idea(rng: random.Random) -> dict[str, Any]:
    stem, correct, distractors, expl = rng.choice([
        ("Leia: 'Ler diariamente amplia o vocabulário, estimula a criatividade e facilita a escrita.' Qual é a ideia principal?", "Os benefícios do hábito diário da leitura", ["Como comprar livros baratos", "A história das bibliotecas antigas", "As regras de pontuação em poemas"], "Todo o trecho enumera vantagens da leitura diária."),
        ("Leia: 'A coleta seletiva na escola separa papel, plástico e orgânicos, reduzindo o lixo enviado aos aterros.' Qual é o tema central?", "A importância da coleta seletiva no ambiente escolar", ["O tamanho dos caminhões de coleta", "Receitas com alimentos orgânicos", "O custo do papel reciclado"], "O parágrafo destaca a coleta seletiva na escola."),
        ("Leia: 'As cantigas populares passam de geração em geração, preservando memórias e expressões culturais.' Qual é a ideia central?", "O papel das cantigas populares na preservação cultural", ["Como afinar instrumentos", "A diferença entre prosa e receita", "Os horários das aulas de música"], "Destaca a preservação cultural por meio das cantigas."),
    ])
    return _build_mc("Língua Portuguesa", "5º Ano", "EF35LP03", "Básico", stem, correct, distractors, expl, rng)


def _gen_sci_water(rng: random.Random) -> dict[str, Any]:
    stem, correct, distractors, expl = rng.choice([
        ("Quando roupas molhadas secam no varal em um dia ensolarado, qual transformação da água ocorre?", "Evaporação", ["Condensação", "Solidificação", "Precipitação"], "O calor do Sol transforma água líquida em vapor (evaporação)."),
        ("Ao tomar banho quente, o espelho fica coberto de gotículas de água. Qual processo explica isso?", "Condensação", ["Evaporação", "Infiltração", "Sublimação"], "O vapor esfria na superfície do espelho voltando ao estado líquido."),
        ("Quando a água das nuvens cai em forma de chuva ou granizo, qual etapa do ciclo ocorre?", "Precipitação", ["Evaporação", "Condensação", "Fusão"], "Precipitação é o retorno da água da atmosfera para o solo."),
        ("Após a chuva em um parque arborizado, parte da água penetra no solo abastecendo lençóis freáticos. Como se chama essa etapa?", "Infiltração", ["Condensação", "Evaporação", "Solidificação"], "A vegetação favorece a infiltração da água no solo."),
    ])
    return _build_mc("Ciências", "5º Ano", "EF05CI02", "Básico", stem, correct, distractors, expl, rng)


def _gen_sci_eco(rng: random.Random) -> dict[str, Any]:
    stem, correct, distractors, expl = rng.choice([
        ("Qual prática cotidiana evita o desperdício de água potável em casa e na escola?", "Fechar a torneira ao escovar os dentes e verificar vazamentos", ["Lavar calçadas com mangueira aberta", "Deixar o chuveiro ligado sem uso", "Descartar óleo na pia"], "Economia e reparo de vazamentos reduzem o desperdício."),
        ("Na cadeia alimentar, qual é o papel das plantas verdes que fazem fotossíntese?", "Produtores", ["Decompositores", "Consumidores terciários", "Predadores de topo"], "Plantas produzem alimento por fotossíntese."),
        ("Por que não se deve descartar óleo de cozinha usado no ralo da pia?", "Porque contamina a água dos rios e entope tubulações", ["Porque aumenta a evaporação", "Porque purifica a água do esgoto", "Porque vira adubo imediato"], "O óleo usado contamina rios e deve ir para reciclagem."),
    ])
    return _build_mc("Ciências", "5º Ano", "EF05CI05", "Intermediário", stem, correct, distractors, expl, rng)


def _gen_hist_citizenship(rng: random.Random) -> dict[str, Any]:
    stem, correct, distractors, expl = rng.choice([
        ("Qual ação fortalece a convivência democrática e a cidadania na escola pública?", "Participar de decisões coletivas ouvindo diferentes pontos de vista com respeito", ["Impor a própria vontade sem diálogo", "Danificar carteiras e livros", "Excluir colegas por suas opiniões"], "A democracia escolar baseia-se no diálogo e respeito mútuo."),
        ("Por que preservar documentos, fotos antigas e relatos orais do bairro é importante para a História?", "Porque são fontes históricas que preservam a memória da comunidade", ["Porque substituem ciências", "Porque servem só para enfeite", "Porque impedem mudanças na cidade"], "Fontes históricas preservam a identidade comunitária."),
        ("Na Constituição brasileira, o acesso à educação básica pública e gratuita é garantido como:", "Um direito social fundamental de todos os cidadãos", ["Um favor opcional", "Um privilégio restrito", "Uma atividade exclusiva privada"], "Educação é direito social garantido constitucionalmente."),
    ])
    return _build_mc("História", "5º Ano", "EF05HI04", "Intermediário", stem, correct, distractors, expl, rng)


def _gen_geo_society(rng: random.Random) -> dict[str, Any]:
    stem, correct, distractors, expl = rng.choice([
        ("Na leitura de mapas, qual elemento explica o significado das cores e símbolos desenhados?", "A legenda do mapa", ["A previsão do tempo", "O número de páginas", "A lista telefônica"], "A legenda traduz cada símbolo e cor do mapa."),
        ("Como transporte e comunicação influenciam a integração entre bairros e cidades?", "Facilitam o deslocamento de pessoas, o acesso a serviços e a circulação de informações", ["Impedem o comércio vizinho", "Eliminam estradas", "Substituem escolas"], "Redes de transporte e comunicação conectam territórios."),
        ("Ao usar sistemas digitais na escola, qual cuidado está alinhado à LGPD?", "Proteger dados pessoais e usar chaves de acesso com responsabilidade", ["Compartilhar dados em redes abertas", "Anotar senhas em locais públicos", "Ignorar privacidade"], "A LGPD exige proteção de dados pessoais."),
    ])
    return _build_mc("Geografia", "5º Ano", "EF05GE05", "Básico", stem, correct, distractors, expl, rng)


_GEN_MAP = {
    "math_decimals": _gen_math_decimals,
    "math_fractions": _gen_math_fractions,
    "math_percent": _gen_math_percent,
    "math_twostep": _gen_math_twostep,
    "port_verbs": _gen_port_verbs,
    "port_idea": _gen_port_idea,
    "sci_water": _gen_sci_water,
    "sci_eco": _gen_sci_eco,
    "hist_citizenship": _gen_hist_citizenship,
    "geo_society": _gen_geo_society,
}


def generate_questions(template_id: str, count: int = 3, seed: int | None = None, allowed_subject: str | None = None) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    total = max(1, min(12, int(count)))
    if template_id in ("", "ALL", "mix"):
        keys = [t["id"] for t in TEMPLATES if t["subject"] == allowed_subject] if (allowed_subject and allowed_subject != "ALL") else list(_GEN_MAP.keys())
    else:
        if template_id not in _GEN_MAP:
            raise ValueError(f"Modelo desconhecido: {template_id}")
        if allowed_subject and allowed_subject != "ALL" and TEMPLATE_SUBJECT_MAP[template_id] != allowed_subject:
            raise PermissionError(f"Seu acesso está restrito à disciplina {allowed_subject}.")
        keys = [template_id]
    if not keys:
        raise ValueError("Nenhum modelo disponível.")
    results: list[dict[str, Any]] = []
    seen_stems: set[str] = set()
    attempts = 0
    while len(results) < total and attempts < total * 16:
        attempts += 1
        key = keys[(attempts - 1) % len(keys)] if len(keys) > 1 else keys[0]
        q = _GEN_MAP[key](rng)
        if q["stem"] not in seen_stems:
            seen_stems.add(q["stem"])
            results.append(q)
    return results


def build_lesson_plan(lesson: dict[str, Any], school_name: str = "Minha escola", teacher_name: str = "", duration_min: int = 50, related_questions: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    t_warm = max(5, round(duration_min * 0.2))
    t_exp = max(10, round(duration_min * 0.3))
    t_prac = max(10, round(duration_min * 0.3))
    t_end = max(5, duration_min - t_warm - t_exp - t_prac)
    flashcards = lesson.get("flashcards") or []
    warmup_q = flashcards[0]["q"] if flashcards else f"O que vocês já sabem sobre {lesson['title']}?"
    qs = related_questions or []
    return {
        "school_name": school_name,
        "teacher_name": teacher_name or "Docente Regente",
        "subject": lesson["subject"],
        "grade": lesson["grade"],
        "bncc_code": lesson["bncc_code"],
        "title": lesson["title"],
        "duration_min": duration_min,
        "objective": f"Desenvolver a habilidade BNCC {lesson['bncc_code']}: compreender e aplicar '{lesson['title']}' em situações cotidianas. {lesson.get('summary', '')}",
        "sequence": [
            {"stage": f"1. Acolhida e Sondagem ({t_warm} min)", "activity": f"Conversa inicial com a turma levantando conhecimentos prévios a partir da pergunta disparadora: \"{warmup_q}\""},
            {"stage": f"2. Exposição Dialogada e Exemplo ({t_exp} min)", "activity": f"{lesson.get('body', '')}" + (f"\n\n{lesson['worked_example']}" if lesson.get("worked_example") else "")},
            {"stage": f"3. Prática Guiada em Sala ({t_prac} min)", "activity": f"Resolução coletiva e em duplas de {len(qs) if qs else 3} atividade(s) impressas alinhadas a {lesson['bncc_code']}, circulando entre as carteiras para mediação individual."},
            {"stage": f"4. Sistematização e Verificação ({t_end} min)", "activity": "Revisão rápida oral utilizando os flashcards da aula e registro no quadro das dúvidas para ficha de reforço."},
        ],
        "resources": ["Quadro branco/negro e marcadores ou giz", "Folha impressa de atividades gerada no EDUCA (sem exigir celular dos alunos)", "Caderno do estudante e material visual de apoio"],
        "inclusion_note": "Para estudantes com necessidade de reforço, entregar a Ficha de Reforço A4 do EDUCA com exemplo resolvido passo a passo.",
        "assessment": f"Observação da participação na prática guiada, correção rápida pelo cartão-resposta e monitoramento da habilidade {lesson['bncc_code']} no Radar BNCC.",
        "flashcards": flashcards,
        "sample_questions": qs[:3],
    }
