"""Ordem no ajuste do dia anterior, regra do vídeo de investidor.tubiare (mini índice), trazida para o ouro.

Escrito antes de ver qualquer resultado, em 30/12/2026. No vídeo: às 9h, uma ordem no preço de ajuste do dia anterior,
no sentido em que o preço vai até ele (abriu abaixo, compra no toque; abriu acima, vende), alvo de 0,5%, stop de 0,5%, e o
que sobrar fecha no fim do dia. Se não tocar, não opera. A B3 não está nos dados da OKX, então a ideia foi levada para:
  ouro         ajuste às 13h30 de Nova York (o da COMEX), ordem às 8h de Londres, fecha às 16h45 de Nova York
  BTC e ETH    ajuste às 16h de Nova York (o da CME), mesmos horários
Só dias úteis; a segunda usa o ajuste da sexta. Candles de 15 minutos. Uma versão só, sem variação.
Dentro do candle o preço faz abertura, mínima, máxima, fechamento quando ele sobe, e abertura, máxima, mínima, fechamento
quando cai. Entrada por ordem stop: taxa a mercado e escorregão. Alvo por ordem limite. Sem alavancagem.
Sorteio: nos mesmos toques, o lado vem da moeda (medir de orbita.py). Régua: lucro nos dois períodos, 95% e 80%.
Ouro (XAUT): estudo até 2024, conferência em 2025 e 2026. BTC e ETH: estudo de 2021 a 2024, conferência em 2025.
"""
import json
import os
import sys
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import okx
import orbita as O
import repique_limite as L

M15, PCT = 15 * 60 * 1000, 0.005
NY, LON = ZoneInfo("America/New_York"), ZoneInfo("Europe/London")
AJUSTE = {"ouro": (13, 30), "cripto": (16, 0)}


def ms_de(dia, hora, minuto, fuso):
    return int(datetime(dia.year, dia.month, dia.day, hora, minuto, tzinfo=fuso).timestamp() * 1000)


def caminho(v):
    _, o, h, l, c = v[:5]
    return (o, l, h, c) if c >= o else (o, h, l, c)


def sair(candles, i, k0, e, lado, fim):
    """Anda pelo caminho depois da entrada. Devolve (hora, preço, motivo). k0: trecho do candle i em que a ordem foi pega."""
    stop, alvo = e * (1 - lado * PCT), e * (1 + lado * PCT)
    for j in range(i, len(candles)):
        v = candles[j]
        if v[0] >= fim:
            return v[0], v[1], "fim do dia"
        p = caminho(v)
        if j > i and (lado * (p[0] - stop) <= 0 or lado * (p[0] - alvo) >= 0):      # abriu já além do nível
            return v[0], p[0], "stop" if lado * (p[0] - stop) <= 0 else "alvo"
        for k in range(k0 if j == i else 0, 3):
            b = p[k + 1]
            if lado * (b - stop) <= 0:
                return v[0], stop, "stop"
            if lado * (b - alvo) >= 0:
                return v[0], alvo, "alvo"
    return None


def conta(e, lado, saida, custo, cap):
    """Resultado em dinheiro de uma posição do tamanho da conta, com os custos."""
    tl, tm, es, em = custo
    _, p, motivo = saida
    ent = e * (1 + lado * em)
    p2 = p if motivo == "alvo" else p * (1 - lado * (es if motivo == "stop" else em))
    q = cap / e
    res = q * lado * (p2 - ent) - q * (ent * tm + p2 * (tl if motivo == "alvo" else tm))
    return res, q * lado * (p - e) - res                                              # líquido e quanto o custo levou


