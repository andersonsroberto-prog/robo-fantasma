"""Caçador ao vivo: de hora em hora varre os ativos, dá a nota de cada um e opera em conta fantasma. Nenhum dinheiro de verdade.

Na primeira rodada escolhe os contratos mais negociados da OKX, mais ouro e prata, e grava a lista em inicio_cacador.json.
Ela não muda mais: trocar de ativo no meio do caminho deixaria o resultado mais bonito do que é.
Duas contas de US$ 1.000 fictícios: "perfeitas" (nota 9 ou 10) e "outras" (até 8). Se a nota presta, a primeira ganha da segunda.
Cada uma arrisca 1% por entrada, uma posição por ativo e no máximo 5 ao mesmo tempo. Quem escolhe é `carteira.py`, a mesma do teste.

Flagrante (desde 31/12/2026): a regra entra na abertura do candle, mas o GitHub só acorda minutos depois. Quando a varredura vê o sinal, grava
a hora e a cotação de compra e venda daquele instante, e refaz a operação com esse preço, ao lado da conta da regra. Sinal que só aparece mais
de uma hora depois não tinha como ser operado: ganha a marca "replay" e não entra nessa conta. A regra e as duas contas não mudaram.
"""
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor

import cacador as C
import carteira as K
import okx
import orbita as O
import ouro as U
import pesquisa_nova as N
import repique_limite as L
from motor import DIA

H1 = C.H1
ATIVOS, IDADE, JANELA, REFAZ, JUNTAS, MIN = 40, 90 * DIA, 55 * DIA, 12 * DIA, K.TETO, 60 * 1000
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
            return dict(lado=x, estagio="confirmou", pontos=[int(k) for k in p], nota=sum(p), falta=0, risco=m.risco(i, x, topo))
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


def cotar(ativo, ler):
    """(compra, venda) agora: quanto se paga para comprar e quanto se recebe para vender. None se a corretora não respondeu."""
    try:
        t = ler("/api/v5/market/ticker", instId=ativo)[0]
        return float(t["askPx"]), float(t["bidPx"])
    except Exception as e:
        print("caçador: sem cotação de", ativo, e, flush=True)
        return None


def minutos(ativo, de, ate, ler):
    """Candles de 1 minuto que abriram em [de, ate). A lista recente guarda um dia; o resto está no histórico."""
    out = []
    for lista in ("candles", "history-candles"):
        v = ler("/api/v5/market/" + lista, instId=ativo, bar="1m", after=ate, limit=100)
        out = max(out, sorted([int(x[0])] + [float(y) for y in x[1:5]] for x in v if de <= int(x[0]) < ate), key=len)
        if len(out) >= (ate - de) // MIN:
            break
    return out


def flagrar(ativo, x, agora, ler):
    """O que dava para fazer no instante em que a varredura viu o sinal."""
    c = cotar(ativo, ler)
    return dict(ativo=ativo, sinal=x["fechou"] - H1, desde=x["fechou"], lado=x["lado"], nota=x["nota"], risco=x["risco"], visto=agora, pago=c and c[0 if x["lado"] > 0 else 1], aberta=True, res=None)


def acompanhar(f, s, ler):
    """Leva a operação do flagrante até o último candle fechado, com o preço que existia. A mesma distância de stop da regra, contada do que foi pago."""
    fim = f["desde"] + H1
    if not f["aberta"] or f["visto"] >= fim or s[-1][0] < f["desde"]:
        return f
    f, custo = dict(f), custo_de(f["ativo"].split("-")[0])
    if "resto" not in f:                                                                 # o pedaço da hora da entrada que veio depois do flagrante
        de = f["visto"] - f["visto"] % MIN + MIN
        m = minutos(f["ativo"], de, fim, ler) if de < fim else []
        if len(m) < (fim - de) // MIN and s[-1][0] < f["desde"] + 12 * H1 or not (f["pago"] or m):       # faltou minuto: tenta de novo na próxima hora
            return f
        f["pago"] = f["pago"] or m[0][1]
        f["resto"] = [f["visto"], f["pago"], max([f["pago"]] + [v[2] for v in m]), min([f["pago"]] + [v[3] for v in m]), m[-1][4] if m else f["pago"]]
    serie = U.fim_falso([f["resto"]] + [v[:5] for v in s if v[0] >= fim])
    if len(serie) == 2:
        serie[-1][0] = fim
    t = L.posicao(serie, 0, f["lado"], f["lado"], f["pago"] / (1 + f["lado"] * custo[3]), f["risco"], custo, limite=False)
    aberta = t["ate"] >= serie[-1][0]
    return dict(f, res=round(t["res"], 2), aberta=aberta, ate=None if aberta else U.saiu(t), motivo=None if aberta else t["motivo"])


