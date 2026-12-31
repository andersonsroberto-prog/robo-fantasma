"""Sonda: o arquivo público da Binance (data.binance.vision) abre daqui? Mede só o acesso."""
import io, re, time, urllib.request, urllib.error, zipfile
def ler(u):
    try:
        return urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read()
    except urllib.error.HTTPError as e:
        return e.code
    except Exception as e:
        return str(e)[:80]
V = "https://data.binance.vision/data/"
for u in ("futures/um/monthly/fundingRate/BTCUSDT/BTCUSDT-fundingRate-2021-01.zip", "futures/um/monthly/fundingRate/LUNAUSDT/LUNAUSDT-fundingRate-2022-04.zip", "futures/um/monthly/klines/BTCUSDT/8h/BTCUSDT-8h-2021-01.zip",
          "spot/monthly/klines/BTCUSDT/8h/BTCUSDT-8h-2021-01.zip", "spot/monthly/klines/BTCUSDT/8h/BTCUSDT-8h-2025-06.zip", "futures/um/monthly/fundingRate/BTCUSDT/BTCUSDT-fundingRate-2026-11.zip"):
    t = time.time(); b = ler(V + u)
    if isinstance(b, bytes):
        x = zipfile.ZipFile(io.BytesIO(b)); l = x.read(x.namelist()[0]).decode().splitlines(); print("OK", u, len(l), l[:3], round(time.time() - t, 2))
    else: print("NAO", u, b)
b = ler("https://s3-ap-northeast-1.amazonaws.com/data.binance.vision?delimiter=/&prefix=data/futures/um/monthly/fundingRate/")
if isinstance(b, bytes):
    s = re.findall(r"fundingRate/([A-Z0-9_]+)/</Prefix>", b.decode()); print(len(s), "contratos", s[:8], "mais:", "<IsTruncated>true" in b.decode())
    for n in ("BTCUSDT", "LUNAUSDT"):
        k = ler(f"https://s3-ap-northeast-1.amazonaws.com/data.binance.vision?prefix=data/futures/um/monthly/fundingRate/{n}/"); f = sorted(set(re.findall(r"fundingRate-(\d{4}-\d\d)\.zip<", k.decode()))) if isinstance(k, bytes) else k; print(n, f[:1], f[-1:], len(f))
else: print("lista", b)
