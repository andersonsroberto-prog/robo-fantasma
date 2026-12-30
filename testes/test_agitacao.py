import os, sys
sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")]
import numpy as np
import agitacao as A
from motor import DIA

T0 = 1717200000000 // DIA * DIA
MOEDAS, DIAS = [f"M{i}" for i in range(6)], 560
AQ = 40                                                         # dias de preço antes da primeira previsão
PR = [("estudo", T0 + (AQ + 92) * DIA, T0 + (AQ + 365) * DIA), ("conferencia", T0 + (AQ + 365) * DIA, T0 + DIAS * DIA)]


def mundo(k, tipo):
    """Moedas com agitação que sobe e desce devagar, em parte juntas. `tipo` diz o que o Kronos inventado sabe."""
    g, por = np.random.default_rng(k), {}
    anda = lambda n, f, s: np.array([v := 0.0] + [v := f * v + s * e for e in g.normal(size=n - 1)])
    geral = anda(DIAS * 24, .995, .06)
    for m in MOEDAS:
        lv = -5 + .7 * geral + .7 * anda(DIAS * 24, .99, .08)
        r = np.exp(lv) * g.standard_t(5, DIAS * 24) / (5 / 3) ** .5
        f = 100 * np.exp(np.cumsum(r))
        a = np.concatenate([[100], f[:-1]])
        s = [[T0 + i * A.H1, a[i], max(a[i], f[i]) * 1.001, min(a[i], f[i]) * .999, f[i], 1.0] for i in range(len(f))]
        prev = []
        for d in range(AQ, DIAS):
            i = d * 24
            passado, futuro = r[i - 488:i].std(), r[i:i + 24].std() if i + 24 <= len(r) else 1
            larg = {"ruido": np.exp(g.normal(-4, .5)), "copia": passado * np.exp(g.normal(0, .1)), "sabe": futuro * np.exp(g.normal(0, .2))}[tipo]
            x = [T0 + d * DIA, 1, .5, float(np.expm1(-larg)), 0, 0, 0, float(np.expm1(larg))]
            prev.append(x)
        por[m] = A.linhas(s, prev, 1)
    return por


def test_linhas_so_olham_para_tras():
    g = np.random.default_rng(0)
    f = 100 * np.exp(np.cumsum(g.normal(0, .01, 24 * 60)))
    s = [[T0 + i * A.H1, f[max(i - 1, 0)], f[i] * 1.01, f[i] * .99, f[i], 1.0] for i in range(len(f))]
    x = [T0 + 40 * DIA, 1, .5, -.02, 0, 0, 0, .03]
    a = A.linhas(s, [x], 3)[0]
    i = 40 * 24
    r = np.diff(np.log(f))
    assert abs(np.exp(a["real"]) - np.sqrt((r[i - 1:i + 71] ** 2).mean())) < 1e-12          # os 72 movimentos a partir da previsão
    assert abs(np.exp(a["m1"]) - np.sqrt((r[i - 25:i - 1] ** 2).mean())) < 1e-12             # os 24 anteriores
    assert abs(a["kronos"] - np.log(np.log(1.03 / .98))) < 1e-12
    muda = [v if k < i else [v[0]] + [z * 3 for z in v[1:5]] + [1.0] for k, v in enumerate(s)]
    b = A.linhas(muda, [x], 3)[0]
    assert all(a[c] == b[c] for c in ("atr", "kronos", "m1", "m7", "m28")) and a["real"] != b["real"]
    assert not A.linhas(s, [[T0 + 58 * DIA] + x[1:]], 3) and not A.linhas(s, [[T0 + 20 * DIA] + x[1:]], 3)    # falta futuro, falta passado


def test_ajuste_nao_usa_o_futuro():
    por = mundo(1, "copia")
    t, y, p = A.prever(por, ["atr"], 1)
    corte = T0 + (AQ + 300) * DIA
    outro = {m: [dict(x, real=9.0) if x["t"] >= corte else x for x in v] for m, v in por.items()}
    p2 = A.prever(outro, ["atr"], 1)[2]
    assert np.isnan(p[t < T0 + (AQ + 90) * DIA]).all() and np.allclose(p[(t < corte) & ~np.isnan(p)], p2[(t < corte) & ~np.isnan(p)])
    assert not np.allclose(p[t >= corte + 10 * DIA], p2[t >= corte + 10 * DIA])


def test_balanco_e_preco_negativo():
    from kronos_agitacao import balanco
    g = np.random.default_rng(3)
    c = 100 * np.exp(np.cumsum(g.normal(0, .02, (4000, 18)), 1))                   # candles de 4 horas com 2% cada: 1% por hora
    assert abs(balanco(c, 100, 4) - .01) < 1e-4 and np.isfinite(balanco(np.array([[90.0, -5.0]]), 100, 24))
    por = mundo(2, "copia")
    f = 100 * np.exp(np.cumsum(g.normal(0, .01, 24 * 60)))
    s = [[T0 + i * A.H1, f[max(i - 1, 0)], f[i] * 1.01, f[i] * .99, f[i], 1.0] for i in range(len(f))]
    x = [T0 + 40 * DIA, 1, .5, -1.2, 0, 0, 0, .03]
    a = A.linhas(s, [x], 3, {x[0]: .012})[0]
    assert np.isfinite(a["kronos"]) and abs(a["kc"] - np.log(.012)) < 1e-12 and not A.linhas(s, [x], 3, {1: .1})
    nova = {m: [dict(v, kc=v["real"]) for v in w] for m, w in por.items()}          # medida do caminho sabe tudo, a da faixa não
    assert A.avaliar(nova, 1, PR, 1, "kc")["kronos_entra"] and not A.avaliar(nova, 1, PR, 1)["kronos_entra"]


def test_mundos(n=40):
    r = {k: [A.avaliar(mundo(100 + i, k), 1, PR, i) for i in range(n)] for k in ("ruido", "copia", "sabe")}
    q = {k: {p[0]: sum(x["perguntas"][p[0]]["passou"] for x in v) / n for p in A.PERGUNTAS} | {"entra": sum(x["kronos_entra"] for x in v) / n} for k, v in r.items()}
    for k, v in q.items():
        print(k, v)
    assert q["ruido"]["entra"] == 0 and q["ruido"]["Kronos acrescenta à Memória"] <= .05
    assert q["copia"]["entra"] <= .05 and q["copia"]["Kronos acrescenta à Memória"] <= .1       # só repete o passado: não acrescenta
    assert q["sabe"]["entra"] >= .95


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f(), print("ok", n)
