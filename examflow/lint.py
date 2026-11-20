"""Verificações locais (gratuitas) das regras objetivas. Erros bloqueiam e geram feedback direto para o ChatGPT,
sem gastar uma validação no Gemini web. Avisos seguem como 'alertas automáticos' para o revisor."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .models import QuestionData
from .util import norm_text

ABSOLUTE_WORDS = ["sempre", "nunca", "apenas", "exclusivamente", "necessariamente", "obrigatoriamente",
                  "independentemente", "automaticamente"]

DESTAQUE = re.compile(r"\*\*\*(?=\S)(.+?)(?<=\S)\*\*\*")
# ênfase markdown "de verdade" (não pega /* comentário */ nem o seletor universal * isolado)
EMPHASIS = re.compile(r"(?<![\w*/])\*{1,3}(?=[^\s*])[^*\n]+?(?<=[^\s*])\*{1,3}(?![\w*/])")
MENTION = re.compile(
    r"\b(?:alternativa|op[çc][ãa]o|item|afirma[çc][ãa]o|letra)\s+(?:[A-Ja-j]|\d{1,2})\b|"
    r"\b(?:alternativa|op[çc][ãa]o|resposta)\s+(?:correta|certa|errada|incorreta)\b|"
    r"\ba\s+afirma[çc][ãa]o\s+(?:[ée]\s+)?(?:verdadeira|falsa)\b|\bafirma[çc][ãa]o\s+(?:verdadeira|falsa)\b",
    re.I,
)
POSITION_CUE = re.compile(
    r"^\s*(?:passo|etapa|fase)\s*\d|^\s*(?:primeiro|segundo|terceiro|quarto|[úu]ltimo|fim|in[íi]cio)\b|^\s*\d{1,2}\s*[-.)]\s",
    re.I,
)
DEICTIC = re.compile(r"\b(?:essa|esse|essas|esses|ambas|ambos)\b", re.I)


@dataclass
class LintResult:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors

    def feedback(self) -> str:
        return "\n".join(f"{i}. {e}" for i, e in enumerate(self.errors, 1))


def _sentences(s: str) -> int:
    return len([p for p in re.split(r"(?<=[.!?])\s+", s.strip()) if p.strip()])


def _words(s: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", norm_text(s))


def _abs_in(texts: list[str]) -> set[str]:
    found: set[str] = set()
    for t in texts:
        ws = set(_words(t))
        found |= {w for w in ABSOLUTE_WORDS if w in ws}
    return found


def _unique(items: list[str]) -> bool:
    keys = [norm_text(i) for i in items]
    return len(set(keys)) == len(keys)


def lint_question(q: QuestionData) -> LintResult:
    r = LintResult()
    E, W = r.errors.append, r.warnings.append

    # ---------- estrutura do enunciado ----------
    for name in ("enunciado_contexto", "enunciado_instrucao"):
        if "\n" in getattr(q, name).strip():
            E(f"O campo {name} deve conter um único parágrafo (sem quebras de linha).")
    if "*" in q.enunciado_contexto and (DESTAQUE.search(q.enunciado_contexto) or EMPHASIS.search(q.enunciado_contexto)):
        E("O primeiro parágrafo (enunciado_contexto) não pode ter destaques nem asteriscos de formatação.")

    marks = [m.group(1).strip() for m in DESTAQUE.finditer(q.enunciado_instrucao)]
    if not 2 <= len(marks) <= 6:
        E(f"O segundo parágrafo deve ter de 2 a 6 destaques ***assim***; foram encontrados {len(marks)}.")
    if len({norm_text(m) for m in marks}) != len(marks):
        E("Um mesmo termo foi destacado mais de uma vez no segundo parágrafo.")
    rest = DESTAQUE.sub(" ", q.enunciado_instrucao)
    if EMPHASIS.search(rest) or "***" in rest:
        E("O segundo parágrafo tem asteriscos fora do padrão ***termo*** (use somente destaques em negrito e itálico).")

    # ---------- formatação proibida fora do destaque ----------
    other = {"explicacao_corpo1": q.explicacao_corpo1, "explicacao_corpo2": q.explicacao_corpo2}
    texts_to_check: list[tuple[str, str]] = list(other.items())
    for i, t in enumerate([q.alternativa_correta or "", *q.alternativas_incorretas, *q.afirmacoes_corretas,
                           *q.afirmacoes_incorretas, *q.elementos, q.afirmacao_verdadeira or "",
                           q.afirmacao_falsa or "", *[p.nome for p in q.pares], *[p.conceito for p in q.pares]]):
        texts_to_check.append((f"opção {i + 1}", t))
    bad = sorted({n for n, t in texts_to_check if t and (EMPHASIS.search(t) or "***" in t)})
    if bad:
        E("Há formatação (asteriscos de negrito/itálico) fora do segundo parágrafo do enunciado: " + ", ".join(bad[:4]) + ".")

    # ---------- explicação ----------
    expl = f"{q.explicacao_corpo1}\n{q.explicacao_corpo2}"
    m = MENTION.search(expl)
    if m:
        E(f"A explicação não pode citar opções por letra/posição nem dizer 'correta/verdadeira/falsa' (trecho: '{m.group(0)}').")
    if q.explicacao_corpo2 and _sentences(q.explicacao_corpo2) > 3:
        W("explicacao_corpo2 deveria ter de 1 a 2 frases.")
    if _sentences(q.explicacao_corpo1) > 7:
        W("explicacao_corpo1 está longa (ideal: 3 a 5 frases).")
    elif _sentences(q.explicacao_corpo1) < 2:
        W("explicacao_corpo1 muito curta (ideal: 3 a 5 frases).")

    # ---------- avisos de estilo ----------
    if _sentences(q.enunciado_contexto) > 2:
        W("O primeiro parágrafo deveria ter 1 a 2 frases.")
    if len(q.enunciado_instrucao) > 220:
        W("O segundo parágrafo deveria ser o mais curto possível.")
    if DEICTIC.search(q.enunciado_instrucao):
        W("O segundo parágrafo parece depender do primeiro (essa/esse/ambas...); deve ser autossuficiente.")

    # ---------- regras por tipo ----------
    t = q.tipo
    if t == "multipla_escolha":
        opts = [q.alternativa_correta or "", *q.alternativas_incorretas]
        if len(q.alternativas_incorretas) != 3:
            E(f"Múltipla Escolha precisa de exatamente 4 alternativas (1 correta + 3 incorretas); vieram {len(opts)}.")
        if not _unique(opts):
            E("Há alternativas repetidas ou equivalentes.")
        a_corr = _abs_in([q.alternativa_correta or ""])
        a_inc = _abs_in(q.alternativas_incorretas)
        for w in sorted(a_inc - a_corr):
            E(f"A palavra absoluta '{w}' aparece só nas alternativas incorretas (vira pista); use-a também na correta ou remova.")
        lens = [len(x) for x in opts]
        if len(opts) == 4 and (lens[0] == max(lens) or lens[0] == min(lens)) and len(set(lens)) > 1:
            W("A alternativa correta é a mais longa ou a mais curta (possível pista de tamanho).")
    elif t == "selecao_multipla":
        allo = [*q.afirmacoes_corretas, *q.afirmacoes_incorretas]
        if not 4 <= len(allo) <= 6:
            E(f"Seleção Múltipla precisa de 4 a 6 afirmações no total; vieram {len(allo)}.")
        if not q.afirmacoes_corretas or not q.afirmacoes_incorretas:
            E("Seleção Múltipla precisa de pelo menos uma afirmação correta e uma incorreta.")
        if not _unique(allo):
            E("Há afirmações repetidas ou equivalentes.")
        for w in sorted(_abs_in(q.afirmacoes_incorretas) - _abs_in(q.afirmacoes_corretas)):
            E(f"A palavra absoluta '{w}' aparece só nas afirmações incorretas (vira pista).")
        if "assinal" not in norm_text(q.enunciado_instrucao) and "selecion" not in norm_text(q.enunciado_instrucao) \
                and "marque" not in norm_text(q.enunciado_instrucao):
            W("O segundo parágrafo deveria pedir para assinalar todas as afirmações que atendam ao critério.")
    elif t == "relacionar_colunas":
        if not 3 <= len(q.pares) <= 10:
            E(f"Relacionar Colunas precisa de 3 a 10 pares; vieram {len(q.pares)}.")
        if not _unique([p.nome for p in q.pares]):
            E("Há nomes repetidos nos pares.")
        if not _unique([p.conceito for p in q.pares]):
            E("Há conceitos repetidos nos pares.")
        for i, p in enumerate(q.pares, 1):
            if len(p.nome) > 80:
                W(f"O nome do par {i} é longo (deveria ser curto).")
            if _sentences(p.conceito) > 2:
                W(f"O conceito do par {i} deveria ter 1 a 2 frases.")
        names = [norm_text(p.nome) for p in q.pares]
        if len(names) >= 4 and names == sorted(names):
            E("A ordem dos pares segue ordem alfabética; embaralhe de forma não previsível.")
    elif t == "ordenar_elementos":
        el = q.elementos
        if not 3 <= len(el) <= 10:
            E(f"Ordenar Elementos precisa de 3 a 10 elementos; vieram {len(el)}.")
        if not _unique(el):
            E("Há elementos repetidos ou equivalentes.")
        cues = [x for x in el if POSITION_CUE.search(x)]
        if cues:
            E(f"Há elementos com pista de posição (ex.: '{cues[0]}').")
        keyed = [norm_text(x) for x in el]
        if keyed == sorted(keyed) and len(el) >= 3:
            (E if len(el) >= 4 else W)("A ordem correta coincide com a ordem alfabética.")
        lens = [len(x) for x in el]
        if lens == sorted(lens) and len(set(lens)) > 1 and len(el) >= 3:
            (E if len(el) >= 4 else W)("A ordem correta coincide com a ordem crescente de tamanho.")
    elif t == "verdadeiro_falso":
        v, f = q.afirmacao_verdadeira or "", q.afirmacao_falsa or ""
        if norm_text(v) == norm_text(f):
            E("As afirmações verdadeira e falsa são idênticas.")
        for name, s in (("verdadeira", v), ("falsa", f)):
            n = len(s.split())
            if n > 70:
                E(f"A afirmação {name} tem {n} palavras (máximo 70).")
            elif not 25 <= n <= 55:
                W(f"A afirmação {name} tem {n} palavras (ideal: 25 a 55).")
        if abs(len(v.split()) - len(f.split())) > 12:
            W("As duas afirmações têm extensões muito diferentes (devem ter poucas palavras de diferença).")
        wv, wf = set(_words(v)), set(_words(f))
        if wv and wf and len(wv & wf) / len(wv | wf) < 0.45:
            W("As duas afirmações parecem semanticamente diferentes (deveriam começar iguais e divergir em pontos sutis).")
        for w in sorted(_abs_in([f]) - _abs_in([v])):
            E(f"A palavra absoluta '{w}' aparece só na afirmação falsa (vira pista).")
    return r
