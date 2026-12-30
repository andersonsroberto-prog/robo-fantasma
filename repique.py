"""Venda no repique (e a compra espelhada): o desenho que o Anderson marcou no ouro em 30/12/2026.

Escrito antes de ver qualquer resultado. Médias simples de 7, 14 e 28, as mesmas do gráfico da Bybit:
  1. diário e 4 horas em baixa: MA7 < MA14 < MA28, com o diário fechado abaixo da MA28
  2. no 1 hora, o preço vinha abaixo da MA28 em queda e sobe até encostar nela
  3. em até 6 candles, sem fechar acima da MA28, um candle vermelho fecha abaixo da mínima do anterior: vende na abertura seguinte
  4. stop no topo do repique
Duas saídas: alvo de 2 vezes o risco (no máximo 7 dias), ou metade em 2 vezes, stop na entrada e o resto até fechar acima da MA28.
Mesma régua: 10 moedas, estudo de 2021 a 2024, conferência em 2025, 2026 guardado, 95% e 80% dos sorteios.
O ouro entra só como informação, com o histórico que a OKX tiver.
"""
import json
import os
import time

import okx
import orbita as O
import pesquisa_nova as N
import virada as V
from motor import DIA

H1 = 3600 * 1000
ESPERA, QUEDA, PRAZO = 6, 5, 7 * DIA
OURO = ["XAU-USDT-SWAP", "XAUT-USDT-SWAP", "XAUT-USDT", "PAXG-USDT"]


def media(f, n):
    out, s = [None] * len(f), 0.0
    for i, x in enumerate(f):
        s += x - (f[i - n] if i >= n else 0)
        if i >= n - 1:
            out[i] = s / n
    return out


def juntar(s, h):
    g = {}
    for v in s:
        g.setdefault(v[0] - v[0] % (h * H1), []).append(v)
    return [[t, x[0][1], max(v[2] for v in x), min(v[3] for v in x), x[-1][4]] for t, x in sorted(g.items()) if len(x) == h]


def lado_maior(s, h, exige_preco):
    """{hora em que o candle maior fechou: -1 em baixa, 1 em alta, 0 sem tendência}"""
    c = juntar(s, h)
    f = [v[4] for v in c]
    a, b, d = media(f, 7), media(f, 14), media(f, 28)
    out = {}
    for i, v in enumerate(c):
        x = 0
        if d[i] is not None:
            x = -1 if a[i] < b[i] < d[i] and (not exige_preco or f[i] < d[i]) else 1 if a[i] > b[i] > d[i] and (not exige_preco or f[i] > d[i]) else 0
        out[v[0] + h * H1] = x
    return out


def sinais(s):
    """[(índice do candle que confirma, lado, preço do stop)]"""
    m28 = media([v[4] for v in s], 28)
    dia, h4 = lado_maior(s, 24, True), lado_maior(s, 4, False)
    out, ld, lh, toque = [], 0, 0, None
    for i, v in enumerate(s):
        fecha = v[0] + H1
        ld, lh = dia.get(fecha, ld), h4.get(fecha, lh)
        if m28[i] is None or i < 28 + QUEDA:
            continue
        if toque:
            k, x, topo = toque
            topo = max(topo, v[2]) if x < 0 else min(topo, v[3])
            toque = (k, x, topo)
            if x * (v[4] - m28[i]) <= 0:                               # fechou do outro lado da média: o repique virou outra coisa
                toque = None
            if toque and i > k and x * (v[4] - v[1]) > 0 and x * (v[4] - (s[i - 1][3] if x < 0 else s[i - 1][2])) > 0:
                out.append((i, x, topo))
                toque = None
            elif toque and i - k >= ESPERA:
                toque = None
        if not toque and ld == lh != 0 and (not out or out[-1][0] != i):
            x = ld
            encosta = (v[2] >= m28[i]) if x < 0 else (v[3] <= m28[i])
            if encosta and x * (v[4] - m28[i]) > 0 and x * (s[i - 1][4] - m28[i - 1]) > 0 and x * (m28[i] - m28[i - QUEDA]) > 0:
                toque = (i, x, v[2] if x < 0 else v[3])
    return out, m28


