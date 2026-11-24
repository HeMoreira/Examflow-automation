"""Implementações simuladas para --dry-run e testes: nenhum navegador, nenhuma API, nenhum Google.

Reproduzem de propósito os defeitos reais dos chats web (JSON sem cerca de fechamento, texto em volta, nomes de campos
diferentes, revisor que reprova ou repete feedback) para exercitar toda a robustez do sistema."""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path

from .errors import FormsRejected, SelectorFailed
from .util import fmt_int
from .forms_client import FormsBase
from .jsonx import JSONExtractError, loads_lenient

# ----------------------------------------------------------------------------------------------
# Conteúdo de exemplo (válido para o lint)
# ----------------------------------------------------------------------------------------------
EXPL = {"explicacao_corpo1": "A informação correta é a descrita pela primeira alternativa em conjunto com seu complemento. "
                             "Trocar os termos confundíveis muda o comportamento do navegador. "
                             "Por isso vale conferir cada detalhe antes de decidir.",
        "explicacao_corpo2": "Pense nisso como uma regra de trânsito: cada sinal tem um significado preciso."}


def sample_question(tipo: str, tag: str = "") -> dict:
    base = {"tipo": tipo, "enunciado_contexto": f"Páginas HTML bem formadas são interpretadas de forma previsível pelos navegadores. {tag}".strip(),
            **EXPL}
    if tipo == "multipla_escolha":
        base.update(enunciado_instrucao="Analise a afirmação sobre a ***finalidade*** da ***declaração DOCTYPE***.",
                    alternativa_correta="Informa ao navegador o modo de interpretação do documento, devendo aparecer antes da tag html.",
                    alternativas_incorretas=[
                        "Informa ao navegador o modo de interpretação do documento, devendo aparecer dentro da tag head.",
                        "Define o idioma principal do documento para leitores de tela, devendo aparecer antes da tag html.",
                        "Define o idioma principal do documento para leitores de tela, devendo aparecer dentro da tag head."])
    elif tipo == "selecao_multipla":
        base.update(enunciado_instrucao="Assinale todas as afirmações corretas sobre a ***tag title*** e o ***cabeçalho***.",
                    afirmacoes_corretas=["Costuma definir o nome exibido na aba do navegador.",
                                         "Costuma definir o nome sugerido ao favoritar a página."],
                    afirmacoes_incorretas=["Costuma definir o título visível dentro do corpo da página.",
                                           "Costuma definir o nome do arquivo HTML no servidor."])
    elif tipo == "relacionar_colunas":
        base.update(enunciado_instrucao="Relacione as ***tags*** às suas ***funções***.",
                    pares=[{"nome": "<p>", "conceito": "Agrupa texto em um parágrafo."},
                           {"nome": "<a>", "conceito": "Cria um link para outro recurso."},
                           {"nome": "<h1>", "conceito": "Marca o título de maior nível."},
                           {"nome": "<img>", "conceito": "Incorpora uma imagem na página."}])
    elif tipo == "ordenar_elementos":
        base.update(enunciado_instrucao="Ordene os elementos da ***estrutura básica*** de um ***documento***, de fora para dentro e de cima para baixo.",
                    elementos=["<!DOCTYPE html>", "<html>", "<head>", "<body>"])
    elif tipo == "verdadeiro_falso":
        base.update(enunciado_instrucao="Analise a afirmação sobre o ***atributo alt*** das ***imagens***:",
                    afirmacao_verdadeira="O atributo alt de uma imagem fornece um texto alternativo exibido quando o arquivo não carrega e lido por leitores de tela para descrever o conteúdo visual ao usuário.",
                    afirmacao_falsa="O atributo alt de uma imagem fornece um texto alternativo exibido quando o arquivo não carrega e ignorado por leitores de tela, que descrevem o conteúdo visual por conta própria ao usuário.")
    return base


def bad_question(tipo: str) -> dict:
    """Viola o lint: apenas um destaque no segundo parágrafo."""
    q = sample_question(tipo)
    q["enunciado_instrucao"] = re.sub(r"\*\*\*(.+?)\*\*\*", r"\1", q["enunciado_instrucao"], count=1)
    return q


