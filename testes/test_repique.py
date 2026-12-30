"""A venda no repique tem de reconhecer o desenho, contar 2 para 1 certo e não passar por sorte."""
import math
import os
import random
import sys

sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")]
import orbita as O
import repique as R
from motor import DIA

T0 = 1609459200000


def acaso(semente, n, vol=.006):
    r, out, x = random.Random(semente), [], math.log(100)
    for i in range(n):
        a = x
        x = a - vol * vol / 2 + r.gauss(0, vol)
        z = lambda: math.sqrt((x - a) ** 2 - 2 * vol * vol * math.log(1 - r.random()))
        out.append([T0 + i * R.H1, math.exp(a), math.exp((a + x + z()) / 2), math.exp((a + x - z()) / 2), math.exp(x)])
    return out


def desenho():
    """40 dias caindo devagar, com um repique até a média e a volta no fim."""
    s, p = [], 200.0
    for i in range(24 * 40):
        a, p = p, p * .9994
        s.append([T0 + i * R.H1, a, a * 1.0002, p * .9998, p])
    for f, pavio in ((1.003, 1.0002), (1.002, 1.004), (.9995, 1.0002), (.997, 1.0002), (.994, 1.0002)) + ((.99, 1.0002),) * 5:
        a, p = p, p * f
        s.append([s[-1][0] + R.H1, a, max(a, p) * pavio, min(a, p) * .9998, p])
    return s


def test_reconhece_o_desenho():
    s = desenho()
    sin, m = R.sinais(s)
    assert len(sin) == 1 and sin[0][1] == -1, sin
    i, _, topo = sin[0]
    assert s[i][4] < s[i][1] and s[i][4] < s[i - 1][3] and topo == max(v[2] for v in s[-10:]) and i == len(s) - 7
    assert R.sinais([[v[0], *(1e4 / x for x in (v[1], v[3], v[2], v[4]))] for v in s])[0][0][1] == 1       # espelhado, vira compra


def test_ganha_duas_vezes_o_risco():
    s = desenho()
    c = O.Config(taxa=0, escorregao=0, escorregao_stop=0)
    fin, R.N.FINANC_DIA = R.N.FINANC_DIA, 0
    t = R.operar(s, 0, False, c)[0]
    R.N.FINANC_DIA = fin
    assert abs(t["res"] / t["risco"] - 2) < 1e-9 and t["oposto"] < 0


def test_sorte_nao_passa():
    pr, vs, passou, n, rs = [("estudo", T0, T0 + 500 * DIA), ("conferencia", T0 + 500 * DIA, T0 + 700 * DIA)], {}, 0, 0, []
    for k in range(int(os.environ.get("MUNDOS", 10))):
        for x in R.pesquisar({f"M{j}": acaso(k * 10 + j + 1, 24 * 700) for j in range(5)}, pr):
            vs.setdefault(x["nome"], []).append(x["estudo"]["vence"])
            passou, n = passou + x["aprovado"], n + 1
            rs.append((x["vendas"]["estudo"]["n"], x["vendas"]["estudo"]["bruto"], x["vendas"]["estudo"]["custo_no_risco"]))
    print("  ", {k: (round(sum(v) / len(v), 2), round(sum(a > .95 for a in v) / len(v), 2)) for k, v in vs.items()}, "aprovadas", passou, "de", n, "| vendas por mundo", rs[0])
    assert passou <= 1 and all(.25 < sum(v) / len(v) < .75 for v in vs.values())


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
            print("ok", n)
