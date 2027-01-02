"""XRP05 Delta em preços inventados."""
import os, random, sys
sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."), os.path.dirname(os.path.abspath(__file__))]
import numpy as np
import xrp05 as X
from precos import serie


def horas(n, k, vol=.008, deriva=None):
    s = serie(n, k, vol, deriva)
    return [[i * X.H1] + v[1:] for i, v in enumerate(s)]


def volta(n, k, forca=.0, vol=.008):
    """Preço que tende a voltar para a média dos últimos 20 fechamentos."""
    g, r, x, out = np.random.default_rng(k), random.Random(k), [0.0] * 20, []
    for i in range(n):
        a = x[-1]
        b = a + forca * (sum(x[-20:]) / 20 - a) + g.normal(0, vol)
        h = lambda: ((b - a) ** 2 - 2 * vol * vol * np.log(1 - r.random())) ** .5
        out.append([i * X.H1] + [float(np.exp(q)) * 100 for q in (a, (a + b + h()) / 2, (a + b - h()) / 2, b)])
        x.append(b)
    return out


def test_na_mao():
    v = [[i * X.H1, 100, 100.5, 99.5, 100 + (.1 if i % 2 else -.1)] for i in range(25)]
    v[24] = [24 * X.H1, 100, 100.2, 97.9, 98]                                        # cai muito: compra na abertura do 25
    atr = (13 + 2.3) / 14
    v.append([25 * X.H1, 98, 98.3, 97.8, 98.1])
    o, p, e = X.operar(v)
    d = 1.6 * atr
    assert not o and p["lado"] == 1 and p["entrada"] == 98 and abs(p["stop"] - (98 - d)) < 1e-9 and abs(p["alvo"] - (98 + 1.375 * d)) < 1e-9
    alvo = v + [[26 * X.H1, 98.1, 98 + 1.4 * d, 98, 99]]
    t = X.operar(alvo)[0][0]
    assert t["motivo"] == "alvo" and abs(t["r"] - (1.375 * d / 98 - .00055 * (2 + 1.375 * d / 98))) < 1e-12
    dois = v + [[26 * X.H1, 98.1, 98 + 1.4 * d, 98 - 1.1 * d, 99]]
    assert X.operar(dois)[0][0]["motivo"] == "stop"
    pulo = v + [[26 * X.H1, 90, 91, 89, 90]]
    assert X.operar(pulo)[0][0]["saida"] == 90
    q = v + [[k * X.H1, 98.1, 98.2, 98, 98.1] for k in range(26, 42)]                # quieto: sai na abertura depois de 14 candles
    t = X.operar(q)[0][0]
    assert t["motivo"] == "prazo" and t["ate"] == 39 * X.H1 and t["velas"] == 14, t
    assert abs(X.conta([dict(r=.01, dist=.02, ate=1)], "dele")[0][0][1] - 5000 * (1 + .025 * .01)) < 1e-9
    assert abs(X.conta([dict(r=.01, dist=.02, ate=1)], "maior")[0][0][1] - 5000 * (1 + .5 * .01)) < 1e-9


def test_nao_ve_o_futuro():
    v = horas(3000, 3)
    o = X.operar(v)[0]
    for n in (500, 1111, 2400):
        q = X.operar(v[:n])[0]
        assert q == [t for t in o if t["ate"] <= v[n - 1][0] + X.H1][:len(q)] and len(q) > 20


def test_sorte_e_vantagem():
    m = np.array([t["r"] for k in range(12) for t in X.operar(horas(6000, k), X.ZERO)[0]])
    print(f"   sorte, sem custo: {len(m)} operações, média {m.mean() * 100:.4f}%, erro {m.std() / len(m) ** .5 * 100:.4f}%")
    assert abs(m.mean()) < 3.5 * m.std() / len(m) ** .5
    c = np.array([t["r"] for k in range(6) for t in X.operar(horas(6000, k))[0]])
    assert c.mean() < 0
    a = np.array([t["r"] for k in range(6) for t in X.operar(volta(6000, k, .10))[0]])
    print(f"   volta à média plantada, com taxa: {a.mean() * 100:.4f}%, acerto {(a > 0).mean():.2f}")
    assert a.mean() > 4 * a.std() / len(a) ** .5


def test_regua():
    """Pura sorte quase nunca passa; a volta à média plantada passa."""
    import cacador_novas as V
    a, n = V.PERIODOS[0][1], (V.PERIODOS[-1][2] - V.PERIODOS[0][1]) // X.H1
    poe = lambda v: [[a + c[0]] + c[1:] for c in v]
    f = lambda v: X.passou(X.periodos(X.operar(v, X.ZERO)[0]), X.periodos(X.operar(v, X.ZERO)[0]))
    s = sum(f(poe(horas(n, 100 + k))) for k in range(12))
    v = sum(X.passou(X.periodos(X.operar(w)[0]), X.periodos(X.operar(w, X.REAL)[0])) for w in (poe(volta(n, 200 + k, .10)) for k in range(4)))
    print("   sorte sem custo passou em", s, "de 12; vantagem plantada em", v, "de 4")
    assert s <= 2 and v >= 3


if __name__ == "__main__":
    for n, g in list(globals().items()):
        if n.startswith("test_"):
            g(), print("ok", n, flush=True)