def wrap(obj: dict, style: str) -> str:
    js = json.dumps(obj, ensure_ascii=False, indent=2)
    if style == "clean":
        return f"```json\n{js}\n```"
    if style == "prose":
        return f"Claro! Aqui está a questão solicitada:\n\n```json\n{js}\n```\n\nSe quiser, ajusto o nível de dificuldade."
    if style == "unclosed":  # sem cerca de fechamento e sem a chave final
        return "```json\n" + js.rstrip().rstrip("}").rstrip() + "\n"
    if style == "nofence":
        return f"Segue:\n{js}\nFim."
    if style == "marker_typo":
        return f"``json\n{js}\n``"
    if style == "alias":
        o = dict(obj)
        o["contexto"] = o.pop("enunciado_contexto")
        o["instrucao"] = o.pop("enunciado_instrucao")
        o["explicacao"] = o.pop("explicacao_corpo1") + "\n\n" + o.pop("explicacao_corpo2")
        return f"```json\n{json.dumps(o, ensure_ascii=False)}\n```"
    return js


PLAN = {
    "competencia": "Usar HTML com autonomia para estruturar páginas simples e ampliar o conhecimento com a documentação.",
    "visao_geral": {"secoes": ["Estrutura do documento", "Texto, links e imagens"], "total_questoes": 6,
                    "distribuicao_por_tipo": {}, "observacoes_plataforma": ""},
    "secoes": [
        {"titulo": "Estrutura do documento", "inventario": [["DOCTYPE", "M", "alta", "medio", "base"]],
         "questoes": [
             {"id": "s01q01", "tipo": "multipla_escolha", "tema": "Finalidade do DOCTYPE", "observacoes": "M; aplicada", "especificacoes": "dois pontos de divergência"},
             {"id": "s01q02", "tipo": "ordenar_elementos", "tema": "Estrutura básica do documento", "observacoes": "M", "especificacoes": "doctype, html, head, body"},
             {"id": "s01q03", "tipo": "verdadeiro_falso", "tema": "Atributo alt", "observacoes": "M", "especificacoes": "dupla V/F"}],
         "fora_do_escopo": [], "lacunas_auditoria": []},
        {"titulo": "Texto, links e imagens", "inventario": [],
         "questoes": [
             {"id": "s02q01", "tipo": "Seleção Múltipla", "tema": "Tag title", "observacoes": "R", "especificacoes": "4 afirmações"},
             {"id": "s02q02", "tipo": "Relacionar Pares", "tema": "Tags comuns de conteúdo", "observacoes": "R", "especificacoes": "4 pares"},
             {"id": "s02q03", "tipo": "multipla_escolha", "tema": "DOCTYPE (outro ângulo)", "observacoes": "M", "especificacoes": "variação"}],
         "fora_do_escopo": [], "lacunas_auditoria": []}],
    "auditoria_global": "ok", "observacoes_redacao": "Não repetir 'no HTML' nos enunciados.", "fim_do_plano": True,
}


