"""Montagem dos prompts a partir dos arquivos em prompts/ (edite-os livremente)."""
from __future__ import annotations

import re
from pathlib import Path

from .errors import ConfigError
from .levels import LevelRegistry
from .models import TIPO_NOME, TIPOS, question_schema_example
from .util import truncate

NA = "(não informado)"
_PLACEHOLDER = re.compile(r"\{\{([A-Z_]+)\}\}")


def _fill(template: str, values: dict[str, str]) -> str:
    """Troca {{CAMPO}} em uma única passada (um valor que contenha '{{OUTRO}}' não é expandido de novo)."""
    return _PLACEHOLDER.sub(lambda m: values.get(m.group(1), m.group(0)), template)


def _bullets(items: list[str], empty: str = "") -> str:
    return "\n".join(f"- {x}" for x in items) or empty


class PromptStore:
    def __init__(self, prompts_dir: Path, levels: LevelRegistry | None = None):
        self.dir = Path(prompts_dir)
        self.levels = levels or LevelRegistry()
        self._cache: dict[str, str] = {}

    def _read(self, rel: str) -> str:
        if rel not in self._cache:
            path = self.dir / rel
            if not path.is_file():
                raise ConfigError(f"arquivo de prompt não encontrado: {path}")
            self._cache[rel] = path.read_text(encoding="utf-8")
        return self._cache[rel]

    def _type_parts(self, tipo: str) -> dict[str, str]:
        raw = self._read(f"types/{tipo}.md")
        parts = {}
        for name in ("NOME", "BLOCO", "FORMATO"):
            m = re.search(rf"<<<{name}>>>\n(.*?)(?=<<<[A-Z]+>>>|\Z)", raw, re.S)
            parts[name] = (m.group(1) if m else "").strip()
        return parts

    # ---------- plano ----------
    def plan_file(self, exam: dict) -> str:
        """Arquivo do prompt de plano do nível da prova (ex.: plan_basico.md para Básico)."""
        return self.levels.resolve(exam["nivel"]).plan_prompt

    @staticmethod
    def plan_values(exam: dict) -> dict[str, str]:
        """Campos {{...}} que qualquer prompt de plano pode usar."""
        o = exam.get("observacoes") or {}

        def val(*keys: str) -> str:  # aceita mais de um nome de chave (os YAMLs usam 'lista_secoes')
            for key in keys:
                v = o.get(key)
                if isinstance(v, list):
                    v = "; ".join(str(x) for x in v if str(x).strip())
                if v and str(v).strip():
                    return str(v).strip()
            return NA

        return {
            "MATERIA": str(exam["materia"]), "NIVEL": str(exam["nivel"]),
            "LISTA_SECOES": val("lista_de_secoes", "lista_secoes"), "CONTEUDOS_OBRIGATORIOS": val("conteudos_obrigatorios"),
            "CONTEUDOS_X": val("conteudos_x"), "ENFASE": val("enfase"), "OUTRAS_OBSERVACOES": val("outras"),
        }

    def check_plan(self, exam: dict) -> None:
        """Falha cedo (antes de abrir qualquer navegador) se o prompt de plano do nível não existe ou usa campos
        {{DESCONHECIDOS}}. Pensado para o prompt de um nível novo que ainda vai chegar."""
        rel = self.plan_file(exam)
        fields = self.plan_values(exam)
        if not (self.dir / rel).is_file():
            raise ConfigError(f"O nível '{exam['nivel']}' usa o prompt de plano 'prompts/{rel}', que ainda não existe. "
                              f"Crie o arquivo (campos disponíveis: {', '.join('{{%s}}' % k for k in fields)}) "
                              "ou use outro nível na prova.")
        unknown = sorted(set(_PLACEHOLDER.findall(self._read(rel))) - set(fields))
        if unknown:
            raise ConfigError(f"prompts/{rel} usa campos desconhecidos: {', '.join('{{%s}}' % k for k in unknown)}. "
                              f"Disponíveis: {', '.join('{{%s}}' % k for k in fields)}.")

    def plan(self, exam: dict) -> str:
        return _fill(self._read(self.plan_file(exam)), self.plan_values(exam))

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
        """Regras do tipo (sem formato de saída e sem dados) para o revisor e para o resgate."""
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
            "OBSERVACOES": self.observacoes(spec), "ALERTAS": _bullets(alertas, "(nenhum)"),
            "QUESTAO": questao_texto, "MATERIA": materia_nivel,
        })

    # ---------- API Gemini ----------
    def repair(self, tipo: str | None, errors: list[str], text: str, max_chars: int = 30000) -> str:
        schema = question_schema_example(tipo) if tipo in TIPOS else "o mesmo esquema pedido no texto original"
        return _fill(self._read("repair_json.md"), {
            "TIPO": TIPO_NOME.get(tipo or "", "estrutura genérica"), "ESQUEMA": schema,
            "ERROS": _bullets(errors, "(nenhum informado)"), "TEXTO": text[:max_chars],
        })

    def forms_fix(self, errors: list[str], question_json: str) -> str:
        return _fill(self._read("forms_fix.md"), {"ERROS": _bullets(errors), "QUESTAO": question_json})

    def rescue(self, tipo: str, materia_nivel: str, spec: dict, question_json: str, feedbacks: list[str]) -> str:
        """Pedido de correção à API Gemini depois de reprovações seguidas do revisor."""
        return _fill(self._read("rescue.md"), {
            "NORMAS": self.norms(tipo), "MATERIA_NIVEL": materia_nivel, "TEMA": spec.get("tema") or NA,
            "OBSERVACOES": self.observacoes(spec), "QUESTAO": question_json, "N": str(len(feedbacks)),
            "FEEDBACKS": "\n".join(f"{i}. {f}" for i, f in enumerate(feedbacks, 1)),
            "ESQUEMA": question_schema_example(tipo),
        })
