"""Modelos e normalização permissiva de plano e questões.

Os chats variam nomes de campos, acentos e formatos. Aqui tudo é convertido para um formato canônico
antes de qualquer validação; o que não puder ser convertido vira uma lista de problemas legíveis.
"""
from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from .util import norm_key

TIPOS = ["multipla_escolha", "selecao_multipla", "verdadeiro_falso", "relacionar_colunas", "ordenar_elementos"]

TIPO_NOME = {
    "multipla_escolha": "Múltipla Escolha",
    "selecao_multipla": "Seleção Múltipla",
    "verdadeiro_falso": "Verdadeiro ou Falso",
    "relacionar_colunas": "Relacionar Colunas",
    "ordenar_elementos": "Ordenar Elementos",
}

_TIPO_SYN = {
    "multipla_escolha": {"multipla_escolha", "escolha_multipla", "multipla", "multiple_choice", "mc"},
    "selecao_multipla": {"selecao_multipla", "selecao", "caixas_de_selecao", "caixa_de_selecao", "checkbox", "multi_select"},
    "verdadeiro_falso": {"verdadeiro_falso", "verdadeiro_ou_falso", "v_f", "vf", "v_ou_f", "true_false", "dupla_v_f"},
    "relacionar_colunas": {"relacionar_colunas", "relacionar_pares", "relacionar", "pares", "colunas", "matching",
                           "associar", "associacao"},
    "ordenar_elementos": {"ordenar_elementos", "ordenar", "ordenacao", "ordering", "sequenciar"},
}


def norm_tipo(value: Any) -> str | None:
    k = norm_key(value or "")
    if not k:
        return None
    for tipo, syns in _TIPO_SYN.items():
        if k in syns:
            return tipo
    for tipo, syns in _TIPO_SYN.items():  # heurística por prefixo/substring
        if any(k.startswith(s) or s in k for s in syns if len(s) > 4):
            return tipo
    return None


# ----------------------------------------------------------------------------------------------
# Plano
# ----------------------------------------------------------------------------------------------
def _first(d: dict, *names: str, default: Any = None) -> Any:
    for n in names:
        if n in d and d[n] not in (None, ""):
            return d[n]
    return default


def _s(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, (list, tuple)):
        return "; ".join(_s(x) for x in v if x not in (None, ""))
    if isinstance(v, dict):
        return "; ".join(f"{k}: {_s(x)}" for k, x in v.items())
    return str(v).strip()


def _nkeys(d: dict) -> dict:
    return {norm_key(k): v for k, v in d.items()}