class FakeChats:
    """Simula Claude (plano), ChatGPT (criação) e Gemini web (revisão)."""

    def __init__(self, scenario: dict | None = None, plan_style: str = "unclosed"):
        # scenario[qid] = {"gen": [estilos por tentativa], "bad_first": bool, "reject": n|'always'}
        self.scenario = scenario if scenario is not None else {}
        self.plan_style = plan_style
        self.calls: list[tuple[str, str]] = []
        self.gen_count: dict[str, int] = {}
        self.val_count: dict[str, int] = {}
        self.open_keys: set[tuple[str, str]] = set()
        self.fail_next: dict[str, list] = {}  # service -> [exceções a levantar nas próximas chamadas]
        self.plan_chunks: list[str] | None = None
        self.held: set[tuple[str, str]] = set()
        self.reread_text: str | None = None
        self.prompts_sent: list[tuple[str, str, str]] = []  # (serviço, chave, prompt): para conferir qual prompt foi usado

    # ----- interface
    def ask(self, service: str, key: str, prompt: str, url: str | None = None):
        self.calls.append((service, key))
        self.prompts_sent.append((service, key, prompt))
        q = self.fail_next.get(service)
        if q:
            exc = q.pop(0)
            if exc is not None:
                raise exc
        self.open_keys.add((service, key))
        if service == "claude":
            return self._plan(prompt), "https://claude.ai/chat/x"
        if service == "chatgpt":
            return self._gen(key, prompt), f"https://chatgpt.com/c/{key}"
        if service == "gemini":
            return self._val(key, prompt), "https://gemini.google.com/app/x"
        raise KeyError(service)

    def close(self, service: str, key: str) -> None:
        self.open_keys.discard((service, key))

    def hold(self, service: str, key: str) -> None:
        self.held.add((service, key))

    def release(self, service: str, key: str) -> None:
        self.held.discard((service, key))
        self.close(service, key)

    def read_last(self, service: str, key: str) -> str:
        if self.reread_text is None:
            raise SelectorFailed("sem conversa aberta", service)
        return self.reread_text

    def close_key(self, key: str) -> None:
        for sk in list(self.open_keys):
            if sk[1] == key or sk[1].startswith(key + ":"):
                self.open_keys.discard(sk)

    def close_all(self) -> None:
        self.open_keys.clear()

    # ----- comportamento
    def _plan(self, prompt: str) -> str:
        if self.plan_chunks is not None:
            return self.plan_chunks.pop(0)
        return wrap(PLAN, self.plan_style) if self.plan_style != "unclosed" else \
            "Aqui está o plano:\n```json\n" + json.dumps(PLAN, ensure_ascii=False)
        # (sem fechamento da cerca; o JSON em si está completo)

    @staticmethod
    def _tipo(prompt: str) -> str:
        for nome, tipo in (("Múltipla Escolha", "multipla_escolha"), ("Seleção Múltipla", "selecao_multipla"),
                           ("Relacionar Colunas", "relacionar_colunas"), ("Ordenar Elementos", "ordenar_elementos"),
                           ("Verdadeiro ou Falso", "verdadeiro_falso")):
            if f"questão do tipo {nome}" in prompt:
                return tipo
        return "multipla_escolha"

    def _gen(self, key: str, prompt: str) -> str:
        n = self.gen_count[key] = self.gen_count.get(key, 0) + 1
        sc = self.scenario.get(key, {})
        if prompt.startswith("Sua resposta anterior não pôde ser lida"):
            return wrap(sample_question(sc.get("tipo_override") or "multipla_escolha"), "clean")
        tipo = self._tipo(prompt) if "questão do tipo" in prompt else sc.get("tipo", "multipla_escolha")
        styles = sc.get("gen", ["clean"])
        style = styles[min(n - 1, len(styles) - 1)]
        if sc.get("bad_first") and n == 1:
            return wrap(bad_question(tipo), style)
        if sc.get("garbage_first") and n == 1:
            return "Desculpe, não consegui gerar a questão agora."
        return wrap(sample_question(tipo, tag=f"[{key}]"), style)

    def _val(self, key: str, prompt: str) -> str:
        qid = key.split(":")[0]
        n = self.val_count[qid] = self.val_count.get(qid, 0) + 1
        sc = self.scenario.get(qid, {})
        rej = sc.get("reject", 0)
        reject = rej == "always" or (isinstance(rej, int) and n <= rej)
        if reject:
            fb = sc.get("feedback", "A alternativa correta é previsivelmente a mais longa; equilibre o tamanho das opções.")
            if rej != "always":
                fb = f"{fb} (revisão {n})"
            return "```json\n" + json.dumps({"veredito": "REPROVADO", "problemas": [
                {"gravidade": "alta", "campo": "alternativas", "descricao": fb}], "feedback": fb}, ensure_ascii=False) + "\n```"
        if sc.get("verdict_garbage_first") and n == 1:
            return "Hmm, difícil dizer."
        return '```json\n{"veredito": "APROVADO", "problemas": [], "feedback": ""}\n```'


