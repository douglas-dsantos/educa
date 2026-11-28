from __future__ import annotations

import json
import os
import random
import re
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


LETTERS = ["A", "B", "C", "D"]


def _norm(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch)).lower()


# =============================================================================
# CATÁLOGO DE CENAS 3D ANIMADAS POR CONTEÚDO (PROJETADO NO CANVAS 3D DO APP)
# =============================================================================
SCENE_3D_CATALOG: dict[str, dict[str, Any]] = {
    "paleolithic": {
        "preset": "paleolithic",
        "title": "Pré-História & Paleolítico",
        "subtitle": "Caverna rupestre iluminada por fogueira, brasas 3D e ponta de pedra lascada",
        "logo": "🔥",
        "primary": "#ea580c",
        "primary_2": "#f59e0b",
        "floor_rgb": "249, 115, 22",
        "hues": ["249,115,22", "239,68,68", "245,158,11"],
        "header_grad": "linear-gradient(125deg, #240c04 0%, #6b2109 45%, #c2410c 80%, #d97706 100%)",
        "dark_bg": "radial-gradient(circle at 50% 90%, #4d1a08 0%, #1d0c06 46%, #090403 100%)",
        "light_bg": "radial-gradient(circle at 20% 0%, #ffedd5 0%, #fff7ed 48%, #fef3c7 100%)",
        "orb_1": "radial-gradient(circle, #fb923c, #ea580c 60%, transparent)",
        "orb_2": "radial-gradient(circle, #f87171, #dc2626 60%, transparent)",
        "orb_3": "radial-gradient(circle, #fbbf24, #b45309 60%, transparent)",
        "particle_style": "embers",
        "glyphs": ["🔥", "🪨", "🏹", "⛰", "☀", "✦"],
    },
    "ancient_egypt": {
        "preset": "ancient_egypt",
        "title": "Antiguidade Clássica & Egito",
        "subtitle": "Pirâmide 3D dourada em rotação, dunas luminosas e símbolos antigos",
        "logo": "△",
        "primary": "#d97706",
        "primary_2": "#eab308",
        "floor_rgb": "234, 179, 8",
        "hues": ["245,158,11", "234,179,8", "56,189,248"],
        "header_grad": "linear-gradient(125deg, #231604 0%, #713f12 45%, #b45309 80%, #ca8a04 100%)",
        "dark_bg": "radial-gradient(circle at 50% 15%, #3d2608 0%, #160e05 48%, #080603 100%)",
        "light_bg": "radial-gradient(circle at 20% 0%, #fef3c7 0%, #fffbeb 48%, #fef9c3 100%)",
        "orb_1": "radial-gradient(circle, #fcd34d, #d97706 60%, transparent)",
        "orb_2": "radial-gradient(circle, #fde047, #ca8a04 60%, transparent)",
        "orb_3": "radial-gradient(circle, #38bdf8, #0284c7 60%, transparent)",
        "particle_style": "sand",
        "glyphs": ["☥", "Ω", "Φ", "I", "V", "X", "☀"],
    },
    "medieval_navigation": {
        "preset": "medieval_navigation",
        "title": "Navegações & Formação Histórica",
        "subtitle": "Astrolábio náutico 3D, rosa dos ventos e rotas marítimas",
        "logo": "⚓",
        "primary": "#b45309",
        "primary_2": "#0284c7",
        "floor_rgb": "217, 119, 6",
        "hues": ["217,119,6", "14,165,233", "251,191,36"],
        "header_grad": "linear-gradient(125deg, #1b1408 0%, #5c3a0f 42%, #0c4a6e 80%, #0284c7 100%)",
        "dark_bg": "radial-gradient(circle at 30% 10%, #2a1d0b 0%, #0c1829 52%, #040912 100%)",
        "light_bg": "radial-gradient(circle at 20% 0%, #fef3c7 0%, #f0f9ff 52%, #ffedd5 100%)",
        "orb_1": "radial-gradient(circle, #fbbf24, #b45309 60%, transparent)",
        "orb_2": "radial-gradient(circle, #38bdf8, #0369a1 60%, transparent)",
        "orb_3": "radial-gradient(circle, #fdba74, #c2410c 60%, transparent)",
        "particle_style": "compass",
        "glyphs": ["N", "S", "L", "O", "⚓", "✦", "XV"],
    },
    "industrial_tech": {
        "preset": "industrial_tech",
        "title": "Revolução Industrial & Cidadania",
        "subtitle": "Engrenagens mecânicas 3D sincronizadas e pulsos de energia",
        "logo": "⚙",
        "primary": "#d97706",
        "primary_2": "#0ea5e9",
        "floor_rgb": "245, 158, 11",
        "hues": ["245,158,11", "56,189,248", "251,146,60"],
        "header_grad": "linear-gradient(125deg, #1a120a 0%, #57330f 44%, #0369a1 82%, #d97706 100%)",
        "dark_bg": "radial-gradient(circle at 25% 15%, #2b1a0c 0%, #0d1624 52%, #05080f 100%)",
        "light_bg": "radial-gradient(circle at 20% 0%, #ffedd5 0%, #f1f5f9 50%, #e0f2fe 100%)",
        "orb_1": "radial-gradient(circle, #fbbf24, #d97706 60%, transparent)",
        "orb_2": "radial-gradient(circle, #38bdf8, #0284c7 60%, transparent)",
        "orb_3": "radial-gradient(circle, #fb923c, #c2410c 60%, transparent)",
        "particle_style": "gears",
        "glyphs": ["⚙", "⚡", "⚖", "XIX", "XX", "XXI"],
    },
    "solar_system": {
        "preset": "solar_system",
        "title": "Astronomia & Sistema Solar",
        "subtitle": "Órbitas planetárias 3D animadas, anéis de Saturno e campo estelar",
        "logo": "🪐",
        "primary": "#6366f1",
        "primary_2": "#06b6d4",
        "floor_rgb": "99, 102, 241",
        "hues": ["99,102,241", "6,182,212", "251,191,36"],
        "header_grad": "linear-gradient(125deg, #06091e 0%, #1e1b4b 45%, #4338ca 80%, #0891b2 100%)",
        "dark_bg": "radial-gradient(circle at 50% 40%, #1e1b4b 0%, #080b1c 48%, #020309 100%)",
        "light_bg": "radial-gradient(circle at 20% 0%, #e0e7ff 0%, #eff6ff 48%, #cffafe 100%)",
        "orb_1": "radial-gradient(circle, #818cf8, #4f46e5 60%, transparent)",
        "orb_2": "radial-gradient(circle, #22d3ee, #0891b2 60%, transparent)",
        "orb_3": "radial-gradient(circle, #fbbf24, #d97706 60%, transparent)",
        "particle_style": "stars",
        "glyphs": ["☀", "🪐", "☾", "★", "✦", "365d"],
    },
    "dna_cells": {
        "preset": "dna_cells",
        "title": "Biologia, Células & Corpo Humano",
        "subtitle": "Dupla hélice de DNA 3D em rotação contínua e partículas celulares",
        "logo": "🧬",
        "primary": "#10b981",
        "primary_2": "#06b6d4",
        "floor_rgb": "16, 185, 129",
        "hues": ["16,185,129", "6,182,212", "168,85,247"],
        "header_grad": "linear-gradient(125deg, #042019 0%, #065f46 42%, #0891b2 80%, #7c3aed 100%)",
        "dark_bg": "radial-gradient(circle at 30% 20%, #06382b 0%, #061822 50%, #030910 100%)",
        "light_bg": "radial-gradient(circle at 20% 0%, #d1fae5 0%, #ecfeff 50%, #f3e8ff 100%)",
        "orb_1": "radial-gradient(circle, #34d399, #059669 60%, transparent)",
        "orb_2": "radial-gradient(circle, #22d3ee, #0891b2 60%, transparent)",
        "orb_3": "radial-gradient(circle, #c084fc, #9333ea 60%, transparent)",
        "particle_style": "dna",
        "glyphs": ["DNA", "O₂", "ATP", "pH", "⚛", "✦"],
    },
    "water_cycle": {
        "preset": "water_cycle",
        "title": "Ciclo da Água & Hidrosfera",
        "subtitle": "Molécula H₂O 3D, precipitação em perspectiva e ondas de condensação",
        "logo": "H₂O",
        "primary": "#0284c7",
        "primary_2": "#14b8a6",
        "floor_rgb": "14, 165, 233",
        "hues": ["14,165,233", "56,189,248", "20,184,166"],
        "header_grad": "linear-gradient(125deg, #041b2d 0%, #075985 45%, #0284c7 80%, #0d9488 100%)",
        "dark_bg": "radial-gradient(circle at 50% 10%, #0b3452 0%, #041524 50%, #020912 100%)",
        "light_bg": "radial-gradient(circle at 20% 0%, #e0f2fe 0%, #f0f9ff 48%, #ccfbf1 100%)",
        "orb_1": "radial-gradient(circle, #38bdf8, #0284c7 60%, transparent)",
        "orb_2": "radial-gradient(circle, #2dd4bf, #0d9488 60%, transparent)",
        "orb_3": "radial-gradient(circle, #7dd3fc, #0369a1 60%, transparent)",
        "particle_style": "droplets",
        "glyphs": ["H₂O", "°C", "☁", "💧", "☀", "O₂"],
    },
    "ecosystem_forest": {
        "preset": "ecosystem_forest",
        "title": "Ecossistemas, Fotossíntese & Biomas",
        "subtitle": "Folhas orgânicas 3D flutuantes, raios solares e rede ecológica",
        "logo": "🌿",
        "primary": "#16a34a",
        "primary_2": "#10b981",
        "floor_rgb": "34, 197, 94",
        "hues": ["34,197,94", "16,185,129", "234,179,8"],
        "header_grad": "linear-gradient(125deg, #052412 0%, #14532d 45%, #15803d 80%, #0d9488 100%)",
        "dark_bg": "radial-gradient(circle at 30% 10%, #0c3b1e 0%, #051910 50%, #020b07 100%)",
        "light_bg": "radial-gradient(circle at 20% 0%, #dcfce7 0%, #f0fdf4 48%, #fef9c3 100%)",
        "orb_1": "radial-gradient(circle, #4ade80, #16a34a 60%, transparent)",
        "orb_2": "radial-gradient(circle, #34d399, #059669 60%, transparent)",
        "orb_3": "radial-gradient(circle, #fde047, #ca8a04 60%, transparent)",
        "particle_style": "leaves",
        "glyphs": ["CO₂", "O₂", "☀", "🌿", "H₂O", "✦"],
    },
    "geometry_3d": {
        "preset": "geometry_3d",
        "title": "Matemática & Geometria Espacial",
        "subtitle": "Poliedros 3D concêntricos em rotação e símbolos matemáticos flutuantes",
        "logo": "π",
        "primary": "#2563eb",
        "primary_2": "#06b6d4",
        "floor_rgb": "37, 99, 235",
        "hues": ["59,130,246", "6,182,212", "99,102,241"],
        "header_grad": "linear-gradient(125deg, #09142e 0%, #1e3a8a 45%, #2563eb 80%, #06b6d4 100%)",
        "dark_bg": "radial-gradient(circle at 20% 0%, #0d1f47 0%, #060d1f 50%, #030712 100%)",
        "light_bg": "radial-gradient(circle at 20% 0%, #dbeafe 0%, #eff6ff 48%, #cffafe 100%)",
        "orb_1": "radial-gradient(circle, #60a5fa, #2563eb 60%, transparent)",
        "orb_2": "radial-gradient(circle, #22d3ee, #0891b2 60%, transparent)",
        "orb_3": "radial-gradient(circle, #818cf8, #4f46e5 60%, transparent)",
        "particle_style": "glyphs",
        "glyphs": ["π", "∑", "√", "Δ", "∞", "½", "%", "÷", "×"],
    },
    "earth_geography": {
        "preset": "earth_geography",
        "title": "Cartografia, Geografia & Território",
        "subtitle": "Globo terrestre 3D com meridianos, paralelos e coordenadas",
        "logo": "N/S",
        "primary": "#0284c7",
        "primary_2": "#0d9488",
        "floor_rgb": "2, 132, 199",
        "hues": ["14,165,233", "20,184,166", "56,189,248"],
        "header_grad": "linear-gradient(125deg, #061c2e 0%, #0c4a6e 45%, #0284c7 80%, #0d9488 100%)",
        "dark_bg": "radial-gradient(circle at 20% 0%, #082a42 0%, #041320 50%, #020810 100%)",
        "light_bg": "radial-gradient(circle at 20% 0%, #e0f2fe 0%, #f0f9ff 48%, #ccfbf1 100%)",
        "orb_1": "radial-gradient(circle, #38bdf8, #0284c7 60%, transparent)",
        "orb_2": "radial-gradient(circle, #2dd4bf, #0d9488 60%, transparent)",
        "orb_3": "radial-gradient(circle, #60a5fa, #1d4ed8 60%, transparent)",
        "particle_style": "globe",
        "glyphs": ["N", "S", "L", "O", "29°S", "50°W", "⊕"],
    },
    "literature_cosmos": {
        "preset": "literature_cosmos",
        "title": "Língua Portuguesa & Literatura",
        "subtitle": "Páginas flutuantes em 3D e caligrafia luminosa interativa",
        "logo": "Aa",
        "primary": "#9333ea",
        "primary_2": "#ec4899",
        "floor_rgb": "147, 51, 234",
        "hues": ["168,85,247", "236,72,153", "192,132,252"],
        "header_grad": "linear-gradient(125deg, #1f0a36 0%, #581c87 45%, #9333ea 80%, #db2777 100%)",
        "dark_bg": "radial-gradient(circle at 20% 0%, #2a0f44 0%, #120720 50%, #07030e 100%)",
        "light_bg": "radial-gradient(circle at 20% 0%, #f3e8ff 0%, #faf5ff 48%, #fce7f3 100%)",
        "orb_1": "radial-gradient(circle, #c084fc, #9333ea 60%, transparent)",
        "orb_2": "radial-gradient(circle, #f472b6, #db2777 60%, transparent)",
        "orb_3": "radial-gradient(circle, #a78bfa, #7c3aed 60%, transparent)",
        "particle_style": "pages",
        "glyphs": ["A", "Ã", "§", "«»", "?!", "¶", "É", "—"],
    },
    "constellation": {
        "preset": "constellation",
        "title": "Constelação Educacional 3D",
        "subtitle": "Rede neural multidisciplinar em perspectiva 3D",
        "logo": "ED",
        "primary": "#4f46e5",
        "primary_2": "#0284c7",
        "floor_rgb": "79, 70, 229",
        "hues": ["99,102,241", "14,165,233", "16,185,129"],
        "header_grad": "linear-gradient(125deg, #0b1126 0%, #27246e 44%, #4f46e5 80%, #0284c7 100%)",
        "dark_bg": "radial-gradient(circle at 20% 0%, #11183b 0%, #070b18 48%, #04060f 100%)",
        "light_bg": "radial-gradient(circle at 20% 0%, #e0e7ff 0%, #eef2ff 45%, #dbeafe 100%)",
        "orb_1": "radial-gradient(circle, #818cf8, #4f46e5 60%, transparent)",
        "orb_2": "radial-gradient(circle, #38bdf8, #0ea5e9 60%, transparent)",
        "orb_3": "radial-gradient(circle, #34d399, #10b981 60%, transparent)",
        "particle_style": "constellation",
        "glyphs": ["★", "◆", "●", "▲", "✦"],
    },
}

