"""A compra no recuo do ouro ganhou por causa da entrada ou só porque o ouro subiu?

Esta pergunta nasceu depois de ver o resultado, então nada aqui aprova a regra: só diz se vale investigar.
Compara cada lado com entradas em horas sorteadas, com o mesmo stop (1 ATR de 4 h), alvo, prazo e custo da Pepperstone:
  - "mesma tendência": horas em que o diário e o 4 h já apontavam para o mesmo lado
  - "qualquer hora": horas quaisquer do histórico
"""
import bisect
import json
import math
import os
import random
import time

import okx
import orbita as O
import repique as R
import repique_limite as L

SORTEIOS = 2000


def horas(s):
    dia, h4, at = R.lado_maior(s, 24, True), R.lado_maior(s, 4, False), L.atr4(s)
    ld = lh = 0
    a, out = None, []
    for i in range(1, len(s) - 1):
        ld, lh, a = dia.get(s[i][0], ld), h4.get(s[i][0], lh), at.get(s[i][0], a)
        if a:
            out.append((i, ld if ld == lh else 0, a))
    return out


def passeio(todas, prox, p, r):
    """Anda no tempo como a regra: livre, entra em cada hora com chance p; dentro, espera sair. Devolve (n, soma)."""
    i, n, soma, lp = 0, 0, 0.0, math.log(1 - p) if p < 1 else None
    while True:
        if lp:
            i += int(math.log(1 - r.random()) / lp)
        if i >= len(todas):
            return n, soma
        n, soma, i = n + 1, soma + todas[i][2], prox[i]


def sortear(todas, n, r):
    """Médias de SORTEIOS passeios que fazem, em média, n operações.

    Antes eu sorteava horas soltas e jogava fora as que se cruzavam. Isso sobrava com as operações curtas, que são quase
    sempre as de stop, e a regra parecia melhor do que era: na sorte pura vencia 85% dos sorteios, e não 50%.
    """
    desde = [t[0] for t in todas]
    prox = [bisect.bisect_left(desde, t[1] + R.H1) for t in todas]
    lo, hi = 1e-5, 1.0
    for _ in range(12):
        p = math.sqrt(lo * hi)
        m = sum(passeio(todas, prox, p, r)[0] for _ in range(40)) / 40
        lo, hi = (p, hi) if m < n else (lo, p)
    ms = [passeio(todas, prox, p, r) for _ in range(SORTEIOS)]
    return [b / a for a, b in ms if a]


def comparar(s, lado, custo, semente=1, largura=1.0):
    reais = [t for t in L.limite(s, s[0][0], custo, largura) if t["lado"] == lado]
    if len(reais) < 20:
        return dict(n=len(reais))
    media = sum(t["res"] / t["risco"] for t in reais) / len(reais)
    hs, r, out = horas(s), random.Random(semente), {}
    ini = reais[0]["desde"]
    for nome, f in (("mesma tendência", lambda z: z == lado), ("qualquer hora", lambda z: True)):
        todas = []
        for i, z, a in hs:
            if s[i][0] >= ini and f(z) and (t := L.posicao(s, i, lado, lado, s[i][1], a * largura, custo, limite=False)):
                todas.append((t["desde"], t["ate"], t["res"] / t["risco"]))
        m = sortear(todas, len(reais), r)
        out[nome] = dict(horas=len(todas), media=round(sum(t[2] for t in todas) / len(todas), 3), vence=round(sum(x < media for x in m) / len(m), 3))
    anos = {}
    for t in reais:
        g = anos.setdefault(str(time.gmtime(t["desde"] / 1000).tm_year), [0, 0, 0.0])
        g[0], g[1], g[2] = g[0] + 1, g[1] + (t["res"] > 0), round(g[2] + t["res"], 1)
    return dict(n=len(reais), acerto=round(sum(t["res"] > 0 for t in reais) / len(reais), 3), media_em_riscos=round(media, 3), liquido=round(sum(t["res"] for t in reais), 1), sorteio=out, anos=anos)


def principal():
    from pesquisa import ler_com_limite
    from rodada import ms
    saida = {}
    for i in ("XAU-USDT-SWAP", "XAUT-USDT"):
        s = okx.candles(i, ms("2022-01-01"), ms("2026-12-30") + 14 * R.H1, ler_com_limite, "1H", 0)
        saida[i] = dict(de=time.strftime("%Y-%m-%d", time.gmtime(s[0][0] / 1000)), preco=[s[0][1], s[-1][4]], **{n: comparar(s, z, L.CUSTOS["Pepperstone"]) for n, z in (("compras", 1), ("vendas", -1))})
        print("OURO", i, json.dumps(saida[i], ensure_ascii=False), flush=True)
        saida[i]["compras_por_stop"] = {str(w): comparar(s, 1, L.CUSTOS["Pepperstone"], 1, w) for w in (1.25, 1.5, 2.0)}
        print("STOP", i, json.dumps(saida[i]["compras_por_stop"], ensure_ascii=False), flush=True)
    json.dump(dict(feito=int(time.time() * 1000), ouro=saida), open(os.path.join(O.AQUI, "docs", "repique_ouro.json"), "w", encoding="utf-8"), ensure_ascii=False)


if __name__ == "__main__":
    principal()
