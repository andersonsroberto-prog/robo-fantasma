"""Esquadrão Momento: 10 robôs ao vivo, um por moeda, em conta fantasma.

A regra é a mesma da pesquisa, sem nenhum ajuste: no fechamento de domingo (UTC) compra o que subiu em
28 dias e vende o que caiu, com stop a 3 ATR. Ela passou no estudo e em 2025, mas não na prova de 2026.
Por isso roda aqui só com dinheiro fictício: o preço que ainda vai acontecer é o teste limpo que sobrou.
"""
import os
import time

import okx
import orbita as O
import pesquisa_nova as N
from motor import DIA, sorteio

H4 = 4 * 3600 * 1000
DIAS = 28
FECHA_SEMANA = 7 * DIA


def proxima_decisao(agora):
    """Segunda-feira, 00:00 UTC (domingo, 21h em Fortaleza)."""
    base = 4 * DIA                                             # 05/01/1970 foi segunda-feira
    return base + ((agora - base) // FECHA_SEMANA + 1) * FECHA_SEMANA


def aberto(t, preco, ate):
    c = O.C
    return t["qtd"] * (t["lado"] * (preco - t["entrada"]) - c.taxa * (preco + t["entrada"])) - t["qtd"] * t["entrada"] * N.FINANC_DIA * max(0, ate - t["desde"]) / DIA


def montar(base, inicio, agora):
    ds = {m: N.diario(s) for m, s in base.items()}
    alvo = N.momento(DIAS)(ds)
    robos, eventos, sorte = [], [], 0.0
    for m, s in base.items():
        x = N.segurar(ds[m], s, alvo[m], inicio, vivo=True)
        p, ate = s[-1][4], s[-1][0] + H4
        ops, pos, pend = x["ops"], x["pos"], x["pend"]
        for t in ops + ([pos] if pos else []):                 # gêmea sorteada: mesma hora, lado no cara ou coroa
            g = t if sorteio(f"momento|{m}|{t['desde']}") < .5 else t["gemea"]
            fim = g.get("fim")
            sorte += g["res"] - g["qtd"] * g["entrada"] * N.FINANC_DIA * (g["ate"] - g["desde"]) / DIA if "res" in g else aberto(g, p, ate)
            assert fim is None or fim >= g["desde"]
        N.financiar(ops)
        d = ds[m]
        rid = "M28" + m
        robos.append(dict(
            id=rid, moeda=m, regra=None, minutos=1440, estado=x["estado"], fechado=round(sum(t["res"] for t in ops), 2), aberto=round(aberto(pos, p, ate), 2) if pos else 0,
            ops=len(ops), ganhas=sum(t["res"] > 0 for t in ops), custos=round(sum(t["custo"] for t in ops), 2), recusas=0, preco=p,
            forca=round(d[-1][4] / d[-1 - DIAS][4] - 1, 4), lado_semana=alvo[m][-1],
            pos=pos and dict(lado=pos["lado"], entrada=O.arred(pos["entrada"]), stop=O.arred(pos["stop"]), alvo=None, qtd=O.arred(pos["qtd"]), desde=pos["desde"]),
            pend=pend and dict(lado=pend["lado"], dist=O.arred(pend["dist"])),
            ultimas=[dict(lado=t["lado"], entrada=O.arred(t["entrada"]), saida=O.arred(t["saida"]), motivo="semana" if t["motivo"] == "prazo" else t["motivo"], res=round(t["res"], 2), ate=t["fim"]) for t in ops[-6:]]))
        for t in ops + ([pos] if pos else []):
            eventos.append(dict(t=t["desde"], id=rid, tipo="entrou", lado=t["lado"], preco=O.arred(t["entrada"])))
            if "res" in t:
                eventos.append(dict(t=t["fim"], id=rid, tipo="saiu", lado=t["lado"], preco=O.arred(t["saida"]), motivo="semana" if t["motivo"] == "prazo" else t["motivo"], res=round(t["res"], 2)))
    return dict(inicio=inicio, capital=O.C.capital, fechou=min(s[-1][0] for s in base.values()) + H4, decide=proxima_decisao(agora), financ_dia=N.FINANC_DIA,
                robos=robos, sorteada=round(sorte, 2)), eventos


def ao_vivo(ler=okx.ler, agora=None):
    agora = agora or int(time.time() * 1000)
    arq = os.path.join(O.AQUI, "inicio_momento.txt")
    if os.path.exists(arq):
        inicio = int(open(arq).read())
    else:
        inicio = agora
        open(arq, "w").write(str(inicio))
    base = {}
    for m in okx.MOEDAS:
        s = okx.candles(m, inicio - inicio % DIA - 70 * DIA, None, ler, "4H", volume=True)
        if len(s) < 6 * 60 or okx.buracos(s, H4):
            raise RuntimeError(f"{m}: histórico incompleto para o Momento")
        base[m] = s
    fim = min(s[-1][0] for s in base.values())
    return montar({m: [v for v in s if v[0] <= fim] for m, s in base.items()}, inicio, agora)
