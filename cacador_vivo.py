"""Caçador ao vivo: de hora em hora varre os ativos, dá a nota de cada um e opera em conta fantasma. Nenhum dinheiro de verdade.

Na primeira rodada escolhe os contratos mais negociados da OKX, mais ouro e prata, e grava a lista em inicio_cacador.json.
Ela não muda mais: trocar de ativo no meio do caminho deixaria o resultado mais bonito do que é.
Duas contas de US$ 1.000 fictícios: "perfeitas" (nota 9 ou 10) e "outras" (até 8). Se a nota presta, a primeira ganha da segunda.
Cada uma arrisca 1% por entrada, uma posição por ativo e no máximo 5 ao mesmo tempo.
"""
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor

import cacador as C
import okx
import orbita as O
import ouro as U
import pesquisa_nova as N
import repique_limite as L
from motor import DIA

H1 = C.H1
ATIVOS, IDADE, JANELA, REFAZ, JUNTAS = 40, 90 * DIA, 55 * DIA, 12 * DIA, 5
METAIS = {"XAU": "Ouro", "XAG": "Prata"}
SEM = {"USDC", "USDE", "USD1", "FDUSD", "DAI", "TUSD", "PYUSD", "XAUT", "PAXG"}          # dólar digital, ou ouro repetido
ARQ = "inicio_cacador.json"


def custo_de(nome):
    return L.CUSTOS["Pepperstone" if nome in METAIS else "Cripto, Bybit"]


def escolher(ler, agora):
    volume = {}
    for t in ler("/api/v5/market/tickers", instType="SWAP"):
        try:
            volume[t["instId"]] = float(t["volCcy24h"]) * float(t["last"])
        except (KeyError, ValueError):
            pass
    serve = [x["instId"] for x in ler("/api/v5/public/instruments", instType="SWAP")
             if x.get("settleCcy") == "USDT" and x.get("ctType") == "linear" and x.get("state") == "live" and agora - int(x.get("listTime") or agora) >= IDADE]
    nome = lambda i: i.split("-")[0]
    fila = sorted((i for i in serve if nome(i) not in SEM and nome(i) not in METAIS), key=lambda i: -volume.get(i, 0))
    return [i for i in serve if nome(i) in METAIS] + fila[:ATIVOS]


def marcar(m):
    """Onde o ativo está agora: lado, estágio, as 10 marcas (None = só dá para saber na confirmação) e a distância até a média."""
    i = len(m.s) - 1
    md, mh = m.md[i], m.mh[i]
    if md is None or mh is None or m.m28[i] is None:
        return None
    x, v = m.dia[i] or m.h4[i] or (1 if md[0] > md[1] else -1), m.s[i]
    sinal = next(((y, topo) for k, y, topo in m.sinais[-3:] if k == i), None)
    if sinal:
        x, topo = sinal
        p = m.pontos(i, x, topo, True)
        if p and all(p[:3]):
            return dict(lado=x, estagio="confirmou", pontos=[int(k) for k in p], nota=sum(p), falta=0)
    p = m.pontos(i, x)
    if p is None:
        return None
    p = [int(k) for k in p]
    p[2] = p[6] = p[7] = None
    falta = x * (v[4] - m.m28[i]) / mh[2]                                                 # em oscilações de 4 horas
    tende = p[0] and p[1] and x * (m.m28[i] - m.m28[i - 5]) > 0
    toque = next((j for j in range(max(i - 5, 1), i + 1) if (m.s[j][2] >= m.m28[j] if x < 0 else m.s[j][3] <= m.m28[j])), None)
    if tende and toque is not None and all(x * (m.s[j][4] - m.m28[j]) > 0 for j in range(toque, i + 1)):
        e = "encostou"
    elif tende and 0 < falta <= .75:
        e = "chegando"
    else:
        e = "tendencia" if tende and falta > 0 else "fora"
    return dict(lado=x, estagio=e, pontos=p, nota=sum(k or 0 for k in p), falta=round(falta, 2))


def trilha(m, dias=7, passo=4):
    """O caminho dos últimos 7 dias, em oscilações diárias do próprio ativo: todos saem do zero e dá para comparar. É desenho, não entra na nota."""
    s, md = m.s, m.md[-1]
    if not md or len(s) <= dias * 24:
        return None
    p = [v[4] for v in s[-1 - dias * 24:]]
    return [round((x - p[0]) / md[2], 2) for x in p[::passo]]


def resumo(t, nome, ativo, fim):
    d = t["risco"] / t["qtd"]
    return dict(ativo=ativo, nome=nome, lado=t["lado"], nota=t["nota"], pontos=t["pontos"], sinal=t["sinal"], desde=t["desde"], entrada=t["entrada"], qtd=t["qtd"],
                stop=t["entrada"] - t["lado"] * d, alvo=t["entrada"] + 2 * t["lado"] * d, res=round(t["res"], 2), oposto=round(t["oposto"], 2),
                agito=t["agito"], largo=t["largo"], aberta=t["ate"] >= fim, ate=None if t["ate"] >= fim else U.saiu(t), motivo=None if t["ate"] >= fim else t["motivo"])