class FakeGemini:
    """API Gemini simulada. `rescue_mode`: ok (questão boa) | bad (viola o lint) | garbage (texto ilegível);
    `rescue_available=False` simula cota esgotada (o resgate nem é tentado)."""
    configured = True

    def __init__(self):
        self.repairs = 0
        self.fixes = 0
        self.rescues = 0
        self.rescue_available = True
        self.rescue_mode = "ok"
        self.last_rescue: dict = {}
        self.last_usage: dict = {}
        self.session: dict[str, dict] = {}
        self.total_tokens = 0
        self.calls = 0

    def _use(self, task: str) -> None:
        """Simula o gasto de tokens (1.000 de entrada + 200 de saída por chamada)."""
        self.calls += 1
        self.total_tokens += 1200
        self.last_usage = {"model": "gemini-simulado", "prompt": 1000, "output": 200, "total": 1200, "cached": False}
        t = self.session.setdefault(task, {"calls": 0, "cached": 0, "tokens": 0})
        t["calls"] += 1
        t["tokens"] += 1200

    def unavailable_reason(self):
        return None if self.rescue_available else "cota simulada esgotada"

    def today_line(self) -> str:
        return f"hoje: {self.calls} chamada(s), {fmt_int(self.total_tokens)} tokens"

    def status_line(self) -> str:
        return f"API Gemini: simulada · {self.today_line()}"

    def repair_json(self, raw: str, tipo, errors):
        self.repairs += 1
        self._use("repair")
        try:
            return json.dumps(loads_lenient(raw).obj, ensure_ascii=False)
        except JSONExtractError:
            return json.dumps(sample_question(tipo or "multipla_escolha", "[reparado]"), ensure_ascii=False)

    def fix_for_forms(self, question_json: str, errors):
        self.fixes += 1
        self._use("formsfix")
        return question_json

    def can_rescue(self) -> bool:
        return self.rescue_available

    def rescue_question(self, tipo, materia_nivel, spec, question_json, feedbacks):
        self.rescues += 1
        self._use("rescue")
        self.last_rescue = {"tipo": tipo, "question_json": question_json, "feedbacks": list(feedbacks)}
        if self.rescue_mode == "garbage":
            return "Não consegui corrigir esta questão."
        q = bad_question(tipo) if self.rescue_mode == "bad" else sample_question(tipo, "[resgatado]")
        return json.dumps(q, ensure_ascii=False)


class FakeForms(FormsBase):
    def __init__(self, dump_path: str | Path | None = None):
        self.forms: dict[str, dict] = {}
        self.n = 0
        self.dump_path = Path(dump_path) if dump_path else None
        self.reject_grid_grading = False
        self.last_warnings: list[str] = []
        self.batches = 0
        if self.dump_path and self.dump_path.exists():
            try:
                self.forms = json.loads(self.dump_path.read_text(encoding="utf-8"))
                self.n = sum(len(f["items"]) for f in self.forms.values())
            except (ValueError, OSError):
                self.forms = {}

    def ensure_exam_form(self, name, template_id=None, folder_id=None):
        for fid, f in self.forms.items():
            if f["info"]["title"] == name:
                return fid
        fid = f"form{len(self.forms) + 1}"
        self.forms[fid] = {"formId": fid, "info": {"title": name}, "items": [], "settings": {"quizSettings": {"isQuiz": True}}}
        self._dump()
        return fid

    def _get(self, form_id):
        return copy.deepcopy(self.forms[form_id])

    def _batch(self, form_id, requests):
        self.batches += 1
        f = self.forms[form_id]
        replies = []
        for r in requests:
            if "createItem" not in r:
                replies.append({})
                continue
            item = copy.deepcopy(r["createItem"]["item"])
            idx = r["createItem"]["location"]["index"]
            if idx > len(f["items"]) or idx < 0:
                raise FormsRejected(f"índice inválido {idx}")
            if self.reject_grid_grading and any("grading" in q for q in item.get("questionGroupItem", {}).get("questions", [])):
                raise FormsRejected("grading não suportado em grade")
            if "pageBreakItem" in item and idx == 0:
                raise FormsRejected("o primeiro item não pode ser uma quebra de página")
            self.n += 1
            item["itemId"] = f"it{self.n:04d}"
            f["items"].insert(idx, item)
            replies.append({"createItem": {"itemId": item["itemId"]}})
        self._dump()
        return {"replies": replies}

    def _dump(self):
        if self.dump_path:
            self.dump_path.parent.mkdir(parents=True, exist_ok=True)
            self.dump_path.write_text(json.dumps(self.forms, ensure_ascii=False, indent=2), encoding="utf-8")

    def titles(self, form_id: str) -> list[str]:
        out = []
        for it in self.forms[form_id]["items"]:
            kind = "§" if "pageBreakItem" in it else ("T" if "textItem" in it else "Q")
            out.append(f"{kind}:{it.get('title', '').splitlines()[0][:60]}")
        return out