"""Só entrar nos mais fortes (ou nos mais fracos, para vender) melhora o Caçador? Escrito em 30/12/2026, antes do resultado.

Ideia do vídeo de arwazaz_ que o Anderson mandou: alinhar todos os mercados pela força e ignorar o meio.
Força: quanto o ativo andou nos últimos 7 dias, em oscilações diárias dele mesmo, para um dia calmo do Bitcoin e um dia
louco de moeda pequena valerem o mesmo. Uma medida só, escolhida aqui.
Na hora de cada entrada do Caçador, os 20 ativos são postos em fila no sentido da entrada: para comprar, o mais forte
na frente; para vender, o mais fraco na frente. "Líder" é quem está no terço da frente.
Passa se as entradas líderes renderem mais que as outras com 95% de certeza no estudo (2021 a 2024) e 80% em 2025,
contando semanas inteiras como no `aprendiz.py`. 2026 segue guardado.
A força relativa de 28 dias, como robô sozinho, já tinha sido reprovada em 29/12.
"""
import json
import os
import time

import numpy as np

import aprendiz as A
import cacador as C
import repique_limite as L

H1, OLHA = C.H1, 7 * 24


def fila_de_forca(base):
    """{hora em que o candle fechou: {ativo: força}}"""
    out = {}
    for m, s in base.items():
        x = C.Mapa(s, L.CUSTOS["Cripto, Bybit"])
        for i in range(OLHA, len(s)):
            if x.md[i] and s[i][0] - s[i - OLHA][0] == OLHA * H1:
                out.setdefault(s[i][0] + H1, {})[m] = (s[i][4] - s[i - OLHA][4]) / x.md[i][2]
    return out


def lugar(forcas, ativo, lado):
    """Parte dos outros ativos que ficou para trás no sentido da entrada: 1 é o primeiro da fila."""
    outros = [v for a, v in forcas.items() if a != ativo]
    return sum(lado * v < lado * forcas[ativo] for v in outros) / len(outros) if ativo in forcas and len(outros) >= 8 else None


def avaliar(ops, periodos):
    g, r = np.random.default_rng(1), {}
    for nome, a, b in periodos:
        x = [t for t in ops if a <= t["desde"] < b and t["lugar"] is not None]
        f = lambda z: dict(n=len(z), acerto=round(float(np.mean([t["r"] > 0 for t in z])), 3), media=round(float(np.mean([t["r"] for t in z])), 3)) if z else dict(n=0)
        c = A.confere(x, lambda t: t["lugar"] >= 2 / 3, g)
        r[nome] = dict(certeza=None if c is None else round(c, 3), frente=f([t for t in x if t["lugar"] >= 2 / 3]), meio=f([t for t in x if 1 / 3 <= t["lugar"] < 2 / 3]), tras=f([t for t in x if t["lugar"] < 1 / 3]))
    r["passou"] = (r["estudo"]["certeza"] or 0) >= .95 and (r["conferencia"]["certeza"] or 0) >= .80
    return r


def principal():
    from concurrent.futures import ThreadPoolExecutor
    import okx
    from cacador_teste import MAIS
    from pesquisa import ler_com_limite
    from rodada import ms
    moedas, ate = okx.MOEDAS + MAIS, ms("2026-01-01")
    with ThreadPoolExecutor(6) as ex:
        base = dict(zip(moedas, ex.map(lambda m: okx.candles(m, ms("2020-11-01"), ate, ler_com_limite, "1H", 0, True), moedas)))
    base = {m: s for m, s in base.items() if len(s) > 24 * 200}
    ops, fila = [t for t in A.do_cacador(base) if t["ate"] + H1 < ate], fila_de_forca(base)
    for t in ops:
        t["lugar"] = lugar(fila.get(t["sinal"] + H1, {}), t["ativo"], t["lado"])
    pr = [("estudo", ms("2021-01-01"), ms("2025-01-01")), ("conferencia", ms("2025-01-01"), ate)]
    r = avaliar(ops, pr)
    print(len(ops), "entradas")
    for k, v in r.items():
        print(k, json.dumps(v))
    json.dump(dict(feito=int(time.time() * 1000), entradas=len(ops), **r), open(os.path.join(A.AQUI, "docs", "forca_teste.json"), "w"))


if __name__ == "__main__":
    principal()
