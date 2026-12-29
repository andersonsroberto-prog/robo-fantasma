"""A virada do estocástico tem de contar certo o parcial, o empate e o stop, e não pode passar por sorte."""
import os
import sys

sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."), os.path.dirname(os.path.abspath(__file__))]
import orbita as O
import pesquisa_nova as N
import virada as V
from motor import DIA
from test_nova import T0, mundo

LIVRE = O.Config(taxa=0, escorregao=0, escorregao_stop=0)


def vela(k, a, h, l, f):
    return [T0 + k * N.H4, a, h, l, f, 1]


def test_parcial_e_empate():
    fin, N.FINANC_DIA = N.FINANC_DIA, 0
    b = [vela(0, 100, 100, 100, 100), vela(1, 100, 111, 99, 110), vela(2, 110, 121, 109, 115), vela(3, 115, 116, 99, 100), vela(4, 100, 100, 100, 100)]
    p = V.levar(b, 0, 1, 100, 10, T0 + 9 * DIA, True, LIVRE)
    assert abs(p["qtd"] - 1) < 1e-9 and abs(p["res"] - 10) < 1e-9                    # metade a +20, metade no empate
    s = V.levar(b, 0, 1, 100, 10, T0 + 9 * DIA, False, LIVRE)
    assert abs(s["res"]) < 1e-9                                                      # sem parcial, devolve tudo
    v = V.levar(b, 0, -1, 100, 10, T0 + 9 * DIA, True, LIVRE)
    assert abs(v["res"] + 10) < 1e-9 and v["ate"] == T0 + N.H4                       # o lado contrário perde 1 risco
    N.FINANC_DIA = fin


def test_semana_de_segunda_a_domingo():
    import time
    d = [[T0 + k * DIA, 1, 2, 0, 1] for k in range(40)]
    w = V.semanas(d)
    assert all(time.gmtime(v[0] / 1000).tm_wday == 0 for v in w) and len(w) == 5


def test_indicadores():
    sobe = [[k, 0, k + 1, k, k + 1] for k in range(40)]
    assert V.ifr([v[4] for v in sobe])[-1] == 100 and V.estocastico(sobe)[-1] == 100
    desce = [[k, 0, 100 - k, 99 - k, 99 - k] for k in range(40)]
    assert V.ifr([v[4] for v in desce])[-1] == 0 and V.estocastico(desce)[-1] == 0
    vira = desce + [[40, 0, 75, 58, 74]]
    assert V.viradas(vira)[-1] == 1 and not any(V.viradas(desce))


def test_sorte_nao_passa():
    vs, passou, n = {}, 0, 0
    for s in range(300, 330):
        for x in V.pesquisar(mundo(s, 6 * 1100), [("estudo", T0 + 150 * DIA, T0 + 800 * DIA), ("conferencia", T0 + 800 * DIA, T0 + 1100 * DIA)]):
            vs.setdefault(x["nome"], []).append(x["estudo"]["vence"] or .5)
            passou, n = passou + x["aprovado"], n + 1
    print({k: round(sum(v) / len(v), 2) for k, v in vs.items()}, "aprovadas", passou, "de", n)
    assert passou <= 4 and all(.35 < sum(v) / len(v) < .65 for v in vs.values())


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
            print("ok", n)