def analisar(ativo, s, desde):
    nome = ativo.split("-")[0]
    m, fim = C.Mapa(s, custo_de(nome)), s[-1][0] + H1
    f = U.fim_falso(s)
    f[-1].append(0.0)
    ops = [resumo(t, nome, ativo, fim) for t in C.entradas(f, custo_de(nome)) if t["sinal"] >= desde]
    e = marcar(m)
    return e and dict(ativo=ativo, nome=nome, preco=O.arred(s[-1][4]), media=O.arred(m.m28[-1]), fechou=fim, trilha=trilha(m), **e), ops, {v[0] + H1: d for v, d in zip(s, m.dia)} if nome == "BTC" else None


def conta(ops, serve):
    """Uma posição por ativo, no máximo JUNTAS ao mesmo tempo; na mesma hora, a nota maior entra primeiro."""
    dentro, out = [], []
    for t in sorted((t for t in ops if serve(t["nota"])), key=lambda t: (t["desde"], -t["nota"], t["ativo"])):
        dentro = [d for d in dentro if d["aberta"] or d["ate"] > t["desde"]]
        if len(dentro) < JUNTAS and all(d["ativo"] != t["ativo"] for d in dentro):
            dentro.append(t)
            out.append(t)
    fechadas = [t for t in out if not t["aberta"]]
    return dict(fechado=round(sum(t["res"] for t in fechadas), 2), aberto=round(sum(t["res"] for t in out if t["aberta"]), 2), ops=len(fechadas), ganhas=sum(t["res"] > 0 for t in fechadas),
                contrario=round(sum(t["oposto"] for t in fechadas), 2), abertas=[t for t in out if t["aberta"]], ultimas=sorted(fechadas, key=lambda t: -t["ate"])[:8])


def rodada(ler=None, agora=None):
    if ler is None:
        from pesquisa import ler_com_limite as ler
    agora = agora or int(time.time() * 1000)
    arq, saida = os.path.join(O.AQUI, ARQ), os.path.join(O.AQUI, "docs", "cacador.json")
    novo = not os.path.exists(arq)
    base = dict(inicio=agora - agora % H1, ativos=escolher(ler, agora)) if novo else json.load(open(arq, encoding="utf-8"))
    try:
        antes = json.load(open(saida, encoding="utf-8"))
    except (OSError, ValueError):
        antes = dict(ops=[], ativos=[])
    if antes.get("inicio") != base["inicio"]:
        antes = dict(ops=[], ativos=[])
    desde = max(base["inicio"], agora - REFAZ)

    def um(a):
        try:
            s = okx.candles(a, agora - agora % DIA - JANELA, None, ler, "1H", 0, True)
            if len(s) < .97 * (JANELA // H1):
                raise RuntimeError(f"só {len(s)} candles")
            return a, analisar(a, s, desde)
        except Exception as e:
            print("caçador:", a, e, flush=True)
            return a, None
    with ThreadPoolExecutor(6) as ex:
        lidos = dict(ex.map(um, base["ativos"]))
    certos = {a: r for a, r in lidos.items() if r}
    if len(certos) < .5 * len(base["ativos"]):
        raise RuntimeError(f"caçador: só {len(certos)} de {len(base['ativos'])} ativos responderam")
    ops = {(t["ativo"], t["sinal"]): t for t in antes["ops"]}
    btc = next((b for _, _, b in certos.values() if b), {})
    for _, novas, _ in certos.values():
        for t in novas:
            t["btc"] = btc.get(t["sinal"] + H1)                                          # lado do diário do Bitcoin naquela hora: é pergunta do Crítico, não entra na nota
            k = (t["ativo"], t["sinal"])
            if k not in ops or ops[k]["aberta"]:                                         # operação fechada não muda mais
                ops[k] = t
    velhos = {x["ativo"]: x for x in antes["ativos"]}
    ativos = [x for a in base["ativos"] if (x := certos[a][0] if a in certos else velhos.get(a))]
    ordem = {"confirmou": 0, "encostou": 1, "chegando": 2, "tendencia": 3, "fora": 4}
    ativos.sort(key=lambda x: (ordem[x["estagio"]], -x["nota"], x["falta"]))
    todas = sorted(ops.values(), key=lambda t: t["desde"])
    d = dict(inicio=base["inicio"], fechou=max(x["fechou"] for x in ativos), atualizado=agora, capital=O.C.capital, nomes=C.NOMES, perfeita=C.PERFEITA, taxa=L.CUSTOS["Cripto, Bybit"][1], taxa_metal=L.CUSTOS["Pepperstone"][1],
             financ_dia=N.FINANC_DIA, ativos=ativos, contas=dict(perfeitas=conta(todas, lambda n: n >= C.PERFEITA), outras=conta(todas, lambda n: n < C.PERFEITA)), ops=todas)
    if novo:
        json.dump(base, open(arq, "w", encoding="utf-8"))
    json.dump(d, open(saida, "w", encoding="utf-8"), ensure_ascii=False)
    print("Caçador:", len(certos), "ativos,", {k: sum(x["estagio"] == k for x in ativos) for k in ordem}, "| melhores", [(x["nome"], x["nota"], x["estagio"]) for x in ativos[:6]], "| entradas", len(todas))
    return d


if __name__ == "__main__":
    rodada()