def execucao(ops, flagras):
    """O resultado das mesmas operações, no preço da regra e no preço que existia quando o robô viu."""
    f = {(x["ativo"], x["sinal"]): x for x in flagras}
    pares = [(t, f.get((t["ativo"], t["sinal"]))) for t in ops]
    vistas = [(t, x) for t, x in pares if x and x["visto"] < x["desde"] + H1]
    prontas = [(t, x) for t, x in vistas if not t["aberta"] and not x["aberta"]]
    atraso = sorted((x["visto"] - x["desde"]) / MIN for _, x in vistas)
    return dict(vistas=len(vistas), replay=len(pares) - len(vistas), prontas=len(prontas), regra=round(sum(t["res"] for t, _ in prontas), 2), real=round(sum(x["res"] for _, x in prontas), 2),
                atraso=round(atraso[len(atraso) // 2]) if atraso else None)


def conta(ops, serve, flagras=()):
    """A carteira de uma das contas, o que ficou de fora por falta de vaga e quanto valeu no preço que existia."""
    out, fora = K.escolher(ops, lambda t: serve(t["nota"]))
    fechadas, recusadas = [t for t in out if not t["aberta"]], [t for t in fora if not t["aberta"]]
    return dict(execucao=execucao(out, flagras), recusadas=dict(n=len(fora), fechadas=len(recusadas), ganhas=sum(t["res"] > 0 for t in recusadas), res=round(sum(t["res"] for t in recusadas), 2)),
                fechado=round(sum(t["res"] for t in fechadas), 2), aberto=round(sum(t["res"] for t in out if t["aberta"]), 2), ops=len(fechadas), ganhas=sum(t["res"] > 0 for t in fechadas),
                contrario=round(sum(t["oposto"] for t in fechadas), 2), abertas=[t for t in out if t["aberta"]], ultimas=sorted(fechadas, key=lambda t: -t["ate"])[:8])


def rodada(ler=None, agora=None):
    if ler is None:
        from pesquisa import ler_com_limite as ler
    relogio = (lambda: agora) if agora else (lambda: int(time.time() * 1000))
    agora = agora or relogio()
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
    flagras = {(f["ativo"], f["sinal"]): f for f in antes.get("flagras", [])}

    def um(a):
        try:
            s = okx.candles(a, agora - agora % DIA - JANELA, None, ler, "1H", 0, True)
            if len(s) < .97 * (JANELA // H1):
                raise RuntimeError(f"só {len(s)} candles")
            r = analisar(a, s, desde)
        except Exception as e:
            print("caçador:", a, e, flush=True)
            return a, None
        try:                                                                             # o flagrante é um extra: se falhar, a varredura segue
            if r and r[0]["estagio"] == "confirmou" and (k := (a, r[0]["fechou"] - H1)) not in flagras and k[1] >= desde:
                flagras[k] = flagrar(a, r[0], relogio(), ler)
            for k in [k for k in list(flagras) if k[0] == a]:
                flagras[k] = acompanhar(flagras[k], s, ler)
        except Exception as e:
            print("caçador: flagrante", a, e, flush=True)
        return a, r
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
             financ_dia=N.FINANC_DIA, ativos=ativos, contas=dict(perfeitas=conta(todas, lambda n: n >= C.PERFEITA, flagras.values()), outras=conta(todas, lambda n: n < C.PERFEITA, flagras.values())), ops=todas,
             flagras=sorted(flagras.values(), key=lambda f: (f["desde"], f["ativo"])))
    if novo:
        json.dump(base, open(arq, "w", encoding="utf-8"))
    json.dump(d, open(saida, "w", encoding="utf-8"), ensure_ascii=False)
    print("Caçador:", len(certos), "ativos,", {k: sum(x["estagio"] == k for x in ativos) for k in ordem}, "| melhores", [(x["nome"], x["nota"], x["estagio"]) for x in ativos[:6]], "| entradas", len(todas))
    return d


if __name__ == "__main__":
    rodada()
