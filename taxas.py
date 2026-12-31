"""Quanto a OKX cobra de verdade: financiamento pago nos últimos 3 meses e a distância entre compra e venda agora. Só leitura pública.

Feito em 31/12/2026, porque o Anderson desconfiou da taxa. Os testes usavam 0,03% por dia de financiamento, estimado, e quase todos cobravam
isso dos dois lados. Na vida real um lado paga ao outro: com a taxa positiva, quem está comprado paga e quem está vendido recebe.
"""
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np

import okx

ACOES = ("SMR OXY MURATA UMC PEP MELI ADI GILD BIDU PDD MPWR IBKR BAC CEG AMGN ABBV NVO GE VST TWST MP CVNA CRML RUM GS V JPM MCD VICR SOFI TXN NKE ACN GTLB "
         "HUT XOM GPRO AMC IONQ DDOG PYPL MARA WMT MRK MRNA OUST NET RIOT KO SHOP CRM OKTA APP SNOW ZM JNJ UNH TTWO OSCR ON").split()   # as dos prints dele
CRIPTOS = okx.MOEDAS + "DOT UNI ATOM ETC TRX FIL AAVE XLM ALGO CRV ENA ARB APT HBAR SUI NEAR EIGEN DYDX GALA GMX".split()


def um(m):
    try:
        f = okx.financiamento(m, int((time.time() - 92 * 86400) * 1000), passo=3600000)
        t = okx.ler("/api/v5/market/ticker", instId=okx.contrato(m))[0]
        dias = (max(f) - min(f)) / 86400000
        a, b = float(t["askPx"]), float(t["bidPx"])
        return m, dict(dias=round(dias), por_dia=sum(f.values()) / dias, distancia=(a - b) / ((a + b) / 2), giro_usd=float(t["volCcy24h"]) * float(t["last"]))
    except Exception as e:
        return m, str(e)[:100]


def principal():
    out = dict(feito=int(time.time() * 1000))
    for nome, lista in (("acoes", ACOES), ("criptos", CRIPTOS)):
        with ThreadPoolExecutor(3) as p:
            r = dict(p.map(um, lista))
        bom = {k: v for k, v in r.items() if isinstance(v, dict)}
        print(nome, len(bom), "de", len(lista), "| falhas:", {k: v for k, v in r.items() if k not in bom}, flush=True)
        q = lambda c: [round(float(x) * 100, 4) for x in np.percentile([v[c] for v in bom.values()], [10, 25, 50, 75, 90])]
        resumo = dict(quantas=len(bom), financ_por_dia_pct=q("por_dia"), distancia_pct=q("distancia"), giro_mediano=round(float(np.median([v["giro_usd"] for v in bom.values()]))),
                      financ_medio_pct=round(100 * float(np.mean([v["por_dia"] for v in bom.values()])), 4))
        print("RESUMO", nome, json.dumps(resumo), flush=True)
        out[nome] = dict(resumo=resumo, cada=bom)
    json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs", "taxas.json"), "w"))


if __name__ == "__main__":
    principal()
