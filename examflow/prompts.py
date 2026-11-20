"""Montagem dos prompts a partir dos arquivos em prompts/ (edite-os livremente)."""
from __future__ import annotations

import re
from pathlib import Path

from .models import TIPO_NOME, TIPOS, question_schema_example
from .util import truncate

NA = "(não informado)"


def _fill(template: str, values: dict[str, str]) -> str:
    out = template
    for k, v in values.items():
        out = out.replace("{{" + k + "}}", v)
    return out


class PromptStore:
    def __init__(self, prompts_dir: Path):
        self.dir = Path(prompts_dir)
        self._cache: dict[str, str] = {}

    def _read(self, rel: str) -> str:
        if rel not in self._cache:
            self._cache[rel] = (self.dir / rel).read_text(encoding="utf-8")
        return self._cache[rel]

    def _type_parts(self, tipo: str) -> dict[str, str]:
        raw = self._read(f"types/{tipo}.md")
        parts = {}
        for name in ("NOME", "BLOCO", "FORMATO"):
            m = re.search(rf"<<<{name}>>>\n(.*?)(?=<<<[A-Z]+>>>|\Z)", raw, re.S)
            parts[name] = (m.group(1) if m else "").strip()
        return parts

    # ---------- plano ----------
    def plan(self, exam: dict) -> str:
        o = exam.get("observacoes") or {}

        def val(key: str) -> str:
            v = o.get(key)
            if isinstance(v, list):
                v = "; ".join(str(x) for x in v if str(x).strip())
            return str(v).strip() if v and str(v).strip() else NA

        return _fill(self._read("plan.md"), {
            "MATERIA": str(exam["materia"]), "NIVEL": str(exam["nivel"]),
            "LISTA_SECOES": val("lista_de_secoes"), "CONTEUDOS_OBRIGATORIOS": val("conteudos_obrigatorios"),
            "CONTEUDOS_X": val("conteudos_x"), "ENFASE": val("enfase"), "OUTRAS_OBSERVACOES": val("outras"),
        })

    def continue_message(self) -> str:
        return self._read("continue_message.md").strip()

    # ---------- questões ----------
    @staticmethod
    def observacoes(spec: dict, obs_redacao: str = "", max_redacao: int = 1200) -> str:
        parts = []
        if spec.get("observacoes"):
            parts.append(spec["observacoes"])
        if spec.get("especificacoes"):
            parts.append("Especificações adicionais do plano: " + spec["especificacoes"])
        if obs_redacao:
            parts.append("Orientações gerais de redação do plano: " + truncate(obs_redacao, max_redacao))
        return "\n".join(parts) if parts else NA

    def question(self, tipo: str, materia_nivel: str, spec: dict, obs_redacao: str = "") -> str:
        if tipo not in TIPOS:
            raise ValueError(f"tipo desconhecido: {tipo}")
        parts = self._type_parts(tipo)
        return _fill(self._read("question_common.md"), {
            "TIPO_NOME": TIPO_NOME[tipo], "BLOCO_TIPO": parts["BLOCO"], "FORMATO_TIPO": parts["FORMATO"],
            "MATERIA_NIVEL": materia_nivel, "TEMA": spec.get("tema") or NA,
            "OBSERVACOES": self.observacoes(spec, obs_redacao),
        })

    def norms(self, tipo: str) -> str:
        """Regras do tipo (sem formato de saída e sem dados) para o revisor."""
        parts = self._type_parts(tipo)
        text = self._read("question_common.md")
        head = text.split("FORMATO DE SAÍDA")[0]
        head = _fill(head, {"TIPO_NOME": TIPO_NOME[tipo], "BLOCO_TIPO": parts["BLOCO"]})
        return head.strip()

    def feedback_footer(self, n: int, feedback: str) -> str:
        return _fill(self._read("feedback_footer.md"), {"N": str(n), "FEEDBACK": feedback.strip()})

    def reformat_message(self, motivo: str) -> str:
        return _fill(self._read("reformat_message.md"), {"MOTIVO": motivo}).strip()

    # ---------- revisão ----------
    def validator(self, tipo: str, materia_nivel: str, spec: dict, alertas: list[str], questao_texto: str) -> str:
        return _fill(self._read("validator.md"), {
            "NORMAS": self.norms(tipo), "MATERIA_NIVEL": materia_nivel, "TEMA": spec.get("tema") or NA,
            "OBSERVACOES": self.observacoes(spec), "ALERTAS": "\n".join(f"- {a}" for a in alertas) or "(nenhum)",
            "QUESTAO": questao_texto, "MATERIA": materia_nivel,
        })

    # ---------- API Gemini ----------
    def repair(self, tipo: str | None, errors: list[str], text: str, max_chars: int = 30000) -> str:
        schema = question_schema_example(tipo) if tipo in TIPOS else "o mesmo esquema pedido no texto original"
        return _fill(self._read("repair_json.md"), {
            "TIPO": TIPO_NOME.get(tipo or "", "estrutura genérica"), "ESQUEMA": schema,
            "ERROS": "\n".join(f"- {e}" for e in errors) or "(nenhum informado)",
            "TEXTO": text if len(text) <= max_chars else text[:max_chars],
        })

    def forms_fix(self, errors: list[str], question_json: str) -> str:
        return _fill(self._read("forms_fix.md"), {
            "ERROS": "\n".join(f"- {e}" for e in errors), "QUESTAO": question_json})