def parse_plan(obj: Any) -> dict:
    """Converte o JSON do plano em {'competencia', 'sections': [...], 'obs_redacao', 'complete', 'errors', 'warnings'}."""
    errors: list[str] = []
    warnings: list[str] = []
    if isinstance(obj, list):
        obj = {"secoes": obj}
    if not isinstance(obj, dict):
        return {"errors": ["o plano não é um objeto JSON"], "sections": [], "warnings": [], "complete": False,
                "competencia": "", "obs_redacao": ""}
    top = _nkeys(obj)
    secs_raw = _first(top, "secoes", "sections", "plano_por_secao", "plano")
    if isinstance(secs_raw, dict):
        secs_raw = [{"titulo": k, **(v if isinstance(v, dict) else {"questoes": v})} for k, v in secs_raw.items()]
    if not isinstance(secs_raw, list) or not secs_raw:
        errors.append("campo 'secoes' ausente ou vazio")
        secs_raw = []

    sections: list[dict] = []
    seen_titles: set[str] = set()
    for si, sraw in enumerate(secs_raw):
        if not isinstance(sraw, dict):
            warnings.append(f"seção {si + 1} ignorada (não é objeto)")
            continue
        s = _nkeys(sraw)
        title = _s(_first(s, "titulo", "nome", "title", "secao", default=f"Seção {si + 1}"))
        base, n = title, 2
        while title.lower() in seen_titles:  # títulos devem ser únicos (são a chave da seção no Forms)
            title, n = f"{base} ({n})", n + 1
        seen_titles.add(title.lower())
        qs_raw = _first(s, "questoes", "questions", "itens", default=[])
        if isinstance(qs_raw, dict):
            qs_raw = list(qs_raw.values())
        questions: list[dict] = []
        for qi, qraw in enumerate(qs_raw or []):
            if not isinstance(qraw, dict):
                warnings.append(f"questão {qi + 1} da seção '{title}' ignorada (não é objeto)")
                continue
            q = _nkeys(qraw)
            tipo = norm_tipo(_first(q, "tipo", "type", "formato"))
            tema = _s(_first(q, "tema", "assunto", "conhecimento", "conhecimentos", "topico", "topic", "objetivo"))
            obs = _s(_first(q, "observacoes", "observacao", "notas", "notes"))
            spec = _s(_first(q, "especificacoes", "especificacao", "conteudo", "conteudo_a_cobrir", "conteudo_a_cobrir_"))
            extra = [f"{lbl}: {_s(q[k])}" for k, lbl in (("conhecimentos", "Conhecimentos"), ("objetivo", "Objetivo"),
                     ("angulo", "Ângulo"), ("profundidade", "Profundidade"), ("justificativa", "Justificativa"))
                     if k in q and q[k] and k != "tema"]
            if not obs and extra:
                obs = " | ".join(extra)
            ref = f"{title} #{qi + 1}"
            if tipo is None:
                errors.append(f"{ref}: tipo inválido ou ausente ({_s(_first(q, 'tipo', 'type'))!r})")
                continue
            if not tema:
                errors.append(f"{ref}: sem 'tema'")
                continue
            questions.append({"plan_id": _s(_first(q, "id", "identificador")) or f"s{si + 1}q{qi + 1}",
                              "tipo": tipo, "tema": tema, "observacoes": obs, "especificacoes": spec})
        if not questions:
            warnings.append(f"seção '{title}' sem questões utilizáveis")
            continue
        sections.append({"title": title, "questions": questions})

    if not sections and not errors:
        errors.append("nenhuma questão utilizável no plano")
    return {
        "competencia": _s(_first(top, "competencia")),
        "obs_redacao": _s(_first(top, "observacoes_redacao", "observacoes_de_redacao")),
        "complete": bool(_first(top, "fim_do_plano", "fim", default=False)),
        "sections": sections, "errors": errors, "warnings": warnings,
    }


def flatten_plan(parsed: dict) -> list[dict]:
    items: list[dict] = []
    n = 0
    for si, sec in enumerate(parsed["sections"]):
        for q in sec["questions"]:
            n += 1
            items.append({
                "qid": f"q{n:03d}", "ord": n, "section_idx": si, "section": sec["title"], "tipo": q["tipo"],
                "spec": {"tema": q["tema"], "observacoes": q["observacoes"], "especificacoes": q["especificacoes"],
                         "plan_id": q["plan_id"]},
            })
    return items


# ----------------------------------------------------------------------------------------------
# Questões
# ----------------------------------------------------------------------------------------------
class Par(BaseModel):
    model_config = ConfigDict(extra="ignore")
    nome: str
    conceito: str


class QuestionData(BaseModel):
    model_config = ConfigDict(extra="ignore")
    tipo: str
    enunciado_contexto: str = ""
    enunciado_instrucao: str = ""
    explicacao_corpo1: str = ""
    explicacao_corpo2: str = ""
    alternativa_correta: str | None = None
    alternativas_incorretas: list[str] = Field(default_factory=list)
    afirmacoes_corretas: list[str] = Field(default_factory=list)
    afirmacoes_incorretas: list[str] = Field(default_factory=list)
    pares: list[Par] = Field(default_factory=list)
    elementos: list[str] = Field(default_factory=list)
    afirmacao_verdadeira: str | None = None
    afirmacao_falsa: str | None = None


class QuestionFormatError(ValueError):
    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


