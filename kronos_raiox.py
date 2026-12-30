"""Raio-x: por que o Kronos dizia quase 100% no stop? Compara os candles que ele desenha com os de verdade."""
import json
import sys

import numpy as np

import cacador as C
import cenarios as S
import kronos_cenarios as Q
import kronos_motor as K
import okx
import repique_limite as L
from motor import DIA


def raiox(k, velas, preco, lado, dist):
    v = np.asarray(velas)[:, :4]
    amp = lambda x: float(np.mean((x.max(-1) - x.min(-1)))) / dist
    f = k[:, :, 3:4].repeat(4, 2)                                             # só os fechamentos
    alvo, stop, onde = S.batidas(k, preco, lado, dist)
    a, b, _ = S.batidas(k, preco, -lado, dist)
    return dict(amplitude_real=amp(v[-60:]), amplitude_kronos=amp(k), amplitude_kronos_1=amp(k[:, 0]), salto_abertura=float(np.mean(np.abs(k[:, 0, 0] - preco))) / dist,
                salto_medio=float(np.mean(k[:, 0, 0] - preco)) / dist, no_1o_candle=float((onde == 0).mean()), alvo=float(alvo.mean()), stop=float(stop.mean()), contrario_alvo=float(a.mean()), contrario_stop=float(b.mean()),
                fech_alvo=S.desfecho(f, preco, lado, dist)[0], fech_stop=S.desfecho(f, preco, lado, dist)[1], fech_contrario_alvo=S.desfecho(f, preco, -lado, dist)[0], fech_contrario_stop=S.desfecho(f, preco, -lado, dist)[1],
                fim_dp=float(np.std(k[:, -1, 3])) / dist, fim_real=float(np.std(v[42:, 3] - v[:-42, 3])) / dist, nivel=float((preco - v[:, 3].mean()) / v[:, 3].std()), fim_medio=float(np.mean(k[:, -1, 3] - preco)) / dist)


if __name__ == "__main__":
    from pesquisa import ler_com_limite
    from rodada import ms
    modelo, tok = K.carregar()
    a, b, l = ms("2024-07-01"), ms("2026-01-01"), []
    for m in ("BTC", "ADA"):
        s = okx.candles(m, a - 95 * DIA, b, ler_com_limite, "1H", 0, True)
        onde = {v[0]: i for i, v in enumerate(s)}
        for t in C.entradas(s, L.CUSTOS["Cripto, Bybit"])[-24:]:
            i = onde[t["sinal"]]
            e = S.contexto(s, i)
            k = K.futuros(modelo, tok, *e, 200, t["sinal"] // S.H1 % 10 ** 8)[:, :, :4].astype(float)
            x = raiox(k, e[0], s[i][4], t["lado"], t["risco"] / t["qtd"])
            l.append(dict(x, lado=t["lado"]))
            if len(l) % 8 == 1:
                print("RAIOX exemplo", m, t["lado"], {q: round(z, 2) for q, z in x.items()}, "\n   velas", [[round(float(p) / s[i][4] * 100 - 100, 2) for p in c] for c in k[0, :4]], flush=True)
    for z in (1, -1):
        g = [x for x in l if x["lado"] == z]
        print("RAIOX média, lado", z, len(g), json.dumps({q: round(sum(x[q] for x in g) / len(g), 3) for q in g[0] if q != "lado"}))
