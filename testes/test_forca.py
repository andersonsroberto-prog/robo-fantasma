import os, sys
sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."), os.path.dirname(os.path.abspath(__file__))]
import numpy as np
import forca_teste as F
from test_cacador import com_volume
from test_repique import acaso


def test_fila():
    base = {f"M{k}": com_volume(acaso(50 + k, 24 * 90)) for k in range(12)}
    f = F.fila_de_forca(base)
    t = max(f)
    x = F.C.Mapa(base["M3"], F.L.CUSTOS["Cripto, Bybit"])
    s = base["M3"]
    assert abs(f[t]["M3"] - (s[-1][4] - s[-1 - 168][4]) / x.md[-1][2]) < 1e-12 and t == s[-1][0] + F.H1
    ordem = sorted(f[t], key=f[t].get)
    assert F.lugar(f[t], ordem[-1], 1) == 1 and F.lugar(f[t], ordem[0], 1) == 0 and F.lugar(f[t], ordem[0], -1) == 1
    assert F.lugar({k: 1 for k in ordem[:5]}, ordem[0], 1) is None and F.lugar({}, "M1", 1) is None
    corta = F.fila_de_forca({m: s[:-200] for m, s in base.items()})                    # tirar o futuro não muda o passado
    assert all(corta[k] == f[k] for k in corta)


def test_regua():
    pr = [("estudo", 0, 4 * 365 * F.A.DIA), ("conferencia", 4 * 365 * F.A.DIA, 5 * 365 * F.A.DIA)]
    def mundo(k, efeito):
        g = np.random.default_rng(k)
        return [dict(desde=int(d * F.A.DIA), lugar=(l := g.random()), q=[0] * F.A.NQ, r=1.93 if g.random() < .33 + (efeito if l >= 2 / 3 else 0) else -1.07) for d in g.uniform(0, 5 * 365, 2000)]
    sorte, bom = [F.avaliar(mundo(k, 0), pr)["passou"] for k in range(80)], [F.avaliar(mundo(k, .12), pr)["passou"] for k in range(40)]
    print("   passa por sorte", np.mean(sorte), "| passa quando vale", np.mean(bom))
    assert np.mean(sorte) <= .04 and np.mean(bom) >= .8


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f(), print("ok", n)
