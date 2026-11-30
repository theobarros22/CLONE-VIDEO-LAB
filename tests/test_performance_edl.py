import unittest

from studio_server import _fallback_aplicar, _fallback_desfazer


def test_impact_rejects_missing_rig_joint():
    edl = {"fps": 24, "duracao_quadros": 48, "trilhas": [], "historico": []}
    import pytest
    with pytest.raises(ValueError, match="personagem"):
        _fallback_aplicar(edl, [{"op": "adicionar_cue", "tipo": "impacto", "t0": 0, "t1": 4,
                                "param": {"instrumento": "bumbo", "intensidade": .8, "personagem": "ringo"}}])


def test_targeted_impact_survives_edit_and_undo():
    edl = {"fps": 24, "duracao_quadros": 48, "trilhas": [], "historico": []}
    edited, log = _fallback_aplicar(edl, [{"op": "adicionar_cue", "tipo": "impacto", "t0": 8, "t1": 10,
                                          "param": {"instrumento": "cordas", "intensidade": .8, "personagem": "john"}}])
    cue = edited["trilhas"][0]["itens"][0]
    assert cue["param"]["personagem"] == "john"
    restored = _fallback_desfazer(edited, log)
    assert restored["trilhas"][0]["itens"] == []


class PerformanceEDLTest(unittest.TestCase):
    def test_add_and_remove_cue_can_be_undone(self):
        edl = {"duracao_quadros": 48, "trilhas": [], "historico": []}
        with_cue, added = _fallback_aplicar(edl, [{
            "op": "adicionar_cue", "tipo": "visema", "t0": 5, "t1": 11,
            "param": {"cantor": "john", "visema": "D"},
        }])
        cue = with_cue["trilhas"][0]["itens"][0]
        removed, log = _fallback_aplicar(with_cue, [{"op": "remover_cue", "alvo": cue["id"]}])
        self.assertEqual(_fallback_desfazer(removed, log)["trilhas"][0]["itens"], [cue])
        self.assertEqual(_fallback_desfazer(with_cue, added)["trilhas"][0]["itens"], [])

    def test_rejects_invalid_interval(self):
        edl = {"duracao_quadros": 48, "trilhas": [], "historico": []}
        with self.assertRaises(ValueError):
            _fallback_aplicar(edl, [{
                "op": "adicionar_cue", "tipo": "impacto", "t0": 47, "t1": 49,
                "param": {"instrumento": "bumbo", "intensidade": 1.0},
            }])


if __name__ == "__main__":
    unittest.main()
