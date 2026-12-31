import os, sys
sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."), os.path.dirname(os.path.abspath(__file__))]
import numpy as np
import priceaction as P
import repique as R
import repique_limite as L
from test_repique import acaso

CUSTO = L.CUSTOS["Cripto, Bybit"]


def test_nao_ve_o_futuro():
    s = acaso(3, 24 * 700, .008)
    for horas in (4, 24):
        c = R.juntar(s, horas)
        inteiro = P.figuras(P.Leitura(c, 1))
        for corte in (len(c) - 7, len(c) - 40, len(c) // 2):
            pedaco = P.figuras(P.Leitura(c[:corte], 1))
            for k in inteiro:
                assert pedaco[k] == [x for x in inteiro[k] if x[0] < corte], (k, corte)


def test_venda_e_o_espelho():
    s = acaso(5, 24 * 500, .008)
    vira = [[v[0], 1000 - v[1], 1000 - v[3], 1000 - v[2], 1000 - v[4]] for v in s]
    a, b = P.figuras(P.Leitura(R.juntar(s, 4), 1)), P.figuras(P.Leitura(R.juntar(vira, 4), -1))
    total = 0
    for k in a:
        assert [x[0] for x in a[k]] == [x[0] for x in b[k]], k
        assert all(abs((x[2] + 1000) - (y[2] + 2000)) < 1e-6 for x, y in zip(a[k], b[k])) or all(abs(x[2] - 1000 - y[2]) < 1e-6 for x, y in zip(a[k], b[k])), k
        total += len(a[k])
    assert total > 300


def test_conta_igual_ao_motor_antigo():
    s = acaso(7, 24 * 200, .008)
    g = np.random.default_rng(1)
    for lado in (1, -1):
        p = P.Serie(s, lado)
        for i in g.integers(50, len(s) - 200, 400):
            d = float(s[i][1] * g.uniform(.012, .06))                                  # stop de mais de 1%: sem o teto do valor da conta
            r, j = P.levar(p, int(i), p.o[i], d, 7 * 24, CUSTO)
            t = L.posicao(s, int(i), lado, lado, s[i][1], d, CUSTO, limite=False)
            assert abs(r - t["res"] / t["risco"]) < 1e-9 and s[j][0] == t["ate"], (lado, i, r, t)


def _reto(n, preco=100.0):
    """Candles sem novidade, de altura 2, para a oscilação ficar em 2."""
    return [[i * 4 * R.H1, preco, preco + 1, preco - 1, preco + (.2 if i % 2 else -.2)] for i in range(n)]


def test_ordem_e_stop():
    s = [[i * R.H1, 100, 101, 99, 100] for i in range(300)]
    s[10] = [10 * R.H1, 100, 104, 99.5, 103]
    p = P.Serie(s, 1)
    assert P.entrar(p, 5, 103, 95, 12) == (10, 103) and P.entrar(p, 5, 103, 95, 4) is None
    assert P.entrar(p, 5, 103, 99.2, 12) is None                                         # passou pelo stop antes: a ordem morreu
    assert P.entrar(p, 5, None, 0, 0) == (5, 100)
    s[20] = [20 * R.H1, 100, 120, 80, 100]                                               # bate nos dois: conta como stop
    r, j = P.levar(P.Serie(s, 1), 12, 100.0, 5.0, 100, (0, 0, 0, 0))
    assert j == 20 and r == -1


def test_figuras_desenhadas():
    c = _reto(60)
    # rompimento falso: o fundo de 20 candles tem 10 de idade, o candle fura e fecha de volta
    c[50] = [c[50][0], 100, 101, 97, 100]
    for i in range(51, 60):
        c[i][3] = 99
    d = [x[:] for x in c] + [[60 * 4 * R.H1, 100, 100.5, 96.5, 99.8]]
    f = P.figuras(P.Leitura(d, 1))
    assert [x[0] for x in f["armadilha"]][-1] == 60 and abs(f["armadilha"][-1][2] - 96.5) < .4
    assert 60 in [x[0] for x in f["pino solto"]]
    # rompimento de verdade: candle cheio acima do topo de 20
    d = [x[:] for x in c] + [[60 * 4 * R.H1, 100, 104.2, 99.8, 104]]
    assert [x[0] for x in P.figuras(P.Leitura(d, 1))["rompe"]][-1] == 60
    d[-1] = [60 * 4 * R.H1, 100, 104.2, 99.8, 100.9]                                    # só o pavio passou
    assert 60 not in [x[0] for x in P.figuras(P.Leitura(d, 1))["rompe"]]


def test_comparacao_justa_nao_engana():
    """Num mercado sem rumo, a comparação fica em zero para todas as regras, até as de volta e as de rompimento."""
    ops = [t for k in range(14) for t in P.operar(acaso(100 + k, 24 * 900, .008), (0, 0, 0, 0))]
    for nome in P.NOMES:
        d = [t["r"] - t["par"] for t in ops if t["regra"] == nome and t["graf"] == "4 horas" and t["par"] is not None]
        assert abs(np.mean(d)) < 4.2 * np.std(d) / len(d) ** .5 + .01, (nome, len(d), np.mean(d))


def test_regua():
    pr = [("estudo", 0, 4 * 365 * P.DIA), ("conferencia", 4 * 365 * P.DIA, 5 * 365 * P.DIA)]
    def mundo(k, acerto):
        g = np.random.default_rng(k)
        return [dict(regra="pino", graf="4 horas", lado=1, t=int(d * P.DIA), r=1.9 if g.random() < acerto else -1.1, par=float(g.normal(-.1, .3))) for d in g.uniform(0, 5 * 365, 700)]
    v = lambda a, n, s: [P.julgar(mundo(s + k, a), pr)["pino|4 horas"]["veredito"] for k in range(n)]
    sorte, bom = v(1 / 3, 60, 0), v(.45, 30, 900)
    print("   sorte:", {x: sorte.count(x) for x in set(sorte)}, "| 45% de acerto:", {x: bom.count(x) for x in set(bom)})
    assert sorte.count("aprovada") == 0 and sorte.count("candidata") <= 3 and bom.count("reprovada") <= 6


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f(), print("ok", n)
