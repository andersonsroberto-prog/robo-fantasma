"""A prova final da rotação: a mistura parada confere, e uma lista com um ativo que disparou não pode passar só por causa dele."""
import os, sys
sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."), os.path.dirname(os.path.abspath(__file__))]
import numpy as np
import mercados as M
import rotacao_final as F

A, B = M.ms("2005-01-01"), M.ms("2025-01-01")
D = np.array([x for x in range(M.ms("2003-06-02") // F.Z.DIA, B // F.Z.DIA) if (x + 3) % 7 < 5])


def mundo(k, foguete=0.0):
    g = np.random.default_rng(k)
    r = g.normal(.0002, .012, (7, len(D)))
    r[3] = g.normal(foguete, .035, len(D))
    c = 100 * np.exp(np.cumsum(r, 1))
    if foguete:
        c[3, :2900] = np.nan
    return c


def test_mistura():
    c = np.array([[100, 110, 121.0], [np.nan, 50, 55]])
    assert np.allclose(F.parada(np.arange(3), c, [0, 0], [0, 0], [.5, .5]), [0, .1, .1])
    assert np.allclose(F.parada(np.arange(3), c, [0, 0], [.01, .01], [.5, .5]), [0, .09, .09])


def test_foguete():
    """Ativos sorteados, um deles escolhido por ter subido muito. Não há vantagem nenhuma em trocar."""
    z = [F.medir(D, mundo(k, .002), [0] * 7, [0] * 7, A, B)[0] for k in range(40)]
    i, m = sum(x["contra_iguais"] >= .95 for x in z), sum(x["contra_mistura"] >= .95 for x in z)
    print("   foguete na lista, sem vantagem real: 'ganha' das partes iguais com 95% em", i, "de 40; da mistura parada em", m, "de 40")
    assert m <= 6


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f(), print("ok", n, flush=True)
