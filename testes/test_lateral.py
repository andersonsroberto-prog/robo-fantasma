"""O filtro tem de medir o ADX certo, só barrar entrada nova, não ver o futuro, ficar neutro na sorte e ajudar num mercado que alterna tendência e lado."""
import os, sys
sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."), os.path.dirname(os.path.abspath(__file__))]
import numpy as np
import duas_medias as D
import lateral as F
import sma20 as S
from test_duas_medias import T0, mercado


def test_adx():
    n = np.arange(60.0)
    assert abs(F.adx(100 + n + 1, 100 + n - 1, 100 + n)[-1] - 100) < 1e-9                    # só sobe: tendência máxima
    z = np.where(n % 2 == 0, 1.0, -1.0)
    assert F.adx(100 + z + 1, 100 + z - 1, 100 + z)[-1] < 12                                 # vai e volta: lateral
    s = np.array(mercado(1, 600))[:, 1:]
    h, l, c = s[:, 1], s[:, 2], s[:, 3]
    tr, p, q = np.zeros(600), np.zeros(600), np.zeros(600)
    for i in range(1, 600):
        tr[i] = max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1]))
        u, d = h[i] - h[i - 1], l[i - 1] - l[i]
        p[i], q[i] = u if u > d and u > 0 else 0, d if d > u and d > 0 else 0
    A, P, Q, dx = [np.mean(v[1:15]) for v in (tr, p, q)] + [{}]
    for i in range(14, 600):
        if i > 14:
            A, P, Q = [(13 * a + v[i]) / 14 for a, v in ((A, tr), (P, p), (Q, q))]
        dx[i] = 100 * abs(P / A - Q / A) / (P / A + Q / A)
    x = np.mean([dx[i] for i in range(14, 28)])
    for i in range(28, 600):
        x = (13 * x + dx[i]) / 14
    y = F.adx(h, l, c)
    assert np.isnan(y[26]) and not np.isnan(y[27]) and abs(y[-1] - x) < 1e-9


def test_porta_so_barra_entrada():
    lado = np.array([0, 1, 1, 1, -1, -1, 1, 1, -1, -1, -1])
    livre = np.array([1, 0, 0, 1, 1, 0, 0, 0, 0, 1, 0], dtype=bool)
    certo = [0, 0, 0, 1, -1, -1, 0, 0, 0, -1, -1]
    assert D.esperar_porta(lado, livre).tolist() == certo
    g, v = np.random.default_rng(1), 0
    lado, livre, out = g.integers(-1, 2, 3000).repeat(3), g.random(9000) < .3, []
    for i in range(9000):
        v = lado[i] if (i and lado[i] == lado[i - 1] and v == lado[i]) or livre[i] else 0
        out.append(v)
    assert D.esperar_porta(lado, livre).tolist() == out


def test_sem_filtro_igual_a_regra_antiga():
    s = mercado(2, 24 * 300)
    a, b = S.operar(s, S.BTC), F.sma(s, S.BTC, filtro=None)
    assert a == b and len(a) > 200
    sempre = lambda s, h: np.ones(len(D.juntar(s, h)[0]), dtype=bool)
    assert np.array_equal(D.correr(s, .001)[0], D.correr(s, .001, porta=sempre)[0])


def test_nao_ve_o_futuro():
    s, k = mercado(3, 24 * 700), 24 * 500
    muda = s[:k] + [[v[0], *(np.array(v[1:]) * 3)] for v in s[k:]]
    for p in (F.porta, F.porta_errada):
        for h in (1, 4, 24):
            assert np.array_equal(p(s, h)[:k // h], p(muda, h)[:k // h])
        assert np.array_equal(D.correr(s, .001, porta=p)[0][:, :499], D.correr(muda, .001, porta=p)[0][:, :499])


def alterna(k, n=24 * 1826):
    """Dez dias de tendência forte, dez dias de vai e volta, sempre assim."""
    g, x, y, fim, r = np.random.default_rng(k), 0.0, 0.0, 0.0, []
    for i in range(n):
        if i % 240 == 0:
            rumo, centro = g.choice([-1, 1]) * .0022, x
        passo = rumo + g.normal(0, .004) if (i // 240) % 2 == 0 else -.25 * (x - centro) + g.normal(0, .004)
        x += passo
        r.append(passo)
    p = 100 * np.exp(np.concatenate([[0], np.cumsum(r)]))
    return [[T0 + i * D.H1, p[i], max(p[i], p[i + 1]), min(p[i], p[i + 1]), p[i + 1]] for i in range(n)]


def test_ajuda_quando_deve():
    livre = [F.retrato_sma([[F.sma(s, S.ZERO, filtro=p) for p in (F.porta, None, F.porta_errada, F.porta)] for s in [mercado(300 + k)]]) for k in range(16)]
    c = [x["contra_errado"]["certeza"] for x in livre]
    m = [x["com"]["tudo"]["media"] for x in livre]
    bom = F.retrato_sma([[F.sma(s, S.BTC, filtro=p) for p in (F.porta, None, F.porta_errada, F.porta)] for s in [alterna(1)]])
    print("   pura sorte: com filtro rende", round(float(np.mean(m)), 4), "% por operação; vence o errado com 95%:", sum(x >= .95 for x in c), "de 16")
    print("   mercado que alterna: contra sem filtro", bom["contra_sem"], "contra o errado", bom["contra_errado"])
    assert abs(np.mean(m)) < 4 * np.std(m) / 4 + .002 and sum(x >= .95 for x in c) <= 3 and bom["contra_errado"]["certeza"] >= .95


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f(), print("ok", n, flush=True)
