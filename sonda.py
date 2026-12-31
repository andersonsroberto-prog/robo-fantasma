"""Olha o que a OKX responde de dentro do GitHub sobre fechamento forçado. Só leitura, sem chave."""
import json
import time
import urllib.error
import urllib.parse
import urllib.request

import okx


def cru(base, caminho, **p):
    try:
        r = urllib.request.urlopen(urllib.request.Request(base + caminho + "?" + urllib.parse.urlencode(p), headers={"User-Agent": "robo-fantasma/1.0"}), timeout=20).read().decode()
    except urllib.error.HTTPError as e:
        r = f"HTTP {e.code} " + e.read().decode()[:300]
    except Exception as e:
        r = "ERRO " + str(e)[:200]
    return r


C = "/api/v5/public/insurance-fund"
for base in okx.BASES:
    for p in (dict(instType="SWAP", instFamily="BTC-USDT"), dict(instType="SWAP", uly="BTC-USDT"), dict(instType="SWAP", instFamily="BTC-USDT", type="adl"), dict(instType="SWAP", uly="BTC-USDT", type="adl"), dict(instType="SWAP", instFamily="BTC-USD", type="adl")):
        r = cru(base, C, **p)
        print(base, p, len(r), r[:500], flush=True)
        time.sleep(.3)
print(cru(okx.BASES[2], "/api/v5/public/liquidation-orders", instType="SWAP", instFamily="BTC-USDT", state="filled")[:400])
print(cru(okx.BASES[2], "/api/v5/market/history-mark-price-candles", instId="BTC-USDT-SWAP", bar="1H", limit=2)[:300])
