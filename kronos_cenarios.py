"""Os cenários ajudam o Caçador a escolher? Escrito em 30/12/2026, antes de ver qualquer resultado.

Entradas: todas as do Caçador (qualquer nota) nas mesmas 20 criptos, de 07/2024 a 12/2025. O Kronos foi treinado com dados até
06/2024, por isso não começa antes. 2026 continua guardado.
Para cada entrada, 300 futuros do Kronos e 300 do replay (cenarios.py), só com o que já tinha fechado no sinal.
Regra: o analista aprova a entrada quando a nota dele fica acima da mediana do estudo.
Pergunta: as aprovadas rendem mais que as recusadas? `certeza` é a parte dos sorteios de semanas inteiras em que a diferença é positiva.
Um analista entra na nota do Caçador se tiver certeza de 95% no estudo (07/2024 a 06/2025) e de 80% na conferência (07 a 12/2025)
e se as notas 9 e 10 que ele aprova derem lucro nos dois períodos. São 2 analistas e uma regra só para cada um.
"""
import glob
import json
import os
import random
import sys
import time

from motor import DIA

AQUI = os.path.dirname(os.path.abspath(__file__))
PERIODOS = [("estudo", "2024-07-01", "2025-07-01"), ("conferencia", "2025-07-01", "2026-01-01")]
GRUPOS = [["BTC", "DOGE", "AVAX", "ATOM", "AAVE"], ["ETH", "ADA", "BCH", "ETC", "XLM"], ["SOL", "LINK", "DOT", "TRX", "ALGO"], ["XRP", "LTC", "UNI", "FIL", "CRV"]]
ANALISTAS = ("kronos", "replay")


def prever(grupo, saida):
    import numpy as np
    import cacador as C
    import cenarios as S
    import kronos_motor as K
    import okx
    import repique_limite as L
    from pesquisa import ler_com_limite
    from rodada import ms
    a, b = ms(PERIODOS[0][1]), ms(PERIODOS[-1][2])
    modelo, tok = K.carregar()
    linhas, conferido = [], False
    for m in GRUPOS[int(grupo)]:
        s = okx.candles(m, a - 95 * DIA, b, ler_com_limite, "1H", 0, True)
        onde = {v[0]: i for i, v in enumerate(s)}
        custo, t0 = L.CUSTOS["Cripto, Bybit"], time.time()
        for t in C.entradas(s, custo):
            if not a <= t["sinal"] < b - 7 * DIA:
                continue
            i = onde[t["sinal"]]
            e = S.contexto(s, i)
            if not e:
                continue
            if not conferido:
                dif = K.conferir(modelo, tok, *e)
                print("diferença para o programa original:", dif, flush=True)
                assert dif < 1e-3, "o amostrador rápido não repetiu o Kronos original"
                conferido = True
            preco, dist, sem = s[i][4], t["risco"] / t["qtd"], t["sinal"] // H1 % 10 ** 8
            k = S.desfecho(K.futuros(modelo, tok, *e, S.FUTUROS, sem)[:, :, :4], preco, t["lado"], dist)
            r = S.desfecho(S.replay(e[0], S.FUTUROS, np.random.default_rng(sem)), preco, t["lado"], dist)
            linhas.append(dict(moeda=m, sinal=t["sinal"], lado=t["lado"], nota=t["nota"], r=round(t["res"] / t["risco"], 4), motivo=t["motivo"], kronos=k, replay=r))
        n = [x for x in linhas if x["moeda"] == m]
        print(m, len(n), "entradas em", round((time.time() - t0) / 60, 1), "min", n[-1:] and n[-1], flush=True)
    json.dump(linhas, open(saida, "w"))


H1 = 3600 * 1000


def media(x):
    return sum(x) / len(x) if x else None


def certeza(l, corte, quem, sorteios=4000):
    """Parte dos sorteios de semanas inteiras em que as aprovadas rendem mais que as recusadas."""
    sem = {}
    for x in l:
        s = sem.setdefault(x["sinal"] // (7 * DIA), [0.0, 0, 0.0, 0])
        k = 0 if x[quem][2] > corte else 2
        s[k] += x["r"]
        s[k + 1] += 1
    v, g, n = list(sem.values()), random.Random(5), 0
    for _ in range(sorteios):
        y = [sum(c) for c in zip(*g.choices(v, k=len(v)))]
        n += bool(y[1] and y[3]) and y[0] / y[1] > y[2] / y[3]
    return round(n / sorteios, 3)


def resumo(l):
    n = len(l)
    return dict(n=n, acerto=round(sum(x["r"] > 0 for x in l) / n, 3), media=round(media([x["r"] for x in l]), 3), soma=round(sum(x["r"] for x in l), 1)) if n else dict(n=0)


def avaliar(linhas, periodos):
    pr = {n: [x for x in linhas if a <= x["sinal"] < b] for n, a, b in periodos}
    out = dict(todas={n: resumo(l) for n, l in pr.items()})
    for q in ANALISTAS:
        o = sorted(x[q][2] for x in pr["estudo"])
        corte = o[len(o) // 2]
        z = out[q] = dict(corte=corte)
        for n, l in pr.items():
            boas = [x for x in l if x["nota"] >= 9]
            fim = [x for x in l if x["motivo"] in ("alvo", "stop")]
            dito = [x[q][0] / (x[q][0] + x[q][1]) for x in fim if x[q][0] + x[q][1]]
            z[n] = dict(aprovadas=resumo([x for x in l if x[q][2] > corte]), recusadas=resumo([x for x in l if x[q][2] <= corte]), certeza=certeza(l, corte, q),
                        perfeitas_aprovadas=resumo([x for x in boas if x[q][2] > corte]), perfeitas_recusadas=resumo([x for x in boas if x[q][2] <= corte]),
                        chance_dita=round(media(dito), 3), chance_real=round(media([x["motivo"] == "alvo" for x in fim]), 3))
        e, c = z["estudo"], z["conferencia"]
        z["aprovado"] = e["certeza"] >= .95 and c["certeza"] >= .80 and all(v["perfeitas_aprovadas"].get("soma", 0) > 0 for v in (e, c))
    return out


def principal(pasta):
    from rodada import ms
    linhas = [x for f in glob.glob(os.path.join(pasta, "**", "*.json"), recursive=True) for x in json.load(open(f))]
    r = avaliar(linhas, [(n, ms(a), ms(b)) for n, a, b in PERIODOS])
    print("CENARIOS todas", json.dumps(r["todas"]))
    for q in ANALISTAS:
        print("CENARIOS", q, "corte", r[q]["corte"], "aprovado", r[q]["aprovado"])
        for n in ("estudo", "conferencia"):
            print("CENARIOS  ", n, json.dumps(r[q][n]))
    json.dump(dict(feito=int(time.time() * 1000), entradas=len(linhas), resultado=r), open(os.path.join(AQUI, "docs", "cenarios.json"), "w"))


if __name__ == "__main__":
    prever(*sys.argv[2:]) if sys.argv[1] == "prever" else principal(sys.argv[2])
