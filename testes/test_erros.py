import os, sys
sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."), os.path.dirname(os.path.abspath(__file__))]
import numpy as np
import erros as E
import priceaction as P
import repique_limite as L
from test_repique import acaso

CUSTO = L.CUSTOS["Cripto, Bybit"]


def com_volume(s, k=0):
    g = np.random.default_rng(k)
    return [v + [float(g.uniform(50, 150))] for v in s]


def test_original_igual():
    """O original desta conta tem que ser igual ao do priceaction.py, operação por operação."""
    s = com_volume(acaso(3, 24 * 500, .008))
    a = {(t["regra"], t["graf"], t["lado"], t["t"]): t["r"] for t in P.operar(s, CUSTO, list(P.NOMES))}
    b = [t for t in E.colher("BTC", s, CUSTO) if t["regra"] != "cacador"]
    assert len(b) > 200 and all(abs(a[t["regra"], t["graf"], t["lado"], t["t"]] - t["r"]) < 1e-12 for t in b)


def test_espelho_e_o_contrario():
    """Sem custo, e fora dos candles que batem nas duas pontas, o espelho perde exatamente o que o original ganha."""
    s = com_volume(acaso(4, 24 * 500, .008))
    t = [x for x in E.colher("BTC", s, (0, 0, 0, 0)) if x["regra"] != "cacador"]
    d = np.array([x["r"] + 2 * x["espelho"] for x in t])                                  # o espelho é medido no stop dele, que é o dobro
    assert np.mean(np.abs(d) < 1e-9) > .93 and d.max() < 1e-9 + .2
    com = np.array([x["r"] + 2 * x["espelho"] for x in E.colher("BTC", s, CUSTO) if x["regra"] != "cacador"])
    assert com.mean() < -.05                                                               # com taxa, a soma dos dois é sempre perda


def test_retrato_nao_ve_o_futuro():
    base = {m: com_volume(acaso(k, 24 * 400, .008), k) for k, m in enumerate(("BTC", "ETH", "SOL"))}
    fin = [(base["BTC"][0][0] + i * 8 * P.H1, float(np.sin(i / 40) * .0003)) for i in range(1200)]
    corta = 24 * 330
    a = E.contexto([t for m, s in base.items() for t in E.colher(m, s, CUSTO, fin)], base, {m: fin for m in base})
    curto = {m: s[:corta] for m, s in base.items()}
    lim = curto["BTC"][-1][0]
    b = E.contexto([t for m, s in curto.items() for t in E.colher(m, s, CUSTO, [f for f in fin if f[0] <= lim])], curto, {m: [f for f in fin if f[0] <= lim] for m in curto})
    ch = lambda t: (t["ativo"], t["regra"], t["graf"], t["lado"], t["t"])
    x = {ch(t): t["x"] for t in a}
    assert len(b) > 300 and len(b[0]["x"]) == len(E.RETRATO)
    assert all(np.allclose(x[ch(t)], t["x"], equal_nan=True) for t in b)


def test_diario_e_hora():
    from test_mercados import mundo
    from test_mercados_hora import pregao
    import mercados as M, mercados_hora as H
    c = mundo(1, 1, anos=12)[0]
    cu = (.0001, .0001, .0002, .0001)
    a = {(t["regra"], t["lado"], t["t"]): t["r"] for t in M.figuras(c, cu, .0001, M.ROMPE)}
    b = E.rompimento_diario(c, cu, .0001, M.ROMPE)
    assert len(b) == len(a) > 60 and all(abs(a[t["regra"], t["lado"], t["t"]] - t["r"]) < 1e-12 for t in b)
    s = pregao(3, 3.0)
    x, y = E.inverso_hora(s, cu), H.operar(s, cu)
    assert [round(t["r"], 9) for t in x["recuo"]] == [round(t["r"], 9) for t in y["recuo"]] and len(x["recuo"]) > 20


def mercado_inventado(k, vicio=0.0, dias=365 * 5 + 60, moedas=20):
    """20 moedas que andam juntas. `vicio`: depois de subir em 20 candles de 4 horas, tende a continuar (positivo) ou voltar (negativo)."""
    g, n = np.random.default_rng(k), dias * 24
    t0 = int(np.datetime64("2020-11-01").astype("datetime64[ms]").astype(np.int64))
    e, lv = g.normal(0, .05, n), np.zeros(n)
    for i in range(1, n):
        lv[i] = .995 * lv[i - 1] + e[i]
    vol = .008 * np.exp(lv - .5 * lv.var())
    comum = g.standard_t(4, n) / 2 ** .5
    out = {}
    for m in range(moedas):
        z = (.7 * comum + .714 * g.standard_t(4, n) / 2 ** .5) * vol
        if vicio:
            x = np.zeros(n)
            soma = np.zeros(n + 1)
            for i in range(n):
                x[i] = z[i] + (vicio * vol[i] * np.sign(soma[i] - soma[i - 80]) if i > 80 else 0)
                soma[i + 1] = soma[i] + x[i]
            z = x
        f = 100 * np.exp(np.cumsum(z))
        o = np.concatenate([[100], f[:-1]])
        pav = np.abs(g.normal(0, .35, (2, n))) * vol
        h, l = np.maximum(o, f) * np.exp(pav[0]), np.minimum(o, f) * np.exp(-pav[1])
        v = g.uniform(50, 150, n)
        out["BTC" if m == 0 else f"M{m}"] = [[t0 + i * P.H1, o[i], h[i], l[i], f[i], v[i]] for i in range(n)]
    return out


def um_mundo(k, vicio):
    import contextlib, io
    base = mercado_inventado(k, vicio)
    pr = [("estudo", E.ANO0, E.ANO4), ("conferencia", E.ANO4, E.ANO5)]
    ops = [t for m, s in base.items() for t in E.colher(m, s, CUSTO) if t["t"] >= E.ANO0]
    with contextlib.redirect_stdout(io.StringIO()):
        inv, z = E.analisar(ops, base, pr, os.path.join(__import__("tempfile").gettempdir(), f"erros_falso_{k}_{vicio}.json"))
    return [v["veredito"] for a in inv.values() for v in a.values()], z["veredito"], z["estudo"], z["conferencia"], z.get("previsao_x_real")


for _n, _a in (("ANO0", 2021), ("ANO4", 2025), ("ANO5", 2026)):
    setattr(E, _n, int(np.datetime64(f"{_a}-01-01").astype("datetime64[ms]").astype(np.int64)))


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f(), print("ok", n, flush=True)
