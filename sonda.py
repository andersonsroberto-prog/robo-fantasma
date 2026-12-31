"""Olha o que a OKX responde de dentro do GitHub, antes de escrever o robô do financiamento. Só leitura, sem chave."""
import json
import time

import okx

agora = int(time.time() * 1000)


def ver(nome, caminho, corte=700, **p):
    try:
        v = okx.ler(caminho, **p)
        print("\n##", nome, len(v), json.dumps(v[:2])[:corte], flush=True)
        return v
    except Exception as e:
        print("\n##", nome, "ERRO", str(e)[:200], flush=True)
        return []


h = ver("historico BTC", "/api/v5/public/funding-rate-history", instId="BTC-USDT-SWAP", limit=100)
print([(int(x["fundingTime"]) % 28800000, x["fundingRate"], x.get("realizedRate")) for x in h[:5]], "de", h and h[-1]["fundingTime"])
ver("limite 400", "/api/v5/public/funding-rate-history", 200, instId="BTC-USDT-SWAP", limit=400)
ver("agora BTC", "/api/v5/public/funding-rate", instId="BTC-USDT-SWAP")
todos = ver("agora ANY", "/api/v5/public/funding-rate", instId="ANY")
sw = {t["instId"][:-5]: t for t in ver("tickers swap", "/api/v5/market/tickers", instType="SWAP") if t["instId"].endswith("-USDT-SWAP")}
sp = {t["instId"]: t for t in ver("tickers spot", "/api/v5/market/tickers", instType="SPOT") if t["instId"].endswith("-USDT")}
g = {k: float(t["volCcy24h"]) * float(t["last"]) for k, t in sw.items() if k in sp and t["volCcy24h"] and t["last"]}
top = sorted(g, key=lambda k: -g[k])
print("pares nos dois:", len(g), "| 50 mi ou mais:", [(k[:-5], round(g[k] / 1e6), round(float(sw[k]["last"]) / float(sp[k]["last"]) - 1, 5)) for k in top if g[k] >= 5e7])
for k in ("BTC-USDT", "ETH-USDT"):
    for t in (sp[k], sw[k]):
        print(k, t["instId"], "meio spread", (float(t["askPx"]) - float(t["bidPx"])) / float(t["last"]) / 2, t["bidPx"], t["askPx"], t["bidSz"], t["askSz"])
i = ver("contrato", "/api/v5/public/instruments", 1500, instType="SWAP", instId="BTC-USDT-SWAP")
for tipo in ("adl", "regular_update"):
    v = ver("seguro " + tipo, "/api/v5/public/insurance-fund", 1500, instType="SWAP", type=tipo, instFamily="BTC-USDT")
    for x in v[:1]:
        print(len(x["details"]), [(time.strftime("%Y-%m-%d %H:%M", time.gmtime(int(d["ts"]) / 1000)), d.get("adlType"), d.get("balance")) for d in x["details"][:12]])
for m in top[:6]:
    f = okx.financiamento(m[:-5], agora - 7 * 86400000, okx.ler, 3600000)
    print(m, "pagamentos em 7 dias", len(f), "ao ano", round(sum(f.values()) * 365 / 7, 4))
