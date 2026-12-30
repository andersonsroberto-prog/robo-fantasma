"""A regra exata do robô do ouro (ouro.py) no passado, só como referência para quem olha o robô ao vivo."""
import json
import os
import time

import okx
import orbita as O
import ouro as U
import repique as R
import repique_limite as L


def retrato(ops):
    saldo = topo = queda = 0.0
    for t in ops:
        saldo += t["res"]
        topo = max(topo, saldo)
        queda = max(queda, topo - saldo)
    return dict(n=len(ops), ganhas=sum(t["res"] > 0 for t in ops), liquido=round(saldo, 1), queda=round(queda, 1))


if __name__ == "__main__":
    from pesquisa import ler_com_limite
    from rodada import ms
    out = {}
    for i in ("XAU-USDT-SWAP", "XAUT-USDT"):
        s = okx.candles(i, ms("2022-01-01"), ms("2026-12-30") + 15 * R.H1, ler_com_limite, "1H", 0)
        faltas = [(time.strftime("%Y-%m-%d %H", time.gmtime(a[0] / 1000)), (b[0] - a[0]) // R.H1 - 1) for a, b in zip(s, s[1:]) if b[0] - a[0] != R.H1]
        regra, solta = L.limite(s, s[0][0], U.CUSTO, U.LARGURA, lados=(1,)), U.sem_esperar(s, s[0][0])
        out[i] = dict(de=s[0][0], ate=s[-1][0], regra=retrato(regra), sem_esperar=retrato(solta))
        print("VIVO", i, json.dumps(out[i]), "| buracos", len(faltas), faltas[-5:], flush=True)
        d, _ = U.montar(s[-45 * 24:], s[-1][0] - 5 * 24 * R.H1)
        print("AGORA", i, d["dia"], d["h4"], d["robo"]["estado"], d["robo"]["ordem"], d["velas"][-1], flush=True)
    with open(os.path.join(O.AQUI, "docs", "ouro_passado.json"), "w", encoding="utf-8") as f:
        json.dump(dict(feito=int(time.time() * 1000), **out), f)