_COMMON_ALIASES = {
    "enunciado_contexto": ["contexto", "enunciado_p1", "primeiro_paragrafo", "paragrafo_1", "enunciado_paragrafo_1",
                           "enunciado_1", "enunciado_primeiro_paragrafo"],
    "enunciado_instrucao": ["instrucao", "enunciado_p2", "segundo_paragrafo", "paragrafo_2", "enunciado_paragrafo_2",
                            "enunciado_2", "enunciado_segundo_paragrafo", "comando"],
    "explicacao_corpo1": ["explicacao_1", "explicacao_p1", "corpo1", "corpo_1", "explicacao_paragrafo_1"],
    "explicacao_corpo2": ["explicacao_2", "explicacao_p2", "corpo2", "corpo_2", "explicacao_paragrafo_2"],
}
_TYPE_ALIASES = {
    "multipla_escolha": {
        "alternativa_correta": ["correta", "resposta_correta", "alternativa_certa", "resposta"],
        "alternativas_incorretas": ["incorretas", "alternativas_erradas", "distratores", "erradas"],
    },
    "selecao_multipla": {
        "afirmacoes_corretas": ["corretas", "alternativas_corretas", "verdadeiras"],
        "afirmacoes_incorretas": ["incorretas", "alternativas_incorretas", "falsas", "erradas"],
    },
    "relacionar_colunas": {"pares": ["relacoes", "associacoes", "itens", "pares_nome_conceito"]},
    "ordenar_elementos": {"elementos": ["ordem", "sequencia", "itens", "ordem_correta"]},
    "verdadeiro_falso": {
        "afirmacao_verdadeira": ["verdadeira", "afirmacao_v", "versao_verdadeira"],
        "afirmacao_falsa": ["falsa", "afirmacao_f", "versao_falsa"],
    },
}
_BULLET = re.compile(r"^\s*(?:[-*•–]|\d{1,2}[.)])\s+")


def _list(v: Any) -> list[str]:
    if v is None:
        return []
    if isinstance(v, str):
        parts = [p for p in re.split(r"\n+", v) if p.strip()]
        return [_BULLET.sub("", p).strip() for p in parts] if len(parts) > 1 else ([v.strip()] if v.strip() else [])
    if isinstance(v, dict):
        return [f"{k}: {x}" for k, x in v.items()]
    out: list[str] = []
    for x in v:
        if isinstance(x, dict):
            x = _first(_nkeys(x), "texto", "text", "valor", "conteudo", "afirmacao", "elemento", default="")
        x = str(x).strip()
        if x:
            out.append(x)
    return out


def _pairs(v: Any) -> list[dict]:
    out: list[dict] = []
    if isinstance(v, dict):
        v = [{"nome": k, "conceito": x} for k, x in v.items()]
    for it in v or []:
        if isinstance(it, dict):
            d = _nkeys(it)
            nome = _first(d, "nome", "item", "termo", "propriedade", "name", "elemento", "chave")
            conc = _first(d, "conceito", "definicao", "funcao", "descricao", "concept", "valor", "significado")
            if nome and conc:
                out.append({"nome": str(nome).strip(), "conceito": str(conc).strip()})
        elif isinstance(it, (list, tuple)) and len(it) >= 2:
            out.append({"nome": str(it[0]).strip(), "conceito": str(it[1]).strip()})
    return out