SCENE_KEYWORDS: list[tuple[str, list[str]]] = [
    ("paleolithic", ["paleolitico", "pre-historia", "pre historia", "pedra lascada", "caverna", "cavernas", "rupestre", "nomade", "nomades", "cacadores", "coletores", "neolitico", "idade da pedra", "fogo na pre", "mamute", "hominideo", "sapiens"]),
    ("ancient_egypt", ["egito", "piramide", "piramides", "farao", "nilo", "mesopotamia", "grecia", "roma", "romano", "antiguidade", "hieroglifo", "esfinge", "atenas", "esparta", "babilonia"]),
    ("medieval_navigation", ["navegacoes", "caravela", "idade media", "feudalismo", "castelo", "descobrimento", "brasil colonial", "colonia", "indigenas", "escravidao", "formacao do povo", "imperio", "quilombo", "bandeirante", "gravatai", "farroupilha"]),
    ("industrial_tech", ["revolucao industrial", "industria", "maquina", "vapor", "fabrica", "cidadania", "republica", "constituicao", "democracia", "direitos", "eletricidade", "energia", "trabalho", "tecnologia"]),
    ("solar_system", ["sistema solar", "planeta", "planetas", "astronomia", "universo", "galaxia", "estrela", "estrelas", "lua", "sol", "rotacao", "translacao", "saturno", "marte", "espaco", "gravidade", "eclipse"]),
    ("dna_cells", ["dna", "genetica", "celula", "celulas", "corpo humano", "digestorio", "respiratorio", "circulatorio", "alimentacao", "saude", "vacina", "virus", "bacteria", "orgao", "sangue", "cerebro", "esqueleto", "biologia"]),
    ("water_cycle", ["ciclo da agua", "agua", "chuva", "nuvem", "nuvens", "evaporacao", "condensacao", "precipitacao", "infiltracao", "estados fisicos", "hidrosfera", "oceano", "rios", "saneamento"]),
    ("ecosystem_forest", ["ecossistema", "fotossintese", "floresta", "amazonia", "pampa", "mata atlantica", "cerrado", "caatinga", "pantanal", "bioma", "biomas", "planta", "plantas", "cadeia alimentar", "sustentabilidade", "meio ambiente", "reciclagem", "desmatamento", "animais"]),
    ("geometry_3d", ["matematica", "geometria", "fracao", "fracoes", "area", "perimetro", "volume", "equacao", "algebra", "porcentagem", "decimal", "decimais", "multiplicacao", "divisao", "poliedro", "triangulo", "pitagoras", "tabuada", "angulo"]),
    ("earth_geography", ["geografia", "mapa", "mapas", "cartografia", "regioes", "regiao", "rio grande do sul", "continente", "relevo", "clima", "urbanizacao", "populacao", "latitude", "longitude", "territorio", "municipio", "cidade"]),
    ("literature_cosmos", ["portugues", "lingua portuguesa", "literatura", "verbo", "verbos", "pontuacao", "gramatica", "poema", "poesia", "tirinha", "noticia", "redacao", "interpretacao", "leitura", "cronica", "genero textual", "ortografia", "figura de linguagem", "fabula", "conto"]),
]

