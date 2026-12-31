import os, sys
sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."), os.path.dirname(os.path.abspath(__file__))]
import numpy as np
import corrigida as K
import erros as E
import priceaction as P
import repique_limite as L
from test_erros import com_volume, mercado_inventado
from test_repique import acaso

CUSTO = L.CUSTOS["Cripto, Bybit"]


def test_passo_zero_igual_ao_teste_antigo():
    s = com_volume(acaso(8, 24 * 700, .008))
    antigas = {(t["regra"], t["graf"], t["lado"], t["t"]): t["r"] for t in P.operar(s, CUSTO, list(K.SINAIS))}
    novas = K.operar("BTC", s, CUSTO, "como estava")
    iguais = [abs(antigas[c] - t["r"]) < 1e-12 for t in novas if (c := (t["regra"], t["graf"], t["lado"], t["t"])) in antigas]
    assert len(iguais) > 40 and all(iguais)


def test_limite_na_mao():
    s = [[i * P.H1, 100, 101, 99, 100] for i in range(300)]
    p = P.Serie(s, 1)
    assert K.preencher(p, 5, 99, 4) is None and K.preencher(p, 5, 99.5, 4) == 5                 # só encostar não enche
    s[10] = [10 * P.H1, 100, 130, 99, 100]                                                      # alvo no candle da entrada não conta
    s[20] = [20 * P.H1, 100, 111, 99, 100]
    r, j = K.levar_limite(P.Serie(s, 1), 10, 100, 5.0, 100, (0, 0, 0, 0))
    assert j == 20 and abs(r - 2) < 1e-12
    s[15] = [15 * P.H1, 100, 111, 94, 100]                                                      # bate nos dois: stop
    assert K.levar_limite(P.Serie(s, 1), 10, 100, 5.0, 100, (0, 0, 0, 0)) == (-1.0, 15)
    r, _ = K.levar_limite(P.Serie(s, 1), 10, 100, 5.0, 100, (.0002, .00055, .001, .0002))
    sai = 95 * (1 - .001)
    assert abs(r - (sai - 100 - 100 * .0002 - sai * .00055 - 100 * P.FINANC_DIA * 5 / 24) / 5) < 1e-12


def test_nao_ve_o_futuro():
    s = com_volume(acaso(9, 24 * 700, .008))
    corta = 24 * 600
    a, b = K.operar("X", s, CUSTO), K.operar("X", s[:corta], CUSTO)
    lim = s[corta - 24 * 35][0]
    f = lambda z: [(t["t"], round(t["r"], 9)) for t in z if t["t"] < lim]
    assert f(a) == f(b) and len(f(a)) > 30


def um(k):
    base = mercado_inventado(k)
    ops = [t for m, s in base.items() for t in K.operar(m, s, CUSTO) if t["t"] >= E_ANOS[0]]
    z = K.resumo(ops, [("estudo", E_ANOS[0], E_ANOS[1]), ("conferencia", E_ANOS[1], E_ANOS[2])])
    return z["veredito"], z["juntos"]["media"], z["juntos"]["n"]


E_ANOS = [int(np.datetime64(f"{a}-01-01").astype("datetime64[ms]").astype(np.int64)) for a in (2021, 2025, 2026)]


def test_sorte(n=8):
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor() as ex:
        z = list(ex.map(um, range(300, 300 + n)))
    print("   em mercado de pura sorte:", [x[0] for x in z].count("reprovada"), "de", n, "reprovadas; média", round(float(np.mean([x[1] for x in z])), 3), "em", z[0][2], "operações")
    assert sum(x[0] != "reprovada" for x in z) <= 1


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f(*([int(sys.argv[1])] if n == "test_sorte" and sys.argv[1:] else [])), print("ok", n, flush=True)
