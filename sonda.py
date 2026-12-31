"""Sonda: o servidor do GitHub consegue ler o histórico público de 1 hora da Dukascopy? Só mede, não guarda preço."""
import lzma, struct, time, urllib.request, urllib.error
B = "https://datafeed.dukascopy.com/datafeed/"
N = ("USA500IDXUSD USATECHIDXUSD USA30IDXUSD USSC2000IDXUSD DEUIDXEUR GBRIDXGBP FRAIDXEUR EUSIDXEUR JPNIDXJPY AUSIDXAUD HKGIDXHKD ESPIDXEUR CHEIDXCHF "
     "XAUUSD XAGUSD COPPERCMDUSD BRENTCMDUSD LIGHTCMDUSD GASCMDUSD EURUSD GBPUSD USDJPY AUDUSD USDCAD USDCHF NZDUSD EURJPY GBPJPY AUDJPY EURGBP").split()
def ler(x, a, m):
    for k in range(4):
        try:
            q = urllib.request.Request(f"{B}{x}/{a}/{m - 1:02d}/BID_candles_hour_1.bi5", headers={"User-Agent": "Mozilla/5.0"})
            b = urllib.request.urlopen(q, timeout=20).read()
            return [struct.unpack(">IIIIIf", d[i:i + 24]) for d in [lzma.decompress(b)] for i in range(0, len(d), 24)] if b else []
        except urllib.error.HTTPError as e:
            if e.code == 404: return None
            erro = e.code
        except Exception as e:
            erro = str(e)[:60]
        time.sleep(2 * k + 1)
    return erro
for x in N:
    t, r = time.time(), []
    for a in (2006, 2010, 2012, 2013, 2015, 2018, 2024):
        v = ler(x, a, 3); r.append(f"{a}:{'-' if v is None else v if not isinstance(v, list) else sum(c[5] > 0 for c in v)}")
    c = next((c for c in (v or []) if c[5] > 0), None) if isinstance(v, list) else None
    print(f"{x:16}", *r, "|", c, f"{time.time() - t:.1f}s", flush=True)
