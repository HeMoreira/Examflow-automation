import json
import pytest
from examflow.jsonx import JSONExtractError, join_continuation, loads_lenient, looks_cut_off

OBJ = {"a": 1, "b": ["x", "y"]}
J = json.dumps(OBJ)


@pytest.mark.parametrize("text", [
    f"```json\n{J}\n```",
    f"Claro! Aqui está:\n```json\n{J}\n```\nEspero ter ajudado.",
    f"```json\n{J}",                       # cerca sem fechamento
    f"{J}",                                # sem cerca
    f"```jsno\n{J}\n```",                  # marcador com erro de digitação
    f"texto antes {J} texto depois",
    '```json\n{"a": 1, "b": ["x", "y"],}\n```',   # vírgula sobrando
    '{“a”: 1, “b”: [“x”, “y”]}',          # aspas tipográficas
    '```json\n{"a": 1, "b": ["x", "y"]\n```',     # falta a chave final
])
def test_lenient(text):
    assert loads_lenient(text).obj == OBJ


def test_no_json():
    with pytest.raises(JSONExtractError):
        loads_lenient("Desculpe, não consegui.")


def test_cut_off_and_join():
    a = '{"a": 1, "b": ["x", '
    assert looks_cut_off(a)
    assert not looks_cut_off('{"a": 1')  # só falta fechar: reparável
    assert loads_lenient(join_continuation(a, '"y"]}')).obj == OBJ
