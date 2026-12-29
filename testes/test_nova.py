"""Testes das regras lentas, com preços inventados."""
import os
import random
import sys

sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."), os.path.dirname(os.path.abspath(__file__))]
import orbita as O
import pesquisa_nova as N
from precos import ondas, serie

T0 = 1609459200000                                              # 2021-01-01
MO = ["BTC", "ETH", "SOL", "XRP", "DOGE", "ADA", "LINK", "LTC"]


def mundo(semente, n=6 * 900, deriva=None):
    out = {}
    for j, m in enumerate(MO):
        r = random.Random(semente * 50 + j)
        s = serie(n, semente * 50 + j, .015, deriva and deriva(j))
        out[m] = [[T0 + i * N.H4, *v[1:], 100 * r.lognormvariate(0, .5)] for i, v in enumerate(s)]
    return out


def test_sorte_nao_passa():
    vs, passou, soma, por = [], 0, 0.0, {}
    for s in list(range(6)) + list(range(100, 114)):             # poucos mundos podem calhar de voltar à média
        for x in N.pesquisar(mundo(s), [("estudo", T0, T0 + 600 * N.DIA), ("conferencia", T0 + 600 * N.DIA, T0 + 2000 * N.DIA)]):
            passou += x["aprovado"]
            soma += x["estudo"]["resultado"]
            por.setdefault(x["nome"], []).append(x["estudo"]["vence"] or 0)
            vs += [x[p]["vence"] for p in ("estudo", "conferencia") if x[p]["vence"] is not None]
    print(f"   média {sum(vs) / len(vs):.2f}, acima de 95%: {sum(v >= .95 for v in vs) / len(vs):.1%}, aprovadas {passou} de {20 * 9}")
    print("  ", {k: round(sum(v) / len(v), 2) for k, v in por.items()})
    assert .4 < sum(vs) / len(vs) < .6 and passou <= 3 and soma < 0


def test_acha_tendencia_longa():
    r = {x["nome"]: x for x in N.pesquisar(mundo(3, 6 * 1500, lambda j: ondas(90 + j, .0022, 6 * 60)), [("estudo", T0, T0 + 1000 * N.DIA), ("conferencia", T0 + 1000 * N.DIA, T0 + 3000 * N.DIA)])}
    assert r["Momento de 28 dias"]["aprovado"] and r["Canal de 20 dias"]["aprovado"]


def test_so_olha_para_tras():
    b = mundo(5)
    ds = {m: N.diario(s) for m, s in b.items()}
    corte = {m: d[:500] for m, d in ds.items()}
    for nome, f, _ in N.CANDIDATAS:
        if f:
            a, c = f(ds), f(corte)
            assert all(a[m][:500] == c[m] for m in ds), nome


def test_relativa_fica_neutra():
    ds = {m: N.diario(s) for m, s in mundo(7).items()}
    a = N.relativa(28, 1)(ds)
    for i in range(60, 800):
        assert sum(a[m][i] for m in ds) == 0 and sum(abs(a[m][i]) for m in ds) == 6


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
            print("ok", n)
