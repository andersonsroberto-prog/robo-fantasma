"""Radar de price action: de 4 em 4 horas procura as 12 figuras do `priceaction.py` nos mesmos 42 ativos do Caçador.

É leitura de gráfico, não é robô: não abre operação, nem fantasma. As definições são as mesmas que foram testadas, e a
página mostra ao lado de cada figura o que ela rendeu no passado.
"""
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor

import okx
import priceaction as P

ARQ, H4, OLHA = "inicio_cacador.json", 4 * P.H1, 6                     # as figuras dos últimos 6 candles, ou 24 horas
arred = lambda x: float(f"{x:.6g}")


def ler_ativo(ativo, c):
    """O que aparece no gráfico de 4 horas agora. `c`: candles já fechados."""
    achadas, n = [], len(c)
    for lado in (1, -1):
        v = P.Leitura(c, lado)
        for nome, fs in P.figuras(v).items():
            if nome not in P.NOMES:
                continue
            for i, ordem, stop, vale in fs:
                if i < n - OLHA:
                    continue
                k = i + 1
                if ordem is not None:                                   # espera romper: só vira entrada se o preço passar da ordem
                    k = next((j for j in range(i + 1, min(i + 1 + vale, n)) if v.h[j] >= ordem or v.l[j] <= stop), None)
                    if k is not None and v.h[k] < ordem:
                        continue
                    if k is None and i + vale < n:
                        continue
                    e = ordem if k is None else max(ordem, v.o[k])
                else:
                    e = v.o[k] if k < n else v.c[i]
                dist = max(e - stop, v.a[i])
                if dist > 4 * v.a[i]:
                    continue
                fim = None
                for j in range(k if k is not None else n, n):
                    if v.l[j] <= e - dist or v.h[j] >= e + P.ALVO * dist:
                        fim = "stop" if v.l[j] <= e - dist else "alvo"
                        break
                achadas.append(dict(figura=nome, lado=lado, quando=int(v.t[i]) + H4, estado="espera" if k is None else fim or "aberta",
                                    entrada=arred(lado * e), stop=arred(lado * (e - dist)), alvo=arred(lado * (e + P.ALVO * dist)), andou=round(float((v.c[-1] - e) / dist), 2) if k is not None else None))
    v = P.Leitura(c, 1)
    m = max(0, n - 60)
    lo, hi = v.l[m:].min(), v.h[m:].max()
    return dict(ativo=ativo, nome=ativo.split("-")[0], estrutura=int(v.estr[-1]), figuras=sorted(achadas, key=lambda x: (-x["quando"], x["estado"] in ("stop", "alvo"))),
                zonas=[[arred(b), arred(t)] for b, t in v.zonas(n - 1) if t > lo and b < hi], candles=[[int(x[0])] + [arred(y) for y in x[1:5]] for x in c[m:]])


def rodada(ler=None, agora=None):
    if ler is None:
        from pesquisa import ler_com_limite as ler
    agora, saida = agora or int(time.time() * 1000), os.path.join(P.AQUI, "docs", "priceaction.json")
    fechou = agora - agora % H4
    try:
        antes = json.load(open(saida, encoding="utf-8"))
        if antes["fechou"] >= fechou:
            print("Price action: nenhum candle novo de 4 horas")
            return antes
    except (OSError, ValueError, KeyError):
        pass
    ativos = json.load(open(os.path.join(P.AQUI, ARQ), encoding="utf-8"))["ativos"]

    def um(a):
        try:
            c = [v for v in okx.candles(a, fechou - 75 * P.DIA, None, ler, "4H", 0) if v[0] < fechou]
            if len(c) < 260 or c[-1][0] != fechou - H4:
                raise RuntimeError(f"só {len(c)} candles, ou o último ainda não chegou")
            return ler_ativo(a, c)
        except Exception as e:
            print("price action:", a, e, flush=True)
    with ThreadPoolExecutor(6) as ex:
        r = [x for x in ex.map(um, ativos) if x]
    if len(r) < .5 * len(ativos):
        raise RuntimeError(f"price action: só {len(r)} de {len(ativos)} ativos responderam")
    d = dict(fechou=fechou, atualizado=agora, ativos=r)
    json.dump(d, open(saida, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("Price action:", len(r), "ativos,", sum(len(x["figuras"]) for x in r), "figuras nas últimas 24 horas")
    return d


if __name__ == "__main__":
    rodada()
