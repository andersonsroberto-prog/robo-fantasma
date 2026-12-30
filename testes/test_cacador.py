import os, random, sys
sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."), os.path.dirname(os.path.abspath(__file__))]
import cacador as C
import cacador_teste as K
import repique_limite as L
from test_repique import T0, acaso, desenho

Z, P = L.CUSTOS["Sem custo"], L.CUSTOS["Cripto, Bybit"]


def com_volume(s, k=1):
    r = random.Random(k)
    return [v[:5] + [r.uniform(50, 150)] for v in s]


def test_nota_nao_ve_o_futuro():
    s = com_volume(acaso(11, 24 * 300))
    m = C.Mapa(s, P)
    n = 0
    for i, x, topo in m.sinais[-25:]:
        c = C.Mapa(s[:i + 1], P)
        assert (i, x, topo) in c.sinais and c.pontos(i, x, topo, True) == m.pontos(i, x, topo, True)
        n += 1
    assert n > 10


def test_marcas_obrigatorias():
    s = com_volume(acaso(12, 24 * 500))
    ops = C.entradas(s, P)
    assert ops and all(t["pontos"][:3] == [1, 1, 1] and 3 <= t["nota"] <= 10 for t in ops)


def test_sorte_pura():
    """Sem custo e no preço ao acaso, nenhuma nota pode ganhar dinheiro de verdade."""
    ops = [t for k in range(60) for t in C.entradas(com_volume(acaso(2000 + k, 24 * 900), k), Z, 0, P)]
    r = [t["res"] / t["risco"] for t in ops]
    boas = [t["res"] / t["risco"] for t in ops if t["nota"] >= 8]
    print("sorte pura: todas", len(r), round(sum(r) / len(r), 3), "| nota 8+", len(boas), round(sum(boas) / len(boas), 3), {k: sum(t["nota"] == k for t in ops) for k in range(3, 11)})
    assert abs(sum(r) / len(r)) < .08 and abs(sum(boas) / len(boas)) < .25


if __name__ == "__main__":
    for nome, f in list(globals().items()):
        if nome.startswith("test_"):
            f(); print("ok", nome)