SUBJECT_DEFAULT_SCENE = {
    "Matemática": "geometry_3d",
    "Língua Portuguesa": "literature_cosmos",
    "Ciências": "dna_cells",
    "História": "medieval_navigation",
    "Geografia": "earth_geography",
}

SUBJECT_BNCC_DEFAULT = {
    "Matemática": "EF05MA07",
    "Língua Portuguesa": "EF35LP03",
    "Ciências": "EF05CI02",
    "História": "EF05HI01",
    "Geografia": "EF05GE01",
}


def list_scenes_3d() -> list[dict[str, Any]]:
    return [dict(v) for v in SCENE_3D_CATALOG.values()]


def detect_scene_3d(subject: str, text: str, custom_title: str | None = None) -> dict[str, Any]:
    hay = _norm(f"{text} {subject}")
    best_preset = None
    best_hits = 0
    for preset, kws in SCENE_KEYWORDS:
        hits = sum(1 for kw in kws if kw in hay)
        if hits > best_hits:
            best_hits = hits
            best_preset = preset
    if not best_preset:
        best_preset = SUBJECT_DEFAULT_SCENE.get(subject, "constellation")
    scene = dict(SCENE_3D_CATALOG[best_preset])
    if custom_title:
        scene["title"] = custom_title
    return scene


def infer_subject_from_prompt(prompt: str, fallback: str = "História") -> str:
    hay = _norm(prompt)
    rules = [
        ("História", ["paleolitico", "neolitico", "pre-historia", "pre historia", "egito", "farao", "grecia", "roma", "idade media", "feudalismo", "revolucao", "brasil colonial", "navegacoes", "escravidao", "imperio", "republica", "historia", "cidadania", "patrimonio", "farroupilha"]),
        ("Ciências", ["sistema solar", "planeta", "celula", "dna", "agua", "fotossintese", "ecossistema", "corpo humano", "digestorio", "respiratorio", "vacina", "energia", "eletricidade", "ciencias", "biologia", "quimica", "fisica", "vulcao", "dinossauro"]),
        ("Matemática", ["fracao", "fracoes", "porcentagem", "decimal", "decimais", "geometria", "area", "perimetro", "equacao", "multiplicacao", "divisao", "tabuada", "poliedro", "angulo", "matematica", "troco", "calculo"]),
        ("Língua Portuguesa", ["verbo", "verbos", "pontuacao", "ortografia", "gramatica", "interpretacao", "genero textual", "tirinha", "noticia", "poema", "poesia", "literatura", "portugues", "redacao", "leitura", "fabula", "crase", "acentuacao"]),
        ("Geografia", ["geografia", "mapa", "mapas", "cartografia", "regioes", "bioma", "biomas", "relevo", "clima", "urbanizacao", "populacao", "continente", "rio grande do sul", "gravatai", "brasil", "territorio"]),
    ]
    best_subj = fallback if fallback and fallback != "ALL" else "História"
    best_score = 0
    for subj, kws in rules:
        sc = sum(1 for kw in kws if kw in hay)
        if sc > best_score:
            best_score = sc
            best_subj = subj
    return best_subj


