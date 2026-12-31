"""Histórico de 1 hora da Dukascopy, devagar: um arquivo por vez, para não pesar no servidor deles. Fica no cache do GitHub, não é publicado."""
import lzma
import os
import struct
import sys
import time
import http.client

HOST, PASTA = "datafeed.dukascopy.com", "historico"


def baixar(simbolo, de, ate, limite_min):
    os.makedirs(PASTA, exist_ok=True)
    t0, con, novos, falhas = time.time(), None, 0, 0
    for a in range(ate, de - 1, -1):                                         # do mais novo para o mais velho
        for m in range(12, 0, -1):
            arq = f"{PASTA}/{simbolo}-{a}-{m:02d}.bi5"
            if os.path.exists(arq):
                continue
            for k in range(3):
                if (time.time() - t0) / 60 > limite_min:
                    print("tempo acabou em", a, m, "novos", novos, "falhas", falhas)
                    return
                try:
                    con = con or http.client.HTTPSConnection(HOST, timeout=45)
                    con.request("GET", f"/datafeed/{simbolo}/{a}/{m - 1:02d}/BID_candles_hour_1.bi5", headers={"User-Agent": "Mozilla/5.0"})
                    r = con.getresponse()
                    b = r.read()
                    if r.status in (200, 404):
                        with open(arq, "wb") as f:
                            f.write(b if r.status == 200 else b"")
                        novos += 1
                        break
                    raise RuntimeError(f"código {r.status}")
                except Exception as e:
                    con, falhas = None, falhas + 1
                    print(a, m, str(e)[:60], flush=True)
                    time.sleep(5 * (k + 1))
            time.sleep(.6)
        print(simbolo, a, "feito,", novos, "arquivos,", falhas, "falhas,", round((time.time() - t0) / 60, 1), "min", flush=True)


def ler(simbolo, escala=1000):
    out = {}
    for n in sorted(os.listdir(PASTA)):
        s, a, m = n[:-4].rsplit("-", 2)
        b = open(f"{PASTA}/{n}", "rb").read() if s == simbolo else b""
        if not b:
            continue
        import calendar
        t0, d = calendar.timegm((int(a), int(m), 1, 0, 0, 0)) * 1000, lzma.decompress(b)
        for i in range(0, len(d), 24):
            seg, o, c, l, h, v = struct.unpack(">IIIIIf", d[i:i + 24])
            if v > 0:
                out[t0 + seg * 1000] = [t0 + seg * 1000, o / escala, h / escala, l / escala, c / escala, v]
    return [out[t] for t in sorted(out)]


if __name__ == "__main__":
    baixar(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), float(sys.argv[4]))
