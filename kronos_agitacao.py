"""O balanço que o Kronos desenha dentro de cada futuro, uma previsão por dia. Uso: python kronos_agitacao.py BTC saida.json

Mesmos dias, candles e sorteios do teste de 29/12 (`kronos_prever.py`), com 50 futuros. A régua está em `agitacao.py`.
"""
import json
import sys
import time

import numpy as np

import okx
from kronos_prever import H1, VISOES, entrada, juntar
from motor import DIA

FUTUROS = 50


def balanco(caminhos, agora, horas):
    """Movimento típico por hora: raiz da média dos movimentos ao quadrado, em todos os futuros. `horas`: duração do candle."""
    f = np.maximum(np.concatenate([np.full((len(caminhos), 1), agora), caminhos], 1), agora * .01)
    return float(((np.diff(np.log(f)) ** 2).mean() / horas) ** .5)


def principal(moeda, saida, de="2024-07-01", ate="2026-01-01"):
    import kronos_motor as K
    from pesquisa import ler_com_limite
    from rodada import ms
    a, b = ms(de), ms(ate)
    s1 = okx.candles(moeda, a - 510 * DIA, b, ler_com_limite, "1H", 0, True)
    modelo, tok = K.carregar()
    series = {n: dict(v=(v := juntar(s1, h)), onde={x[0]: i for i, x in enumerate(v)}) for n, (h, _, _) in VISOES.items()}
    out, t = {n: [] for n in VISOES}, time.time()
    for j, dia in enumerate(range(a, b, DIA)):
        for i, (nome, (h, n, p)) in enumerate(VISOES.items()):
            e = entrada(series[nome], h * H1, n, p, dia)
            if e:
                sem = (dia // DIA) * 1000 + okx.MOEDAS.index(moeda) * 10 + i
                out[nome].append([dia, balanco(K.futuros(modelo, tok, *e, FUTUROS, sem)[:, :, 3], e[0][-1][3], h)])
        if j % 50 == 0:
            print(moeda, j, {n: v[-1][1] for n, v in out.items() if v}, round((time.time() - t) / 60, 1), "min", flush=True)
    json.dump(dict(moeda=moeda, caminho=out), open(saida, "w"))


if __name__ == "__main__":
    principal(*sys.argv[1:])