def extract_clean_topic(prompt: str, subject: str) -> str:
    txt = (prompt or "").strip()
    if not txt:
        return f"Conceitos Essenciais de {subject}"
    # Remove verbos de comando comuns no início do pedido do professor
    cleaned = re.sub(
        r"^(crie|gere|faça|faca|monte|elabore|prepare|pesquise|quero|preciso de)\s+"
        r"(uma\s+aula\s+e\s+|um\s+plano\s+e\s+|aulas?\s+e\s+|atividades?\s+e\s+)?"
        r"(\d+\s+)?(quest[õo]es|perguntas|exerc[ií]cios|prova|avalia[çc][ãa]o|aula|conte[úu]do|atividade)?"
        r"\s*(de\s+m[úu]ltipla\s+escolha|objetivas|dissertativas|in[ée]ditas)?\s*(sobre|de|acerca\s+de|do|da|dos|das)?\s*",
        "",
        txt,
        flags=re.I,
    )
    cleaned = re.sub(r"\bpara\s+o\s+\d+[º°o]?\s*ano\b.*$", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\bcom\s+n[íi]vel\b.*$", "", cleaned, flags=re.I)
    cleaned = cleaned.strip(" .,;:-?!")
    if len(cleaned) < 3:
        cleaned = txt[:80]
    return cleaned[0].upper() + cleaned[1:]


# =============================================================================
# PESQUISA WEB REAL (WIKIPÉDIA PT-BR API OFICIAL) + FALLBACK OFFLINE CURADO
# =============================================================================
def _build_search_query(topic: str) -> str:
    # Remove parenteses longos e enumerações excessivas para acertar o artigo exato na Wikipédia
    q = re.sub(r"\([^)]*\)", "", topic or "").strip()
    q = re.split(r"[,;:]", q)[0].strip()
    words = q.split()
    if len(words) > 6:
        q = " ".join(words[:6])
    return q or topic


def web_research_wikipedia(query: str, limit: int = 2, timeout: float = 6.0) -> dict[str, Any]:
    if os.environ.get("EDUCA_DISABLE_WEB_SEARCH") == "1":
        return {"online": False, "sources": [], "facts": [], "raw_extract": ""}

    headers = {"User-Agent": "EDUCA-App/7.0 (Projeto Educacional Escolar; Python urllib)"}
    try:
        search_params = urllib.parse.urlencode({
            "action": "query",
            "list": "search",
            "srsearch": query,
            "srlimit": str(limit),
            "utf8": "1",
            "format": "json",
        })
        req = urllib.request.Request(f"https://pt.wikipedia.org/w/api.php?{search_params}", headers=headers)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            search_data = json.loads(resp.read().decode("utf-8"))
        hits = (search_data.get("query") or {}).get("search") or []
        if not hits:
            return {"online": True, "sources": [], "facts": [], "raw_extract": ""}

        page_ids = "|".join(str(h["pageid"]) for h in hits[:limit])
        ext_params = urllib.parse.urlencode({
            "action": "query",
            "prop": "extracts|info",
            "inprop": "url",
            "explaintext": "1",
            "exchars": "3400",
            "pageids": page_ids,
            "utf8": "1",
            "format": "json",
        })
        req2 = urllib.request.Request(f"https://pt.wikipedia.org/w/api.php?{ext_params}", headers=headers)
        with urllib.request.urlopen(req2, timeout=timeout) as resp2:
            ext_data = json.loads(resp2.read().decode("utf-8"))

        pages = (ext_data.get("query") or {}).get("pages") or {}
        sources: list[dict[str, str]] = []
        facts: list[str] = []
        raw_parts: list[str] = []

        for h in hits[:limit]:
            page = pages.get(str(h["pageid"])) or {}
            title = str(page.get("title") or h.get("title") or "").strip()
            url = str(page.get("fullurl") or f"https://pt.wikipedia.org/wiki/{urllib.parse.quote(title.replace(' ', '_'))}")
            extract = str(page.get("extract") or "").strip()
            # Remover cabeçalhos == Seção == da Wikipédia para extrair frases limpas
            clean_text = re.sub(r"==+[^=]+==+", "\n", extract)
            clean_text = re.sub(r"\s+", " ", clean_text).strip()
            snippet = clean_text[:280].rsplit(" ", 1)[0] + "..." if len(clean_text) > 280 else clean_text
            if title and snippet:
                sources.append({"title": title, "url": url, "snippet": snippet})
                raw_parts.append(f"[{title}] {clean_text[:1500]}")
            for sent in re.split(r"(?<=[.!?])\s+", clean_text):
                s = sent.strip()
                if 45 <= len(s) <= 230 and not re.search(r"ver tamb[ée]m|refer[êe]ncias|ligac[õo]es externas", s, re.I):
                    facts.append(s)

        return {"online": True, "sources": sources, "facts": facts[:14], "raw_extract": "\n\n".join(raw_parts)}
    except Exception:
        return {"online": False, "sources": [], "facts": [], "raw_extract": ""}


# Base pedagógica enriquecida para tópicos-chave (combinada com pesquisa web real!)
CURATED_TOPIC_PACKS: dict[str, dict[str, Any]] = {
    "paleolithic": {
        "bncc_code": "EF06HI03",
        "title": "Período Paleolítico (Idade da Pedra Lascada)",
        "summary": "O período mais longo da Pré-História: grupos humanos nômades, domínio do fogo, ferramentas de pedra lascada e arte rupestre nas cavernas.",
        "worked_example": "Exemplo de análise histórica: Ao observar pinturas rupestres de animais nas paredes das cavernas, os arqueólogos entendem como os grupos paleolíticos registravam a caça, a natureza e o cotidiano antes mesmo da invenção da escrita.",
        "flashcards": [
            {"q": "Por que o Paleolítico também é chamado de Idade da Pedra Lascada?", "a": "Porque os seres humanos lascavam pedras (como sílex) batendo uma contra a outra para criar pontas de lança e ferramentas cortantes."},
            {"q": "O que significa dizer que os grupos do Paleolítico eram nômades?", "a": "Que não tinham moradia fixa: mudavam de lugar constantemente em busca de caça, pesca, frutos e água."},
            {"q": "Qual foi a importância do domínio do fogo no Paleolítico?", "a": "Permitiu cozinhar alimentos, aquecer os grupos no frio, iluminar cavernas e afastar predadores."},
        ],
        "questions": [
            {
                "level": "Básico", "qtype": "MULTIPLA", "bncc_code": "EF06HI03",
                "stem": "Durante o Período Paleolítico, os grupos humanos mudavam constantemente de região em busca de frutos, raízes, caça e pesca. Como é chamado esse modo de vida sem moradia fixa?",
                "options": ["Sedentarismo urbano", "Nomadismo", "Feudalismo", "Industrialização"],
                "correct_index": 1,
                "explanation": "Os grupos paleolíticos eram nômades (caçadores-coletores), deslocando-se conforme a disponibilidade de alimentos e abrigo.",
            },
            {
                "level": "Básico", "qtype": "MULTIPLA", "bncc_code": "EF06HI03",
                "stem": "Qual descoberta tecnológica revolucionou a sobrevivência no Paleolítico ao permitir cozinhar alimentos, aquecer o corpo, iluminar cavernas e afastar animais predadores?",
                "options": ["A invenção da imprensa", "O domínio do fogo", "A construção de ferrovias", "O uso da bússola magnética"],
                "correct_index": 1,
                "explanation": "O controle do fogo transformou a alimentação (facilitando a digestão), a proteção e a convivência social ao redor das fogueiras.",
            },
            {
                "level": "Intermediário", "qtype": "MULTIPLA", "bncc_code": "EF06HI03",
                "stem": "Por que o Período Paleolítico é conhecido como 'Idade da Pedra Lascada'?",
                "options": [
                    "Porque todas as casas eram construídas com tijolos cozidos",
                    "Porque os instrumentos eram fabricados lascando pedras como o sílex para criar gumes e pontas",
                    "Porque já dominavam a fundição de ferro e aço",
                    "Porque registravam leis escritas em tábuas de argila",
                ],
                "correct_index": 1,
                "explanation": "Lascando rochas duras, ossos e madeira, os grupos paleolíticos produziam machados de mão, raspadores e pontas de lança.",
            },
            {
                "level": "Intermediário", "qtype": "MULTIPLA", "bncc_code": "EF06HI03",
                "stem": "As pinturas e gravuras feitas nas paredes das cavernas durante o Paleolítico — retratando animais, caçadas e mãos humanas com pigmentos naturais — são chamadas de:",
                "options": ["Arte rupestre", "Escrita cuneiforme", "Barroco colonial", "Cartografia digital"],
                "correct_index": 0,
                "explanation": "A arte rupestre (como em Lascaux, Altamira e na Serra da Capivara no Brasil) é uma das principais fontes arqueológicas da Pré-História.",
            },
            {
                "level": "Intermediário", "qtype": "MULTIPLA", "bncc_code": "EF06HI03",
                "stem": "Qual era a principal diferença entre o Paleolítico e o período seguinte (Neolítico)?",
                "options": [
                    "No Paleolítico havia agricultura em larga escala e cidades; no Neolítico eram nômades",
                    "No Paleolítico os humanos eram caçadores-coletores nômades; no Neolítico desenvolveram a agricultura, a domesticação de animais e o sedentarismo",
                    "No Paleolítico inventou-se a máquina a vapor",
                    "Não houve nenhuma mudança no modo de obtenção de alimentos",
                ],
                "correct_index": 1,
                "explanation": "A chamada Revolução Neolítica marcou o surgimento da agricultura e das primeiras aldeias fixas, diferentemente do nomadismo paleolítico.",
            },
            {
                "level": "Desafio", "qtype": "DISSERTATIVA", "bncc_code": "EF06HI03",
                "stem": "Explique com suas palavras por que o domínio do fogo e a vida em grupo foram fundamentais para a sobrevivência dos seres humanos no Período Paleolítico.",
                "options": [],
                "correct_index": None,
                "answer_text": "O fogo garantiu calor, iluminação, proteção contra predadores e alimentos cozidos mais nutritivos; a cooperação em grupo facilitou a caça, a coleta e a transmissão de técnicas de sobrevivência.",
                "explanation": "Avalia compreensão das adaptações tecnológicas e sociais da Pré-História.",
            },
        ],
    },
    "ancient_egypt": {
        "bncc_code": "EF06HI07",
        "title": "Egito Antigo: Rio Nilo, Faraós e Pirâmides",
        "summary": "Como as cheias férteis do Rio Nilo possibilitaram uma das maiores civilizações da Antiguidade, marcada pela escrita hieroglífica e arquitetura monumental.",
        "worked_example": "Exemplo de análise: Heródoto chamou o Egito de 'dádiva do Nilo' porque, em meio ao deserto do Saara, as cheias anuais depositavam húmus fértil garantindo colheitas de trigo e cevada.",
        "flashcards": [
            {"q": "Por que o Rio Nilo foi essencial para o Egito Antigo?", "a": "Suas cheias depositavam sedimentos férteis (húmus) nas margens, permitindo a agricultura em meio ao deserto."},
            {"q": "Como se chamava o sistema de escrita sagrada dos antigos egípcios?", "a": "Hieróglifos."},
        ],
        "questions": [
            {
                "level": "Básico", "qtype": "MULTIPLA", "bncc_code": "EF06HI07",
                "stem": "O historiador grego Heródoto afirmou que 'o Egito é uma dádiva do Nilo'. Essa frase destaca que o Rio Nilo:",
                "options": ["Impedia completamente o comércio na região", "Garantia água e solo fértil após suas cheias anuais, sustentando a agricultura", "Congelava durante todo o ano", "Era usado apenas para corridas de carruagens"],
                "correct_index": 1,
                "explanation": "As cheias regulares do Nilo fertilizavam as margens com húmus, possibilitando abundantes colheitas em plena região desértica.",
            },
            {
                "level": "Básico", "qtype": "MULTIPLA", "bncc_code": "EF06HI07",
                "stem": "Qual era o principal propósito das grandes pirâmides construídas no Egito Antigo, como as de Gizé?",
                "options": ["Servir de túmulos monumentais para os faraós", "Armazenar barcos de guerra romanos", "Funcionar como usinas hidrelétricas", "Servir de estádios olímpicos"],
                "correct_index": 0,
                "explanation": "As pirâmides eram tumbas reais ligadas à crença egípcia na vida após a morte e na preservação do corpo por meio da mumificação.",
            },
            {
                "level": "Intermediário", "qtype": "MULTIPLA", "bncc_code": "EF06HI07",
                "stem": "Como era chamada a escrita formada por símbolos e desenhos utilizada em templos, monumentos e papiros do Egito Antigo?",
                "options": ["Alfabeto cirílico", "Escrita hieroglífica", "Código Morse", "Escrita braille"],
                "correct_index": 1,
                "explanation": "Os hieróglifos combinavam sinais ideográficos e fonéticos, decifrados modernamente graças à Pedra de Roseta.",
            },
            {
                "level": "Desafio", "qtype": "DISSERTATIVA", "bncc_code": "EF06HI07",
                "stem": "Explique a relação entre a religiosidade egípcia (crença na vida após a morte) e a prática da mumificação.",
                "options": [], "correct_index": None,
                "answer_text": "Os egípcios acreditavam que a alma precisava reencontrar o corpo preservado para continuar existindo após a morte; por isso desenvolveram técnicas avançadas de mumificação.",
                "explanation": "Conecta crenças religiosas, ciência/anatomia e rituais funerários egípcios.",
            },
        ],
    },
    "solar_system": {
        "bncc_code": "EF05CI11",
        "title": "Sistema Solar: Planetas, Rotação e Translação",
        "summary": "A estrutura do Sistema Solar ao redor do Sol, os planetas rochosos e gasosos, e os movimentos da Terra que criam dias, noites e estações do ano.",
        "worked_example": "Exemplo prático: A rotação da Terra em torno do próprio eixo dura cerca de 24 horas (criando dia e noite), enquanto a translação ao redor do Sol dura ~365 dias e 6 horas (1 ano).",
        "flashcards": [
            {"q": "Quais são os 4 planetas rochosos mais próximos do Sol?", "a": "Mercúrio, Vênus, Terra e Marte."},
            {"q": "Qual movimento da Terra produz os dias e as noites?", "a": "O movimento de rotação (duração aproximada de 24 horas)."},
        ],
        "questions": [
            {
                "level": "Básico", "qtype": "MULTIPLA", "bncc_code": "EF05CI11",
                "stem": "Qual movimento realizado pela Terra em torno de seu próprio eixo provoca a sucessão dos dias e das noites?",
                "options": ["Translação", "Rotação", "Erosão", "Condensação"],
                "correct_index": 1,
                "explanation": "A rotação dura cerca de 24 horas, alternando a face do planeta voltada para o Sol (dia) e a face oposta (noite).",
            },
            {
                "level": "Básico", "qtype": "MULTIPLA", "bncc_code": "EF05CI11",
                "stem": "Qual é o maior planeta do Sistema Solar, conhecido por ser um gigante gasoso com a Grande Mancha Vermelha?",
                "options": ["Marte", "Vênus", "Júpiter", "Mercúrio"],
                "correct_index": 2,
                "explanation": "Júpiter é o maior planeta do Sistema Solar, composto principalmente por hidrogênio e hélio.",
            },
            {
                "level": "Intermediário", "qtype": "MULTIPLA", "bncc_code": "EF05CI11",
                "stem": "Qual combinação de fatores explica a existência das quatro estações do ano na Terra?",
                "options": [
                    "Apenas a cor dos oceanos",
                    "O movimento de translação ao redor do Sol somado à inclinação do eixo terrestre",
                    "O brilho das estrelas distantes",
                    "As fases da Lua cheia",
                ],
                "correct_index": 1,
                "explanation": "Por causa da inclinação (~23,5°) do eixo da Terra durante a translação, os hemisférios Norte e Sul recebem diferentes intensidades de luz solar ao longo do ano.",
            },
            {
                "level": "Desafio", "qtype": "DISSERTATIVA", "bncc_code": "EF05CI11",
                "stem": "Diferencie o movimento de rotação do movimento de translação da Terra, citando a duração aproximada de cada um.",
                "options": [], "correct_index": None,
                "answer_text": "Rotação é o giro da Terra em torno do próprio eixo (~24 horas, origina dia e noite); translação é a órbita completa ao redor do Sol (~365 dias e 6 horas, origina o ano e, com a inclinação axial, as estações).",
                "explanation": "Verifica domínio dos dois movimentos fundamentais da Terra.",
            },
        ],
    },
    "dna_cells": {
        "bncc_code": "EF06CI05",
        "title": "Células, DNA e Organização dos Seres Vivos",
        "summary": "A célula como unidade básica da vida, o papel do DNA no núcleo celular e como tecidos e órgãos trabalham integrados no corpo humano.",
        "worked_example": "Exemplo prático: Assim como tijolos formam uma parede, trilhões de células especializadas formam tecidos (como músculos e pele), órgãos e sistemas do nosso corpo.",
        "flashcards": [
            {"q": "Qual é a unidade fundamental de todos os seres vivos?", "a": "A célula."},
            {"q": "Qual a função principal do DNA nas células?", "a": "Armazenar as informações genéticas que orientam o funcionamento e as características do organismo."},
        ],
        "questions": [
            {
                "level": "Básico", "qtype": "MULTIPLA", "bncc_code": "EF06CI05",
                "stem": "Qual estrutura microscópica é considerada a unidade básica estrutural e funcional de todos os seres vivos?",
                "options": ["A célula", "O mineral", "O fóssil", "O planeta"],
                "correct_index": 0,
                "explanation": "Todos os organismos vivos (unicelulares ou pluricelulares) são constituídos por células.",
            },
            {
                "level": "Intermediário", "qtype": "MULTIPLA", "bncc_code": "EF06CI05",
                "stem": "Qual é a principal função da molécula de DNA encontrada no núcleo das células eucariontes?",
                "options": [
                    "Bombear sangue pelos vasos",
                    "Armazenar e transmitir as informações genéticas do organismo",
                    "Realizar a mastigação dos alimentos",
                    "Produzir energia elétrica externa",
                ],
                "correct_index": 1,
                "explanation": "O DNA (ácido desoxirribonucleico) guarda o código genético que controla as funções celulares e a hereditariedade.",
            },
            {
                "level": "Intermediário", "qtype": "MULTIPLA", "bncc_code": "EF06CI05",
                "stem": "Na organização do corpo humano, qual é a ordem crescente correta do nível mais simples ao mais complexo?",
                "options": [
                    "Sistema → Órgão → Tecido → Célula",
                    "Célula → Tecido → Órgão → Sistema",
                    "Órgão → Célula → Sistema → Tecido",
                    "Tecido → Sistema → Célula → Órgão",
                ],
                "correct_index": 1,
                "explanation": "Conjuntos de células formam tecidos; tecidos formam órgãos; órgãos atuam juntos em sistemas.",
            },
            {
                "level": "Desafio", "qtype": "DISSERTATIVA", "bncc_code": "EF06CI05",
                "stem": "Explique com suas palavras a importância da membrana plasmática para o funcionamento de uma célula.",
                "options": [], "correct_index": None,
                "answer_text": "A membrana plasmática envolve a célula e controla de forma seletiva o que entra (nutrientes, oxigênio) e o que sai (resíduos), mantendo o equilíbrio interno celular.",
                "explanation": "Avalia compreensão de permeabilidade seletiva e estrutura celular básica.",
            },
        ],
    },
    "industrial_tech": {
        "bncc_code": "EF08HI03",
        "title": "Revolução Industrial: Máquinas, Trabalho e Cidades",
        "summary": "A passagem da produção artesanal para as fábricas movidas a vapor na Inglaterra do século XVIII e suas transformações sociais e urbanas.",
        "worked_example": "Exemplo histórico: Antes das fábricas, um artesão produzia um tecido inteiro em casa; com o tear mecânico e a máquina a vapor, a produção se multiplicou em larga escala nas cidades industriais.",
        "flashcards": [
            {"q": "Onde começou a Primeira Revolução Industrial no século XVIII?", "a": "Na Inglaterra, impulsionada pelo carvão mineral, ferro, capitais e máquinas a vapor."},
            {"q": "Qual foi o principal combustível da Primeira Revolução Industrial?", "a": "O carvão mineral (usado para gerar vapor)."},
        ],
        "questions": [
            {
                "level": "Básico", "qtype": "MULTIPLA", "bncc_code": "EF08HI03",
                "stem": "Em qual país teve início a Primeira Revolução Industrial no século XVIII?",
                "options": ["Brasil", "Inglaterra", "Japão", "Egito"],
                "correct_index": 1,
                "explanation": "A Inglaterra reuniu reservas de carvão e ferro, forte marinha mercante, acúmulo de capital e inovações mecânicas.",
            },
            {
                "level": "Intermediário", "qtype": "MULTIPLA", "bncc_code": "EF08HI03",
                "stem": "Qual inovação tecnológica foi símbolo da Primeira Revolução Industrial ao impulsionar teares, locomotivas e navios?",
                "options": ["A máquina a vapor", "O satélite artificial", "A energia nuclear", "O smartphone"],
                "correct_index": 0,
                "explanation": "Aperfeiçoada por James Watt, a máquina a vapor mecanizou a produção fabril e revolucionou os transportes.",
            },
            {
                "level": "Intermediário", "qtype": "MULTIPLA", "bncc_code": "EF08HI03",
                "stem": "Entre os impactos sociais iniciais da Revolução Industrial, destacou-se:",
                "options": [
                    "O fim imediato de todas as cidades",
                    "O intenso êxodo rural, o crescimento acelerado das cidades e longas jornadas de trabalho nas fábricas",
                    "A substituição completa da escrita por pinturas rupestres",
                    "A redução da produção de tecidos",
                ],
                "correct_index": 1,
                "explanation": "Milhares de trabalhadores migraram do campo para as cidades industriais enfrentando longas jornadas até conquistarem direitos trabalhistas.",
            },
            {
                "level": "Desafio", "qtype": "DISSERTATIVA", "bncc_code": "EF08HI03",
                "stem": "Compare o trabalho artesanal (antes da Revolução Industrial) com o trabalho fabril (após a mecanização).",
                "options": [], "correct_index": None,
                "answer_text": "No artesanato, o trabalhador conhecia todas as etapas, usava ferramentas manuais e controlava seu ritmo; na fábrica, o trabalho foi dividido em tarefas repetitivas, subordinado ao ritmo das máquinas e ao salário.",
                "explanation": "Explora a transformação na organização do trabalho e da produção.",
            },
        ],
    },
}


# =============================================================================
# SINTETIZADOR INTELIGENTE DE QUESTÕES E AULAS (USA FATOS REAIS DA WEB + CURADORIA)
# =============================================================================
def _build_mc_dict(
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
    clean_d = []
    for d in distractors:
        s = d.strip()
        if s and s != correct_text.strip() and s not in clean_d:
            clean_d.append(s)
    while len(clean_d) < 3:
        clean_d.append(f"Nenhuma relação direta com o conceito estudado ({len(clean_d) + 1})")
    opts = [correct_text.strip()] + clean_d[:3]
    rng.shuffle(opts)
    c_idx = opts.index(correct_text.strip())
    return {
        "subject": subject,
        "grade": grade,
        "bncc_code": bncc_code,
        "level": level,
        "qtype": "MULTIPLA",
        "stem": stem,
        "options": opts,
        "correct_index": c_idx,
        "answer_text": f"{LETTERS[c_idx]} ({correct_text.strip()})",
        "explanation": explanation,
    }


def _synthesize_questions_from_web_facts(
    topic: str,
    subject: str,
    grade: str,
    bncc: str,
    facts: list[str],
    count: int,
    qtype_mode: str,
    difficulty: str,
    rng: random.Random,
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    levels = ["Básico", "Intermediário", "Desafio"] if difficulty == "Misto" else [difficulty]

    generic_distractors = [
        f"Trata-se de um fenômeno que nunca ocorreu nem possui registros estudados em {subject}.",
        f"Esse tema não apresenta nenhuma relação com {topic}, referindo-se apenas a cálculos abstratos isolados.",
        f"Consiste exclusivamente em um costume moderno criado apenas na última década.",
        f"Não envolve transformação, contexto histórico ou explicação científica observável.",
        f"É uma regra opcional sem impacto na compreensão de {topic}.",
    ]

    # 1. Questões objetivas construídas a partir das afirmações reais pesquisadas
    used_facts = facts[:max(count, 6)]
    if qtype_mode != "DISSERTATIVA":
        for idx, fact in enumerate(used_facts):
            if len(results) >= (count - 1 if qtype_mode == "MIX" and count >= 3 else count):
                break
            short_fact = fact if len(fact) <= 165 else fact[:162].rsplit(" ", 1)[0] + "..."
            lvl = levels[idx % len(levels)]
            if idx % 2 == 0:
                stem = f"Com base nas pesquisas e estudos sobre '{topic}' ({subject}), assinale a alternativa CORRETA:"
            else:
                stem = f"Qual das afirmações abaixo descreve corretamente uma característica importante de '{topic}'?"
            pool_d = [d for d in generic_distractors]
            rng.shuffle(pool_d)
            results.append(
                _build_mc_dict(
                    subject=subject,
                    grade=grade,
                    bncc_code=bncc,
                    level=lvl,
                    stem=stem,
                    correct_text=short_fact,
                    distractors=pool_d[:3],
                    explanation=f"Afirmação fundamentada na pesquisa sobre {topic}: {short_fact}",
                    rng=rng,
                )
            )

        # Caso ainda falte alguma objetiva (sem internet ou poucos fatos), sintetiza questão contextual pedagógica
        templates_fallback = [
            (
                f"Ao estudar '{topic}' em {subject} ({grade}), qual atitude favorece melhor a compreensão do conteúdo?",
                f"Relacionar os conceitos principais de {topic} com exemplos concretos, fontes confiáveis e resolução passo a passo",
                [
                    "Decorar palavras isoladas sem entender seu significado",
                    "Ignorar o contexto e o enunciado das atividades",
                    "Desconsiderar registros, exemplos e observações práticas",
                ],
                f"A aprendizagem significativa de {topic} combina compreensão conceitual e aplicação prática.",
            ),
            (
                f"Por que o tema '{topic}' faz parte do currículo escolar de {subject} ({bncc})?",
                f"Porque desenvolve o pensamento crítico e ajuda o estudante a compreender fenômenos e situações ligadas a {topic}",
                [
                    "Porque substitui completamente todas as outras áreas do conhecimento",
                    "Porque serve apenas para memorização mecânica sem aplicação",
                    "Porque não possui conexão com a vida em sociedade ou a natureza",
                ],
                f"A habilidade {bncc} integra {topic} à formação cidadã e científica dos estudantes.",
            ),
        ]
        fb_i = 0
        while len(results) < (count - 1 if qtype_mode == "MIX" and count >= 3 else count):
            t_stem, t_ok, t_dis, t_exp = templates_fallback[fb_i % len(templates_fallback)]
            fb_i += 1
            results.append(_build_mc_dict(subject, grade, bncc, levels[len(results) % len(levels)], t_stem, t_ok, t_dis, t_exp, rng))

    # 2. Questões dissertativas (se modo MIX ou DISSERTATIVA)
    diss_prompts = [
        (
            f"Explique, com suas palavras, o que caracteriza '{topic}' e cite ao menos um exemplo ou importância desse tema em {subject}.",
            facts[0] if facts else f"Espera-se que o estudante defina os pontos centrais de {topic} com clareza e apresente um exemplo coerente.",
            f"Avalia capacidade de síntese e argumentação escrita sobre {topic}.",
        ),
        (
            f"Com base no que foi estudado em sala sobre '{topic}', descreva dois aspectos principais que ajudam a compreender esse tema.",
            " ".join(facts[:2]) if len(facts) >= 2 else f"O estudante deve citar dois elementos ou características essenciais ligadas a {topic}.",
            f"Verifica organização de ideias e domínio conceitual na habilidade {bncc}.",
        ),
    ]
    d_i = 0
    while len(results) < count:
        ds, da, de = diss_prompts[d_i % len(diss_prompts)]
        d_i += 1
        results.append({
            "subject": subject,
            "grade": grade,
            "bncc_code": bncc,
            "level": "Desafio" if difficulty == "Misto" else difficulty,
            "qtype": "DISSERTATIVA",
            "stem": ds,
            "options": [],
            "correct_index": None,
            "answer_text": da,
            "explanation": de,
        })

    return results[:count]


# =============================================================================
# CHAMADA A PROVEDORES LLM EXTERNOS (GEMINI COM GOOGLE SEARCH / OPENAI / OLLAMA)
# =============================================================================
def _extract_json_block(text: str) -> dict[str, Any]:
    raw = (text or "").strip()
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw, flags=re.S)
    if m:
        raw = m.group(1)
    else:
        start = raw.find("{")
        end = raw.rfind("}")
        if start != -1 and end != -1 and end > start:
            raw = raw[start:end + 1]
    return json.loads(raw)


def _build_llm_prompt(
    prompt: str,
    subject: str,
    grade: str,
    question_count: int,
    qtype_mode: str,
    difficulty: str,
    include_lesson: bool,
    web_context: str,
) -> str:
    presets_list = ", ".join(SCENE_3D_CATALOG.keys())
    return (
        "Você é a EDUCA IA, um especialista pedagógico brasileiro de altíssimo nível alinhado à BNCC.\n"
        f"Pedido do professor: {prompt}\n"
        f"Disciplina obrigatória: {subject}\n"
        f"Série/Ano: {grade}\n"
        f"Quantidade de questões: {question_count} (Formato: {qtype_mode} | Dificuldade: {difficulty})\n"
        f"Incluir aula estruturada: {'SIM' if include_lesson else 'NÃO'}\n"
        + (f"\nContexto pesquisado na Web:\n{web_context[:2600]}\n" if web_context else "")
        + "\nResponda EXCLUSIVAMENTE com um JSON válido no formato:\n"
        "{\n"
        '  "scene_preset": "<escolha EXATAMENTE um destes: ' + presets_list + '>",\n'
        '  "scene_title": "Nome curto e empolgante do cenário 3D para este tema",\n'
        '  "bncc_code": "EF05XX01",\n'
        '  "lesson": {\n'
        '    "title": "Título da Aula",\n'
        '    "summary": "Resumo claro em 1-2 frases",\n'
        '    "body": "Explicação didática rica dividida em parágrafos",\n'
        '    "worked_example": "Exemplo prático ou análise guiada para sala de aula",\n'
        '    "flashcards": [{"q": "Pergunta", "a": "Resposta"}]\n'
        "  },\n"
        '  "questions": [\n'
        "    {\n"
        '      "level": "Básico | Intermediário | Desafio",\n'
        '      "qtype": "MULTIPLA | DISSERTATIVA",\n'
        '      "bncc_code": "EF05XX01",\n'
        '      "stem": "Enunciado claro e contextualizado",\n'
        '      "options": ["Alt A", "Alt B", "Alt C", "Alt D"],\n'
        '      "correct_index": 0,\n'
        '      "answer_text": "A (Alt A) ou resposta esperada",\n'
        '      "explanation": "Explicação pedagógica curta"\n'
        "    }\n"
        "  ]\n"
        "}\n"
        "Regras obrigatórias: português do Brasil impecável; questões de múltipla escolha com exatamente 4 alternativas e apenas 1 correta; "
        "escolha scene_preset que combine exatamente com o tema (ex.: paleolithic para Paleolítico/Pré-História, solar_system para Sistema Solar, ancient_egypt para Egito/Antiguidade, dna_cells para Biologia/DNA)."
    )


def _call_gemini(
    api_key: str,
    model: str,
    full_prompt: str,
    use_google_search: bool = True,
) -> tuple[dict[str, Any], list[dict[str, str]]]:
    model_id = model.strip() or "gemini-2.5-flash"
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{urllib.parse.quote(model_id)}:generateContent?key={urllib.parse.quote(api_key)}"
    body: dict[str, Any] = {
        "contents": [{"role": "user", "parts": [{"text": full_prompt}]}],
        "generationConfig": {"temperature": 0.65},
    }
    if use_google_search:
        body["tools"] = [{"google_search": {}}]
    else:
        body["generationConfig"]["responseMimeType"] = "application/json"

    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=45) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    cand = (data.get("candidates") or [{}])[0]
    parts = ((cand.get("content") or {}).get("parts") or [])
    text = "\n".join(str(p.get("text") or "") for p in parts)
    parsed = _extract_json_block(text)

    extra_sources: list[dict[str, str]] = []
    gm = cand.get("groundingMetadata") or {}
    for ch in gm.get("groundingChunks") or []:
        web = ch.get("web") or {}
        if web.get("uri"):
            extra_sources.append({
                "title": str(web.get("title") or "Fonte Google Search"),
                "url": str(web["uri"]),
                "snippet": "Fonte verificada via Google Search Grounding (Gemini).",
            })
    return parsed, extra_sources


def _call_openai_compat(
    api_key: str,
    model: str,
    base_url: str,
    full_prompt: str,
) -> dict[str, Any]:
    endpoint = (base_url.strip().rstrip("/") or "https://api.openai.com/v1")
    if not endpoint.endswith("/chat/completions"):
        endpoint += "/chat/completions"
    headers = {"Content-Type": "application/json"}
    if api_key.strip():
        headers["Authorization"] = f"Bearer {api_key.strip()}"
    payload = {
        "model": model.strip() or "gpt-4.1-mini",
        "messages": [
            {"role": "system", "content": "Você responde apenas em JSON válido em Português do Brasil."},
            {"role": "user", "content": full_prompt},
        ],
        "temperature": 0.65,
    }
    req = urllib.request.Request(endpoint, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=45) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    content = (((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "")
    return _extract_json_block(content)


def _normalize_llm_output(
    parsed: dict[str, Any],
    subject: str,
    grade: str,
    topic: str,
    include_lesson: bool,
) -> tuple[dict[str, Any], dict[str, Any] | None, list[dict[str, Any]]]:
    preset = str(parsed.get("scene_preset") or "").strip()
    scene_title = str(parsed.get("scene_title") or "").strip()
    if preset in SCENE_3D_CATALOG:
        scene = dict(SCENE_3D_CATALOG[preset])
        if scene_title:
            scene["title"] = scene_title
    else:
        scene = detect_scene_3d(subject, f"{topic} {scene_title}", custom_title=scene_title or None)

    bncc_default = str(parsed.get("bncc_code") or SUBJECT_BNCC_DEFAULT.get(subject, "GERAL")).strip().upper()

    lesson_obj = None
    if include_lesson and isinstance(parsed.get("lesson"), dict):
        ls = parsed["lesson"]
        fcs = []
        for f in ls.get("flashcards") or []:
            if isinstance(f, dict) and f.get("q") and f.get("a"):
                fcs.append({"q": str(f["q"]).strip(), "a": str(f["a"]).strip()})
        lesson_obj = {
            "subject": subject,
            "grade": grade,
            "bncc_code": bncc_default,
            "title": str(ls.get("title") or topic).strip(),
            "summary": str(ls.get("summary") or "").strip(),
            "body": str(ls.get("body") or "").strip(),
            "worked_example": str(ls.get("worked_example") or "").strip(),
            "flashcards": fcs,
            "scene_3d": scene,
        }

    questions: list[dict[str, Any]] = []
    for q in parsed.get("questions") or []:
        if not isinstance(q, dict) or not str(q.get("stem") or "").strip():
            continue
        qtype = str(q.get("qtype") or "MULTIPLA").strip().upper()
        if qtype not in ("MULTIPLA", "DISSERTATIVA"):
            qtype = "MULTIPLA"
        options = [str(o).strip() for o in (q.get("options") or []) if str(o).strip()] if qtype == "MULTIPLA" else []
        c_idx = q.get("correct_index")
        if qtype == "MULTIPLA":
            c_idx = int(c_idx) if c_idx is not None and 0 <= int(c_idx) < len(options) else 0
            ans_text = str(q.get("answer_text") or (f"{LETTERS[c_idx]} ({options[c_idx]})" if options else "")).strip()
        else:
            c_idx = None
            ans_text = str(q.get("answer_text") or "Resposta aberta conforme explicação pedagógica.").strip()
        questions.append({
            "subject": subject,
            "grade": grade,
            "bncc_code": str(q.get("bncc_code") or bncc_default).strip().upper(),
            "level": str(q.get("level") or "Intermediário").strip(),
            "qtype": qtype,
            "stem": str(q["stem"]).strip(),
            "options": options,
            "correct_index": c_idx,
            "answer_text": ans_text,
            "explanation": str(q.get("explanation") or "").strip(),
        })
    return scene, lesson_obj, questions


# =============================================================================
# ORQUESTRADOR PRINCIPAL DA EDUCA IA v7.0
# =============================================================================
def generate_with_ai(
    prompt: str,
    subject: str | None = None,
    grade: str = "5º Ano",
    question_count: int = 4,
    qtype_mode: str = "MIX",
    difficulty: str = "Misto",
    include_lesson: bool = True,
    web_search: bool = True,
    ai_config: dict[str, Any] | None = None,
    locked_subject: str | None = None,
) -> dict[str, Any]:
    cfg = ai_config or {}
    clean_prompt = (prompt or "").strip()
    if not clean_prompt:
        raise ValueError("Descreva o tema ou pedido para a IA gerar.")

    resolved_subject = locked_subject or (subject if subject and subject != "ALL" else infer_subject_from_prompt(clean_prompt))
    topic = extract_clean_topic(clean_prompt, resolved_subject)
    count = max(1, min(12, int(question_count or 4)))
    qtype_norm = (qtype_mode or "MIX").strip().upper()

    # 1. Busca Web Real (Wikipédia PT-BR) se habilitada
    search_term = _build_search_query(topic)
    research = web_research_wikipedia(search_term, limit=2) if web_search else {"online": False, "sources": [], "facts": [], "raw_extract": ""}
    if web_search and not research["sources"]:
        research = web_research_wikipedia(f"{search_term} {resolved_subject}", limit=2)

    provider = str(cfg.get("provider") or "auto").strip().lower()
    # Segredos são lidos exclusivamente do ambiente do processo. Nunca são
    # aceitos via payload do navegador nem recuperados de app_settings/SQLite.
    model = str(cfg.get("model") or "").strip()
    base_url = str(cfg.get("base_url") or "").strip()
    api_key = ""
    if provider in ("auto", "gemini") and os.environ.get("GEMINI_API_KEY", "").strip():
        api_key = os.environ["GEMINI_API_KEY"].strip()
        if provider == "auto":
            provider = "gemini"
    elif provider in ("auto", "openai_compat") and os.environ.get("OPENAI_API_KEY", "").strip():
        api_key = os.environ["OPENAI_API_KEY"].strip()
        if provider == "auto":
            provider = "openai_compat"
    elif provider in ("gemini", "openai_compat") and os.environ.get("EDUCA_AI_API_KEY", "").strip():
        api_key = os.environ["EDUCA_AI_API_KEY"].strip()
    elif provider == "auto" and os.environ.get("EDUCA_AI_API_KEY", "").strip():
        # Uma chave genérica legada precisa de provedor explícito para evitar
        # inferir o serviço pelo formato do segredo.
        generic_provider = os.environ.get("EDUCA_AI_PROVIDER", "gemini").strip().lower()
        if generic_provider in ("gemini", "openai_compat"):
            provider = generic_provider
            api_key = os.environ["EDUCA_AI_API_KEY"].strip()

    llm_error = ""
    # 2. Tenta LLM Externo de Alto Poder (Gemini com Google Search ou OpenAI/Groq/Ollama) se configurado
    if provider == "gemini" and api_key:
        try:
            full_prompt = _build_llm_prompt(clean_prompt, resolved_subject, grade, count, qtype_norm, difficulty, include_lesson, research["raw_extract"])
            parsed, g_sources = _call_gemini(api_key, model or "gemini-2.5-flash", full_prompt, use_google_search=web_search)
            scene, lesson_obj, questions = _normalize_llm_output(parsed, resolved_subject, grade, topic, include_lesson)
            if questions:
                all_sources = (g_sources + research["sources"])[:5]
                return {
                    "engine_used": f"Google Gemini ({model or 'gemini-2.5-flash'})" + (" + Google Search" if web_search else ""),
                    "web_searched": bool(all_sources or web_search),
                    "sources": all_sources,
                    "topic": topic,
                    "subject": resolved_subject,
                    "grade": grade,
                    "scene_3d": scene,
                    "lesson": lesson_obj,
                    "questions": questions[:count],
                }
        except Exception as exc:
            llm_error = f"Fallback ativado (Gemini indisponível: {exc})"
    elif provider == "openai_compat" and (api_key or base_url):
        try:
            full_prompt = _build_llm_prompt(clean_prompt, resolved_subject, grade, count, qtype_norm, difficulty, include_lesson, research["raw_extract"])
            parsed = _call_openai_compat(api_key, model or "gpt-4.1-mini", base_url, full_prompt)
            scene, lesson_obj, questions = _normalize_llm_output(parsed, resolved_subject, grade, topic, include_lesson)
            if questions:
                return {
                    "engine_used": f"LLM Externo ({model or 'gpt-4.1-mini'})" + (" + Pesquisa Web" if research["sources"] else ""),
                    "web_searched": bool(research["sources"]),
                    "sources": research["sources"],
                    "topic": topic,
                    "subject": resolved_subject,
                    "grade": grade,
                    "scene_3d": scene,
                    "lesson": lesson_obj,
                    "questions": questions[:count],
                }
        except Exception as exc:
            llm_error = f"Fallback ativado (LLM externo indisponível: {exc})"

    # 3. Motor EDUCA IA Integrado (Zero-Key + Pesquisa Web Real + Curadoria BNCC + Cena 3D)
    scene = detect_scene_3d(resolved_subject, f"{clean_prompt} {topic}")
    rng = random.Random()
    curated = CURATED_TOPIC_PACKS.get(scene["preset"])
    # Só usa o pacote curado diretamente se o tema pedido realmente bater com aquele tópico curado
    use_curated = False
    if curated:
        hay = _norm(f"{clean_prompt} {topic}")
        curated_checks = {
            "paleolithic": ["paleolitico", "pedra lascada", "pre-historia", "pre historia", "caverna", "rupestre"],
            "ancient_egypt": ["egito", "piramide", "farao", "nilo", "hieroglifo"],
            "solar_system": ["sistema solar", "planeta", "rotacao", "translacao", "astronomia"],
            "dna_cells": ["dna", "celula", "genetica", "corpo humano"],
            "industrial_tech": ["revolucao industrial", "maquina a vapor", "fabrica"],
        }
        if any(k in hay for k in curated_checks.get(scene["preset"], [])):
            use_curated = True

    bncc = curated["bncc_code"] if use_curated else SUBJECT_BNCC_DEFAULT.get(resolved_subject, "GERAL")

    if use_curated and curated:
        lesson_title = curated["title"]
        body_parts = [curated["summary"]]
        if research["facts"]:
            body_parts.append("Síntese da Pesquisa Web:\n" + "\n\n".join(research["facts"][:3]))
        else:
            body_parts.append(
                "Pontos fundamentais para trabalhar em sala:\n"
                + "\n".join(f"- {fc['q']} {fc['a']}" for fc in curated["flashcards"])
            )
        lesson_obj = {
            "subject": resolved_subject,
            "grade": grade,
            "bncc_code": bncc,
            "title": lesson_title,
            "summary": curated["summary"],
            "body": "\n\n".join(body_parts),
            "worked_example": curated["worked_example"],
            "flashcards": list(curated["flashcards"]),
            "scene_3d": scene,
        } if include_lesson else None

        pool_q = []
        for cq in curated["questions"]:
            if qtype_norm == "MULTIPLA" and cq["qtype"] != "MULTIPLA":
                continue
            if qtype_norm == "DISSERTATIVA" and cq["qtype"] != "DISSERTATIVA":
                continue
            q_copy = {
                "subject": resolved_subject,
                "grade": grade,
                "bncc_code": cq.get("bncc_code") or bncc,
                "level": cq["level"] if difficulty == "Misto" else difficulty,
                "qtype": cq["qtype"],
                "stem": cq["stem"],
                "options": list(cq.get("options") or []),
                "correct_index": cq.get("correct_index"),
                "answer_text": cq.get("answer_text") or (
                    f"{LETTERS[cq['correct_index']]} ({cq['options'][cq['correct_index']]})"
                    if cq.get("correct_index") is not None and cq.get("options")
                    else ""
                ),
                "explanation": cq.get("explanation") or "",
            }
            pool_q.append(q_copy)
        if len(pool_q) < count:
            extra = _synthesize_questions_from_web_facts(
                topic=lesson_title,
                subject=resolved_subject,
                grade=grade,
                bncc=bncc,
                facts=research["facts"],
                count=count - len(pool_q),
                qtype_mode=qtype_norm,
                difficulty=difficulty,
                rng=rng,
            )
            pool_q.extend(extra)
        questions = pool_q[:count]
    else:
        # Tópico livre qualquer -> constrói aula + questões direto dos fatos reais pesquisados na Web!
        summary = research["facts"][0] if research["facts"] else f"Estudo guiado sobre {topic} em {resolved_subject} ({grade}), alinhado à habilidade {bncc}."
        body = (
            "\n\n".join(research["facts"][:4])
            if research["facts"]
            else (
                f"1. Compreendendo {topic}:\nAbordagem didática estruturada para {grade} na disciplina de {resolved_subject}.\n\n"
                f"2. Pontos-chave para discussão em sala:\n- Conceitos fundamentais e vocabulário essencial de {topic}.\n- Relação do tema com o cotidiano dos estudantes e fontes confiáveis."
            )
        )
        flashcards = []
        if research["facts"]:
            flashcards.append({"q": f"O que é / como definir '{topic}'?", "a": research["facts"][0][:190]})
        if len(research["facts"]) > 1:
            flashcards.append({"q": f"Cite uma característica marcante sobre '{topic}':", "a": research["facts"][1][:190]})
        if not flashcards:
            flashcards = [
                {"q": f"Qual é o tema central de '{topic}'?", "a": summary},
                {"q": f"Como revisar '{topic}' antes da avaliação?", "a": "Relendo o resumo, discutindo exemplos concretos e praticando questões da habilidade BNCC."},
            ]
        lesson_obj = {
            "subject": resolved_subject,
            "grade": grade,
            "bncc_code": bncc,
            "title": topic,
            "summary": summary[:220],
            "body": body,
            "worked_example": f"Exemplo em sala: A partir das informações pesquisadas sobre '{topic}', peça à turma que destaque duas ideias centrais e elabore um exemplo do cotidiano no caderno.",
            "flashcards": flashcards,
            "scene_3d": scene,
        } if include_lesson else None
        questions = _synthesize_questions_from_web_facts(
            topic=topic,
            subject=resolved_subject,
            grade=grade,
            bncc=bncc,
            facts=research["facts"],
            count=count,
            qtype_mode=qtype_norm,
            difficulty=difficulty,
            rng=rng,
        )

    engine_label = (
        "EDUCA IA Integrada + Pesquisa Web Real (Wikipédia PT-BR)"
        if research["sources"]
        else "EDUCA IA Integrada (Modo Offline Pedagógico BNCC)"
    )
    if llm_error:
        engine_label += f" • {llm_error}"

    return {
        "engine_used": engine_label,
        "web_searched": bool(research["sources"]),
        "sources": research["sources"],
        "topic": topic,
        "subject": resolved_subject,
        "grade": grade,
        "scene_3d": scene,
        "lesson": lesson_obj,
        "questions": questions,
    }
