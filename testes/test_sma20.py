"""A média de 20 tem de virar na hora certa, cobrar certo, não ver o futuro, não passar por sorte e achar tendência plantada."""
import os, sys
sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."), os.path.dirname(os.path.abspath(__file__))]
import numpy as np
import sma20 as S
from test_repique import acaso

H = 3600000


def test_conta_a_mao():
    f = [100.0] * 20 + [101, 102, 103, 99, 98, 97, 104, 105]
    s = [[i * H, f[i - 1] if i else 100.0, 200, 1, v] for i, v in enumerate(f)]
    o = S.operar(s, S.ZERO)
    # fecha acima no 20, compra na abertura do 21 (101); fecha abaixo no 23, vira no 24 (99); fecha acima no 26, vira no 27 (104), que é o último
    assert [(t["lado"], t["t"] // H, t["e"], t["s"]) for t in o] == [(1, 21, 101, 99), (-1, 24, 99, 104)], o
    assert abs(o[0]["r"] - (99 - 101) / 101) < 1e-12 and abs(o[1]["r"] - (99 - 104) / 99) < 1e-12
    c = S.operar(s, (.001, 0))
    assert abs(o[0]["r"] - c[0]["r"] - .001 * (1 + 99 / 101)) < 1e-12
    p = S.operar(s, (.001, 0), [(22 * H, .01), (25 * H, .01)])
    assert abs(c[0]["r"] - p[0]["r"] - .01) < 1e-12 and abs(p[1]["r"] - c[1]["r"] - .01) < 1e-12     # comprado paga, vendido recebe


def test_igual_a_conta_devagar():
    s = acaso(3, 3000, .006)
    lado, ops, e = 0, [], None
    for i in range(19, len(s) - 1):
        m = sum(v[4] for v in s[i - 19:i + 1]) / 20
        novo = 1 if s[i][4] > m else -1
        if novo != lado:
            if lado:
                ops.append(lado * (s[i + 1][1] - e) / e)
            lado, e = novo, s[i + 1][1]
    r = [t["r"] for t in S.operar(s, S.ZERO)]
    assert len(ops) in (len(r), len(r) - 1) and np.allclose(ops, r[:len(ops)])


def test_nao_ve_o_futuro():
    s = acaso(4, 4000, .006)
    a, b = S.operar(s, S.BTC), S.operar(s[:2500], S.BTC)
    assert a[:len(b) - 1] == b[:-1] and len(b) > 100


def com_rumo(k, n, forca):
    """Preço com tendência plantada: o rumo de cada hora puxa um pouco a hora seguinte."""
    g, out, x, r = np.random.default_rng(k), [], np.log(100), 0
    for i in range(n):
        r = forca * r + g.normal(0, .005)
        out.append([1609459200000 + i * H, float(np.exp(x)), float(np.exp(max(x, x + r))), float(np.exp(min(x, x + r))), float(np.exp(x + r))])
        x += r
    return out


def test_regua():
    def z(k, forca, custo):
        return S.periodos([t for j in range(4) for t in S.operar(com_rumo(100 * k + j, 24 * 1825, forca), custo)])
    livre, sorte, bom = [z(k, 0, S.ZERO) for k in range(20)], [z(k, 0, S.OURO) for k in range(20)], [z(50 + k, .35, S.OURO) for k in range(5)]
    m = [x["tudo"]["media"] for x in livre]
    print("   sem custo e sem rumo, média", round(float(np.mean(m)), 4), "% | passam: sorte sem custo", sum(map(S.passou, livre)), "de 20, com custo", sum(map(S.passou, sorte)), "de 20, rumo plantado", sum(map(S.passou, bom)), "de 5")
    assert abs(np.mean(m)) < 4 * np.std(m) / 20 ** .5 + .002 and sum(map(S.passou, livre)) <= 3 and sum(map(S.passou, sorte)) == 0 and all(map(S.passou, bom))


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f(), print("ok", n, flush=True)