def operar(s, inicio, parcial, c=O.C):
    sin, m28 = sinais(s)
    ops, livre = [], inicio
    for i, x, topo in sin:
        if s[i][0] < livre or i + 2 >= len(s):
            continue
        e = s[i + 1][1]
        dist = x * (e - topo)
        if dist <= e * .0005:
            continue
        if parcial:
            fim = next((s[k][0] + H1 for k in range(i + 1, len(s)) if x * (s[k][4] - m28[k]) < 0), s[-1][0])
            t, o = (V.levar(s, i, y, e, dist, max(fim, s[i + 1][0] + H1), True, c) for y in (x, -x))
        else:
            t, o = (O.simular(s, i + 1, y, dist, 2, min(s[i + 1][0] + PRAZO, s[-1][0]), c) for y in (x, -x))
            for z in (t, o):
                if "res" in z:
                    fin = z["qtd"] * z["entrada"] * N.FINANC_DIA * (z["fim"] - z["desde"]) / DIA
                    z["res"], z["custo"] = z["res"] - fin, z["custo"] + fin
        if t and "res" in t:
            t["oposto"] = o.get("res") if o else None
            t["risco"] = t["qtd"] * dist
            t["sinal"] = s[i][0]
            ops.append(t)
            livre = t["ate"]
    return ops


def retrato(ops, a, b, lado=None):
    x = [t for t in ops if a <= t["desde"] < b and (lado is None or t["lado"] == lado)]
    if not x:
        return dict(n=0)
    return dict(n=len(x), acerto=round(sum(t["res"] > 0 for t in x) / len(x), 3), liquido=round(sum(t["res"] for t in x), 1), bruto=round(sum(t["res"] + t["custo"] for t in x), 1),
                custo_no_risco=round(sum(t["custo"] / t["risco"] for t in x) / len(x), 3), media_em_riscos=round(sum(t["res"] / t["risco"] for t in x) / len(x), 3))


SAIDAS = [("alvo de 2 vezes o risco", False), ("metade no alvo e o resto até a média", True)]


def pesquisar(base, periodos):
    out = []
    for nome, p in SAIDAS:
        ops = [dict(t, moeda=m) for m, s in base.items() for t in operar(s, periodos[0][1], p)]
        x = dict(nome=nome, capital=O.C.capital * len(base), **{n: O.medir(ops, a, b) for n, a, b in periodos})
        x["aprovado"] = O.aprovado(x)
        x["vendas"], x["compras"] = ({n: retrato(ops, a, b, z) for n, a, b in periodos} for z in (-1, 1))
        out.append(x)
        print(nome, json.dumps(x, ensure_ascii=False), flush=True)
    return out


def principal():
    from concurrent.futures import ThreadPoolExecutor
    from pesquisa import ler_com_limite
    from rodada import ms
    pr = [(n, ms(a), ms(b)) for n, a, b in N.PERIODOS]
    ouro = {}
    for i in OURO:
        try:
            s = okx.candles(i, ms("2022-01-01"), ms("2026-12-30") + 14 * H1, ler_com_limite, "1H", 0)
        except Exception as e:
            print(i, "sem dados:", str(e)[:90])
            continue
        if len(s) < 24 * 60:
            print(i, "histórico curto:", len(s))
            continue
        r = {n: {l: retrato(operar(s, s[0][0], p), 0, 9e15, z) for l, z in (("vendas", -1), ("compras", 1))} for n, p in SAIDAS}
        ouro[i] = dict(de=time.strftime("%Y-%m-%d", time.gmtime(s[0][0] / 1000)), candles=len(s), **r)
        print("OURO", i, json.dumps(ouro[i], ensure_ascii=False), flush=True)
        hora = lambda t: time.strftime("%d/%m %Hh", time.gmtime(t / 1000 - 10800))
        print("  últimos sinais:", [(hora(s[k][0]), "venda" if x < 0 else "compra", round(s[k + 1][1], 1) if k + 1 < len(s) else None, "stop", round(t, 1)) for k, x, t in sinais(s)[0][-8:]], flush=True)
    with ThreadPoolExecutor(5) as ex:
        base = dict(zip(okx.MOEDAS, ex.map(lambda m: okx.candles(m, ms("2020-11-01"), pr[-1][2], ler_com_limite, "1H", 0), okx.MOEDAS)))
    print({m: len(s) for m, s in base.items()}, flush=True)
    r = pesquisar(base, pr)
    json.dump(dict(feito=int(time.time() * 1000), candidatas=r, ouro=ouro), open(os.path.join(O.AQUI, "docs", "repique.json"), "w", encoding="utf-8"), ensure_ascii=False)


if __name__ == "__main__":
    principal()
