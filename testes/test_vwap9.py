"""VWAP e EMA9: a conta refeita devagar, sem ver o futuro, sessões certas, a sorte dá zero sem custo e a tendência plantada aparece."""
import datetime, os, sys
sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."), os.path.dirname(os.path.abspath(__file__))]
import numpy as np
import sma20 as S
import vwap9 as W

T0 = W.V.PERIODOS[0][1]


def mundo(k, dias=1826, por_dia=130, vol=.0008, puxa=0.0):
    """Sessões de 130 candles de 3 minutos por dia. `puxa`: o rumo de um candle continua no próximo."""
    g, n = np.random.default_rng(k), dias * por_dia
    z = g.normal(0, vol, n)
    if puxa:
        r = 0.0
        for i in range(n):
            r = z[i] = z[i] + puxa * r
    x = np.concatenate([[0], np.cumsum(z)])
    t = T0 + np.repeat(np.arange(dias), por_dia) * W.DIA + np.tile(np.arange(por_dia), dias) * W.M3
    o, c = 100 * np.exp(x[:-1]), 100 * np.exp(x[1:])
    return np.stack([t.astype(float), o, np.maximum(o, c) * 1.0002, np.minimum(o, c) * .9998, c, g.uniform(1, 5, n)], 1)


def test_conta_devagar():
    a = mundo(1, 60)
    s = W.sessao(a[:, 0], "criptos")
    e, pv, v, pos, ops, ea, wa = a[0, 4], 0, 0, None, [], None, None
    for i in range(len(a)):
        novo = i == 0 or s[i] != s[i - 1]
        if novo:
            pv = v = 0
        if pos and pos[0] == "entra":
            pos = [pos[1], a[i, 1]]
        if pos and pos[0] == "sai":
            ops.append((pos[1], pos[2], a[i, 1]))
            pos = None if len(pos) == 3 else ["novo"]
        e = e + .2 * (a[i, 4] - e)
        pv, v = pv + a[i, 1:5].mean() * a[i, 5], v + a[i, 5]
        w, ultimo = pv / v, i == len(a) - 1 or s[i + 1] != s[i]
        x = 0
        if not novo:
            x = 1 if ea <= wa and e > w and a[i, 4] > e else -1 if ea > wa and e <= w and a[i, 4] < e else 0
        if pos and pos[0] in (1, -1):
            if ultimo:
                ops.append((pos[0], pos[1], a[i, 4]))
                pos = None
            elif pos[0] * (a[i, 4] - e) < 0:
                y = pos
                ops.append((y[0], y[1], a[i + 1, 1]))
                pos = ["entra", x] if x else None
        elif not pos and x and not ultimo:
            pos = ["entra", x]
        ea, wa = e, w
    r = W.operar(a, s, 0.0)
    assert len(r) > 150 and [(t["lado"], t["e"], t["s"]) for t in r] == ops, (len(r), len(ops))
    c = W.operar(a, s, .001)
    assert abs(r[0]["r"] - c[0]["r"] - .001 * (1 + r[0]["s"] / r[0]["e"])) < 1e-12


def test_nao_ve_o_futuro():
    a = mundo(2, 200)
    k = 130 * 150 + 60
    b = a.copy()
    b[k:, 1:5] *= 2
    x, y = W.operar(a, W.sessao(a[:, 0], "criptos"), 0.0), W.operar(b, W.sessao(b[:, 0], "criptos"), 0.0)
    f = [t for t in x if t["ate"] < a[k, 0]]
    assert f == y[:len(f)] and len(f) > 400


def test_sessoes():
    u = lambda *x: datetime.datetime(*x, tzinfo=datetime.timezone.utc).timestamp() * 1000
    t = np.array([u(2025, 1, 15, 14, 27), u(2025, 1, 15, 14, 30), u(2025, 1, 15, 20, 57), u(2025, 1, 15, 21, 0), u(2025, 7, 15, 13, 27), u(2025, 7, 15, 13, 30), u(2025, 7, 15, 20, 0)])
    assert (W.sessao(t, "sp500") >= 0).tolist() == [False, True, True, False, False, True, False]
    g = W.sessao(np.array([u(2025, 1, 15, 22, 30), u(2025, 1, 15, 23, 0), u(2025, 1, 16, 21, 57), u(2025, 1, 16, 22, 0)]), "ouro")
    assert g[0] == -1 and g[1] == g[2] >= 0 and g[3] == -1
    um = np.array([[60000.0 * i, i, i + 2, i - 2, i + 1, 1] for i in range(3, 9)])
    assert W.tres(um).tolist() == [[180000, 3, 7, 1, 6, 3], [360000, 6, 10, 4, 9, 3]]


def test_regua():
    f = lambda k, puxa, c: S.periodos(W.operar((a := mundo(k, puxa=puxa)), W.sessao(a[:, 0], "criptos"), c))
    livre, com, bom = [f(k, 0, 0.0) for k in range(12)], [f(k, 0, W.CUSTO["ouro"]) for k in range(12)], [f(50 + k, .25, W.CUSTO["ouro"]) for k in range(3)]
    m = [x["tudo"]["media"] for x in livre]
    print("   sorte sem custo:", round(float(np.mean(m)), 5), "% por operação | passam: sem custo", sum(map(S.passou, livre)), "de 12, com custo", sum(map(S.passou, com)), "de 12, tendência plantada", sum(map(S.passou, bom)), "de 3")
    assert abs(np.mean(m)) < 4 * np.std(m) / 12 ** .5 + 1e-4 and sum(map(S.passou, livre)) <= 2 and sum(map(S.passou, com)) == 0 and all(map(S.passou, bom))


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f(), print("ok", n, flush=True)