def coerce_question_dict(obj: Any, tipo: str) -> dict:
    if not isinstance(obj, dict):
        raise QuestionFormatError(["o JSON da questão não é um objeto"])
    d = _nkeys(obj)
    # desembrulha {"questao": {...}}
    if not any(k.startswith("enunciado") for k in d):
        inner = [v for v in d.values() if isinstance(v, dict) and any(norm_key(k).startswith("enunciado") for k in v)]
        if len(inner) == 1:
            d = _nkeys(inner[0])
    for canon, aliases in {**_COMMON_ALIASES, **_TYPE_ALIASES.get(tipo, {})}.items():
        if canon not in d or d[canon] in (None, ""):
            for a in aliases:
                if a in d and d[a] not in (None, ""):
                    d[canon] = d[a]
                    break

    # enunciado único -> dois parágrafos
    enun = d.get("enunciado")
    if isinstance(enun, dict):
        e = _nkeys(enun)
        d.setdefault("enunciado_contexto", _first(e, "contexto", "p1", "paragrafo_1", "primeiro"))
        d.setdefault("enunciado_instrucao", _first(e, "instrucao", "p2", "paragrafo_2", "segundo"))
    elif isinstance(enun, str) and not (d.get("enunciado_contexto") and d.get("enunciado_instrucao")):
        parts = [p.strip() for p in re.split(r"\n\s*\n", enun) if p.strip()]
        if len(parts) >= 2:
            d["enunciado_contexto"], d["enunciado_instrucao"] = parts[0], " ".join(parts[1:])
        elif parts:
            d.setdefault("enunciado_instrucao", parts[0])
    elif isinstance(enun, list) and len(enun) >= 2:
        d.setdefault("enunciado_contexto", str(enun[0]))
        d.setdefault("enunciado_instrucao", " ".join(str(x) for x in enun[1:]))

    # explicação única
    exp = d.get("explicacao")
    if isinstance(exp, dict):
        e = _nkeys(exp)
        d.setdefault("explicacao_corpo1", _first(e, "corpo1", "corpo_1", "p1", "principal"))
        d.setdefault("explicacao_corpo2", _first(e, "corpo2", "corpo_2", "p2", "complemento"))
    elif isinstance(exp, list) and exp:
        d.setdefault("explicacao_corpo1", str(exp[0]))
        d.setdefault("explicacao_corpo2", " ".join(str(x) for x in exp[1:]))
    elif isinstance(exp, str) and not d.get("explicacao_corpo1"):
        parts = [p.strip() for p in re.split(r"\n\s*\n", exp) if p.strip()]
        d["explicacao_corpo1"] = parts[0] if parts else ""
        if len(parts) > 1:
            d.setdefault("explicacao_corpo2", " ".join(parts[1:]))

    # alternativas genéricas (correta primeiro, ou marcadas)
    alts = d.get("alternativas") or d.get("opcoes")
    if tipo == "multipla_escolha" and alts and not d.get("alternativa_correta"):
        if isinstance(alts, list) and alts and isinstance(alts[0], dict):
            corr = [a for a in alts if _first(_nkeys(a), "correta", "correct", "certa", default=False) is True]
            wrong = [a for a in alts if a not in corr]
            if len(corr) == 1:
                d["alternativa_correta"] = _list(corr)[0]
                d["alternativas_incorretas"] = _list(wrong)
        else:
            lst = _list(alts)
            if lst:
                d["alternativa_correta"], d["alternativas_incorretas"] = lst[0], lst[1:]
    if tipo == "selecao_multipla" and alts and not d.get("afirmacoes_corretas"):
        if isinstance(alts, list) and alts and isinstance(alts[0], dict):
            flag = lambda a: _first(_nkeys(a), "correta", "correct", "certa", default=False) is True  # noqa: E731
            d["afirmacoes_corretas"] = _list([a for a in alts if flag(a)])
            d["afirmacoes_incorretas"] = _list([a for a in alts if not flag(a)])

    if tipo == "relacionar_colunas" and not d.get("pares"):
        nomes, concs = d.get("nomes"), d.get("conceitos")
        if isinstance(nomes, list) and isinstance(concs, list) and len(nomes) == len(concs):
            d["pares"] = [{"nome": n, "conceito": c} for n, c in zip(nomes, concs)]

    out: dict[str, Any] = {"tipo": tipo}
    for k in ("enunciado_contexto", "enunciado_instrucao", "explicacao_corpo1", "explicacao_corpo2"):
        out[k] = _s(d.get(k))
    if tipo == "multipla_escolha":
        out["alternativa_correta"] = _s(d.get("alternativa_correta")) or None
        out["alternativas_incorretas"] = _list(d.get("alternativas_incorretas"))
    elif tipo == "selecao_multipla":
        out["afirmacoes_corretas"] = _list(d.get("afirmacoes_corretas"))
        out["afirmacoes_incorretas"] = _list(d.get("afirmacoes_incorretas"))
    elif tipo == "relacionar_colunas":
        out["pares"] = _pairs(d.get("pares"))
    elif tipo == "ordenar_elementos":
        out["elementos"] = _list(d.get("elementos"))
    elif tipo == "verdadeiro_falso":
        out["afirmacao_verdadeira"] = _s(d.get("afirmacao_verdadeira")) or None
        out["afirmacao_falsa"] = _s(d.get("afirmacao_falsa")) or None
    return out