def operar(s, tipo, custo, cap=O.C.capital):
    pos = {v[0]: i for i, v in enumerate(s)}
    d, ultimo, ops, dias = datetime.fromtimestamp(s[0][0] / 1000, NY).date(), datetime.fromtimestamp(s[-1][0] / 1000, NY).date(), [], 0
    ref = None
    while d <= ultimo:
        if d.weekday() < 5:
            ini, fim = pos.get(ms_de(d, 8, 0, LON)), ms_de(d, 16, 45, NY)
            if ref and ini:
                dias += 1
                lado = 1 if s[ini][1] < ref else -1 if s[ini][1] > ref else 0
                for i in range(ini, len(s)):
                    if not lado or s[i][0] >= fim - 3 * M15:
                        break
                    p = caminho(s[i])
                    if lado * (p[0] - ref) >= 0:                                  # abriu do outro lado: pega na abertura
                        e, k0 = p[0], 0
                    else:
                        k0 = next((k for k in range(3) if lado * (p[k + 1] - ref) >= 0), None)
                        if k0 is None:
                            continue
                        e = ref
                    a, b = sair(s, i, k0, e, lado, fim), sair(s, i, k0, e, -lado, fim)
                    if a and b:
                        res, gasto = conta(e, lado, a, custo, cap)
                        ops.append(dict(lado=lado, desde=s[i][0], ate=a[0], motivo=a[2], entrada=e, risco=cap * PCT, custo=gasto, res=res, oposto=conta(e, -lado, b, custo, cap)[0]))
                    break
            j = pos.get(ms_de(d, *AJUSTE[tipo], NY))
            ref = s[j][1] if j is not None else None
        d += timedelta(days=1)
    return ops, dias


def retrato(ops, dias):
    n = len(ops)
    if not n:
        return dict(n=0, dias=dias)
    m = {k: sum(t["motivo"] == k for t in ops) for k in ("alvo", "stop", "fim do dia")}
    anos, meses = {}, {}
    for t in ops:
        g = time.gmtime(t["desde"] / 1000)
        anos[g.tm_year] = round(anos.get(g.tm_year, 0) + t["res"], 1)
        meses[g[:2]] = meses.get(g[:2], 0) + t["res"]
    return dict(n=n, dias=dias, acerto=round(sum(t["res"] > 0 for t in ops) / n, 3), liquido=round(sum(t["res"] for t in ops), 1), contrario=round(sum(t["oposto"] for t in ops), 1),
                compras=round(sum(t["res"] for t in ops if t["lado"] > 0), 1), saidas=m, anos=anos, meses=[sum(x > 0 for x in meses.values()), len(meses)])


def principal():
    from pesquisa import ler_com_limite
    from rodada import ms
    agora, saida = ms("2026-12-30"), []
    casos = [("Ouro em token", "XAUT-USDT", "ouro", "Pepperstone", ms("2022-07-15"), ms("2025-01-01"), agora),
             ("Contrato de ouro", "XAU-USDT-SWAP", "ouro", "Pepperstone", ms("2025-04-01"), None, agora),
             ("Bitcoin", "BTC", "cripto", "Cripto, Bybit", ms("2021-01-01"), ms("2025-01-01"), ms("2026-01-01")),
             ("Ethereum", "ETH", "cripto", "Cripto, Bybit", ms("2021-01-01"), ms("2025-01-01"), ms("2026-01-01"))]
    for nome, moeda, tipo, q, de, meio, ate in casos:
        s = okx.candles(moeda, de, ate, ler_com_limite, "15m", 0)
        for c in (q, "Sem custo"):
            ops, dias = operar(s, tipo, L.CUSTOS[c])
            x = dict(nome=nome, custos=c, de=s[0][0], ate=s[-1][0], tudo=retrato(ops, dias))
            if meio:
                x["estudo"], x["conferencia"] = O.medir(ops, de, meio), O.medir(ops, meio, ate)
                x["aprovado"] = O.aprovado(x)
            else:
                x["geral"] = O.medir(ops, de, ate)
            saida.append(x)
            print("AJUSTE", json.dumps(x, ensure_ascii=False), flush=True)
    with open(os.path.join(O.AQUI, "docs", "ajuste.json"), "w", encoding="utf-8") as f:
        json.dump(dict(feito=int(time.time() * 1000), casos=saida), f, ensure_ascii=False)


if __name__ == "__main__":
    sys.exit(principal())
