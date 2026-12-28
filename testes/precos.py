"""Preços inventados para testar o motor. Nada aqui vem do mercado.

A máxima e a mínima de cada candle são sorteadas pela fórmula exata de um passeio
aleatório contínuo. Uma versão com poucos passos por candle pulava por cima do stop e
dava lucro falso aos dois robôs.
"""
import math
import random
H4 = 4 * 3600 * 1000


def serie(n, semente, vol=0.012, deriva=None, preco=100.0, t0=1_700_006_400_000):
    r = random.Random(semente)
    t0 -= t0 % (24 * 3600 * 1000)
    out, x = [], math.log(preco)
    for i in range(n):
        a = x
        x = a + (deriva(i) if deriva else 0.0) - vol * vol / 2 + r.gauss(0, vol)
        salto = lambda: math.sqrt((x - a) ** 2 - 2 * vol * vol * math.log(1 - r.random()))
        out.append([t0 + i * H4, math.exp(a), math.exp((a + x + salto()) / 2),
                    math.exp((a + x - salto()) / 2), math.exp(x)])
    return out


def ondas(semente, forca, tam=180):
    """Tendências longas que alternam de direção."""
    r = random.Random(semente * 7 + 1)
    lados = [r.choice((-1, 1)) for _ in range(500)]
    return lambda i: forca * lados[i // tam]
