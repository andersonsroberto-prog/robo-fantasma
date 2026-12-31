import os, random, sys
sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."), os.path.dirname(os.path.abspath(__file__))]
import atraso as A
import cacador as C
import carteira as K
import repique_limite as L

H1, MIN, CUSTO = C.H1, 60000, L.CUSTOS["Cripto, Bybit"]


def mundo(semente, horas=24 * 200):
    """Preço ao acaso de minuto em minuto, já somado em candles de 1 hora."""
    g, p, um, s = random.Random(semente), 100.0, {}, []
    for h in range(horas):
        ms = []
        for k in range(60):
            o = p
            x = [o] + [o := o * (1 + g.gauss(0, .0009)) for _ in range(3)]
            p = x[-1]
            ms.append([h * H1 + k * MIN, x[0], max(x), min(x), p])
        um[h * H1] = ms
        s.append([h * H1, ms[0][1], max(m[2] for m in ms), min(m[3] for m in ms), p, g.random() + .5])
    return s, um


def test_atraso_zero_e_o_original():
    n = 0
    for k in range(3):
        s, um = mundo(k)
        for t in C.entradas(s, CUSTO):
            i = t["desde"] // H1
            if i + 175 > len(s):
                continue
            o = A.refazer(s, i, um[t["desde"]], t, 0, CUSTO)
            f = A.refazer(s, i, um[t["desde"]], t, 0, CUSTO, True)
            assert abs(o["res"] - t["res"]) < 1e-9 and abs(f["res"] - t["res"]) < 1e-6 and o["motivo"] == t["motivo"]
            n += 1
    assert n > 20, n
    print("  ", n, "entradas conferidas")


def test_na_mao():
    s = [[h * H1, 100.0, 101.0, 99.0, 100.0, 1] for h in range(300)]
    um = [[10 * H1 + k * MIN, 100.0 + (k >= 20), 100.5 + (k >= 20), 99.5 + (k >= 20) - 7 * (k == 5), 100.0 + (k >= 20)] for k in range(60)]
    t = dict(lado=1, entrada=100.0, risco=5.0, qtd=1.0, desde=10 * H1)
    zero = (0, 0, 0, 0)
    assert A.refazer(s, 10, um, t, 0, zero)["motivo"] == "stop"                                  # a queda do minuto 5 pega quem entrou na abertura
    s[30][2] = 111.5
    o = A.refazer(s, 10, um, t, 20, zero)                                                       # quem entrou depois pagou 101 e não viu a queda
    assert o["entrada"] == 101 and o["motivo"] == "alvo" and abs(o["res"] / o["risco"] - 2) < 1e-9 and o["ate"] == 30 * H1
    f = A.refazer(s, 10, um, t, 20, zero, True)                                                 # stop em 95 e alvo em 110: arrisca 6 para ganhar 9
    assert abs(f["res"] / f["risco"] - 9 / 6) < 1e-9
    assert A.refazer(s, 10, um[:20], t, 20, zero) is None and A.refazer(s, 10, um, t, 60, zero)["entrada"] == 100
    caro = [[m[0], 112.0, 112, 112, 112] for m in um]
    assert A.refazer(s, 10, caro, t, 20, zero, True) is None                                     # já passou do alvo: não entra


def test_carteira():
    o = lambda a, nota, desde, ate, aberta=False: dict(ativo=a, nota=nota, desde=desde, ate=ate, aberta=aberta)
    ops = [o(x, 9, 0, 10) for x in "GFEDCB"] + [o("Z", 10, 0, 10), o("B", 10, 5, 20), o("G", 10, 5, 20), o("G", 9, 10, 20), o("A", 3, 0, 1)]
    e, r = K.escolher(ops, lambda t: t["nota"] >= 9)
    assert [t["ativo"] for t in e] == list("ZBCDE") + ["G"] and [(t["ativo"], t["desde"]) for t in r] == [("F", 0), ("G", 0), ("G", 5)]
    e, r = K.escolher([o(x, 9, 0, None, True) for x in "ABCDE"] + [o("F", 9, 99, 100)])
    assert len(e) == 5 and len(r) == 1


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f(), print("ok", n, flush=True)
