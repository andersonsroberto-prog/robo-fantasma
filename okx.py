"""Leitura dos preços públicos da OKX. Não usa conta nem chave."""
import json
import time
import urllib.parse
import urllib.request

BASES = ["https://us.okx.com", "https://openapi.okx.com", "https://www.okx.com"]
MOEDAS = ["BTC", "ETH", "SOL", "XRP", "DOGE", "ADA", "LINK", "LTC", "AVAX", "BCH"]
H4 = 4 * 3600 * 1000


def contrato(moeda):
    return moeda if "-" in moeda else f"{moeda}-USDT-SWAP"


def ler(caminho, **par):
    url = caminho + "?" + urllib.parse.urlencode(par)
    erro = None
    for tent in range(3):
        for base in BASES:
            try:
                req = urllib.request.Request(base + url, headers={"User-Agent": "robo-fantasma/1.0"})
                r = json.load(urllib.request.urlopen(req, timeout=20))
                if r.get("code") == "0":
                    return r["data"]
                erro = f"{base}: código {r.get('code')} {r.get('msg')}"
            except Exception as e:
                erro = f"{base}: {e}"
        time.sleep(1 + 2 * tent)
    raise RuntimeError(f"OKX não respondeu em {caminho}: {erro}")


def candles(moeda, desde, ate=None, ler=ler, bar="4H", pausa=0.12, volume=False):
    """Candles já fechados, do mais antigo para o mais novo: [ts, abertura, máx, mín, fech] e, se pedido, o volume na moeda."""
    achados, cursor = {}, ate or int(time.time() * 1000) + H4
    while cursor > desde:
        lote = ler("/api/v5/market/history-candles" if ate else "/api/v5/market/candles",
                   instId=contrato(moeda), bar=bar, after=cursor, limit=100)
        if not lote and not ate:                       # a lista recente acabou: continua no histórico
            lote = ler("/api/v5/market/history-candles", instId=contrato(moeda), bar=bar, after=cursor, limit=100)
        if not lote:
            break
        for v in lote:
            if v[8] == "1" and int(v[0]) >= desde:     # v[8] = 1: candle fechado
                achados[int(v[0])] = [int(v[0])] + [float(x) for x in v[1:5]] + ([float(v[6])] if volume else [])
        novo = min(int(v[0]) for v in lote)
        if novo >= cursor:
            break
        cursor = novo
        time.sleep(pausa)
    return [achados[t] for t in sorted(achados)]


def financiamento(moeda, desde, ler=ler, passo=H4):
    """{horário do candle: soma das taxas de financiamento cobradas nele}. A OKX guarda cerca de 3 meses."""
    out, cursor = {}, None
    while True:
        par = dict(instId=contrato(moeda), limit=100)
        if cursor:
            par["after"] = cursor
        lote = ler("/api/v5/public/funding-rate-history", **par)
        for x in lote:
            t = int(x["fundingTime"])
            if t >= desde:
                k = t - t % passo
                out[k] = out.get(k, 0.0) + float(x.get("realizedRate") or x["fundingRate"])
        if not lote or min(int(x["fundingTime"]) for x in lote) <= desde:
            return out
        novo = min(int(x["fundingTime"]) for x in lote)
        if novo == cursor:
            return out
        cursor = novo
        time.sleep(0.12)


def buracos(serie, passo=H4):
    return sum(b[0] - a[0] != passo for a, b in zip(serie, serie[1:]))