def missing_parts(q: QuestionData) -> list[str]:
    p: list[str] = []
    if not q.enunciado_contexto.strip():
        p.append("enunciado_contexto vazio")
    if not q.enunciado_instrucao.strip():
        p.append("enunciado_instrucao vazio")
    if not q.explicacao_corpo1.strip():
        p.append("explicacao_corpo1 vazio")
    t = q.tipo
    if t == "multipla_escolha":
        if not q.alternativa_correta:
            p.append("alternativa_correta ausente")
        if not q.alternativas_incorretas:
            p.append("alternativas_incorretas ausentes")
    elif t == "selecao_multipla":
        if not q.afirmacoes_corretas:
            p.append("afirmacoes_corretas ausentes")
        if not q.afirmacoes_incorretas:
            p.append("afirmacoes_incorretas ausentes")
    elif t == "relacionar_colunas" and len(q.pares) < 2:
        p.append("pares ausentes ou insuficientes")
    elif t == "ordenar_elementos" and len(q.elementos) < 2:
        p.append("elementos ausentes ou insuficientes")
    elif t == "verdadeiro_falso":
        if not q.afirmacao_verdadeira:
            p.append("afirmacao_verdadeira ausente")
        if not q.afirmacao_falsa:
            p.append("afirmacao_falsa ausente")
    return p


def normalize_question(obj: Any, tipo: str) -> QuestionData:
    """Levanta QuestionFormatError se faltar parte estrutural (a verificação de conteúdo é do lint)."""
    q = QuestionData(**coerce_question_dict(obj, tipo))
    probs = missing_parts(q)
    if probs:
        raise QuestionFormatError(probs)
    return q


_TYPE_FIELDS = {
    "multipla_escolha": ("alternativa_correta", "alternativas_incorretas"),
    "selecao_multipla": ("afirmacoes_corretas", "afirmacoes_incorretas"),
    "relacionar_colunas": ("pares",),
    "ordenar_elementos": ("elementos",),
    "verdadeiro_falso": ("afirmacao_verdadeira", "afirmacao_falsa"),
}


def question_fields(tipo: str) -> tuple[str, ...]:
    """Campos de QuestionData que existem para o tipo, na ordem do esquema."""
    return ("tipo", "enunciado_contexto", "enunciado_instrucao", *_TYPE_FIELDS[tipo],
            "explicacao_corpo1", "explicacao_corpo2")


def question_schema_example(tipo: str) -> str:
    base = ('"tipo": "%s", "enunciado_contexto": "...", "enunciado_instrucao": "... ***destaque*** ...", ' % tipo)
    tail = ', "explicacao_corpo1": "...", "explicacao_corpo2": "..."'
    spec = {
        "multipla_escolha": '"alternativa_correta": "...", "alternativas_incorretas": ["...", "...", "..."]',
        "selecao_multipla": '"afirmacoes_corretas": ["..."], "afirmacoes_incorretas": ["..."]',
        "relacionar_colunas": '"pares": [{"nome": "...", "conceito": "..."}]',
        "ordenar_elementos": '"elementos": ["..."]',
        "verdadeiro_falso": '"afirmacao_verdadeira": "...", "afirmacao_falsa": "..."',
    }[tipo]
    return "{" + base + spec + tail + "}"
