"""Previsões do Kronos-small, uma por dia e por moeda, só com o que já tinha fechado. Uso: python kronos_prever.py BTC saida.json"""
import json
import sys
import time

import numpy as np

import okx
from motor import DIA

H1 = 3600 * 1000
# nome: candle em horas, candles lidos, passos previstos
VISOES = {"24 horas": (1, 488, 24), "3 dias": (4, 494, 18), "7 dias": (24, 505, 7)}
FUTUROS = 200


def juntar(s, h, base=1):
    """Candles de `base` horas agrupados em h horas, sem grupos incompletos."""
    if h == base:
        return s
    g = {}
    for v in s:
        g.setdefault(v[0] - v[0] % (h * H1), []).append(v)
    return [[t, x[0][1], max(v[2] for v in x), min(v[3] for v in x), x[-1][4], sum(v[5] for v in x)] for t, x in sorted(g.items()) if len(x) == h // base]


def selo(t):
    g = time.gmtime(t / 1000)
    return [g.tm_min, g.tm_hour, g.tm_wday, g.tm_mday, g.tm_mon]


def entrada(s, passo, n, passos, quando):
    """Últimos n candles fechados até `quando`; None se faltar algum."""
    x = s["v"][s["onde"].get(quando - passo, -1) - n + 1:s["onde"].get(quando - passo, -1) + 1] if quando - passo in s["onde"] else []
    if len(x) != n or x[0][0] != quando - n * passo:
        return None
    velas = [v[1:6] + [v[5] * sum(v[1:5]) / 4] for v in x]
    return velas, [selo(v[0]) for v in x], [selo(quando + k * passo) for k in range(passos)]


def replay(fech, passos, quantos, g):
    """Comparação: futuros montados sorteando os próprios movimentos recentes, sem modelo nenhum."""
    r = np.diff(np.log(fech))
    return fech[-1] * np.exp(r[g.integers(0, len(r), (quantos, passos))].sum(1))


def resumo(fim, agora):
    return [round(float((fim > agora).mean() + (fim == agora).mean() / 2), 4)] + [round(float(x / agora - 1), 5) for x in np.percentile(fim, (10, 25, 50, 75, 90))]


def prever(moeda, s1, dias, modelo, tok, futuros=FUTUROS):
    import kronos_motor as K
    out = {n: [] for n in VISOES}
    series = {n: dict(v=(v := juntar(s1, h)), onde={x[0]: i for i, x in enumerate(v)}) for n, (h, _, _) in VISOES.items()}
    hora = {v[0]: v[4] for v in s1}
    for j, dia in enumerate(dias):
        for i, (nome, (h, n, p)) in enumerate(VISOES.items()):
            e = entrada(series[nome], h * H1, n, p, dia)
            if not e:
                continue
            sem = (dia // DIA) * 1000 + okx.MOEDAS.index(moeda) * 10 + i
            fech = np.array([v[3] for v in e[0]])
            fim = K.futuros(modelo, tok, *e, futuros, sem)[:, -1, 3]
            real = hora.get(dia + p * h * H1 - H1)                   # fechamento do último candle previsto
            out[nome].append([dia, fech[-1]] + resumo(fim, fech[-1]) + resumo(replay(fech, p, 2000, np.random.default_rng(sem)), fech[-1])
                             + [None if real is None else round(real / fech[-1] - 1, 5)])
        if j % 50 == 0:
            print(moeda, time.strftime("%Y-%m-%d", time.gmtime(dia / 1000)), {n: v[-1][2:5] for n, v in out.items() if v}, flush=True)
    return out


def principal(moeda, saida, de="2024-07-01", ate="2026-01-01"):
    import kronos_motor as K
    from pesquisa import ler_com_limite
    from rodada import ms
    a, b = ms(de), ms(ate)
    s1 = okx.candles(moeda, a - 510 * DIA, b, ler_com_limite, "1H", 0, True)
    print(moeda, len(s1), "candles de 1 h, faltam", sum((y[0] - x[0]) // H1 - 1 for x, y in zip(s1, s1[1:])), flush=True)
    modelo, tok = K.carregar()
    dias = list(range(a, b, DIA))
    serie = dict(v=s1, onde={v[0]: i for i, v in enumerate(s1)})
    dif = K.conferir(modelo, tok, *entrada(serie, H1, 488, 24, dias[60]))
    print("diferença para o programa original:", dif, flush=True)
    assert dif < 1e-3, "o amostrador rápido não repetiu o Kronos original"
    t = time.time()
    v = prever(moeda, s1, dias, modelo, tok)
    print("minutos", round((time.time() - t) / 60, 1), {n: len(x) for n, x in v.items()})
    json.dump(dict(moeda=moeda, visoes=v), open(saida, "w"))


if __name__ == "__main__":
    principal(*sys.argv[1:])
