"""Quanto do ganho do Caçador sobra quando a entrada usa um preço que existia na hora em que o robô viu o sinal?

Pergunta que veio de uma análise que o Anderson mandou em 31/12/2026. Escrito antes de ver o resultado.
O robô calcula a entrada na abertura do candle seguinte ao sinal, mas o GitHub só acorda depois: nas 17 primeiras horas ao vivo, o atraso
ficou entre 3 e 57 minutos, com 19 no meio. Aqui cada entrada do Caçador de 2021 a 2025, em 20 criptos, é refeita com o preço real de
1 minuto da OKX a 5, 10, 20, 30, 45 e 60 minutos da abertura.
  - a mesma distância de stop, contada do preço que daria para pagar, e o alvo de 2 vezes ela. É a versão que vale.
  - ao lado, só para informar: stop e alvo parados no lugar do desenho original.
  - o resto da hora da entrada usa os candles de 1 minuto; dali em diante, os de 1 hora, como no teste original. Custos iguais.
  - atraso zero tem de dar o mesmo resultado do teste original: é a conferência do programa.
A carteira é a do robô ao vivo (`carteira.py`): nota 9 ou 10, uma por ativo, no máximo 5 ao mesmo tempo.
Isto mede a execução. Não aprova nem reprova a regra, e nenhum atraso é escolhido por ter ido melhor: o que vale é o de 20 minutos.
O atraso médio em todas as entradas (mais de 3 mil) diz o custo com mais precisão do que as 290 da carteira.
"""
import json
import os
import pickle
import time

import numpy as np

import cacador as C
import carteira as K
import erros as E
import ouro as U
import repique_limite as L

H1, MIN = C.H1, 60 * 1000
ATRASOS = (0, 5, 10, 20, 30, 45, 60)


def refazer(s, k, um, t, atraso, custo, fixo=False):
    """A operação `t`, que entrou na abertura do candle k, feita `atraso` minutos depois. None se o preço não existe ou já passou do stop ou do alvo."""
    if atraso >= 60:
        s2, i = s, k + 1
        if k + 1 >= len(s):
            return None
    else:
        r = [m for m in um if m[0] >= s[k][0] + atraso * MIN]
        if not r or r[0][0] != s[k][0] + atraso * MIN:
            return None
        s2, i = [[r[0][0], r[0][1], max(m[2] for m in r), min(m[3] for m in r), r[-1][4]]] + s[k + 1:k + 200], 0
    x, e, d, razao = t["lado"], s2[i][1], t["risco"] / t["qtd"], 2
    if fixo:
        pago = e * (1 + x * custo[3])
        stop, alvo = t["entrada"] - x * d, t["entrada"] + 2 * x * d
        d = x * (pago - stop)
        if d <= 0 or x * (alvo - pago) <= 0:
            return None
        razao = x * (alvo - pago) / d
    return L.posicao(s2, i, x, x, e, d, custo, limite=False, razao=razao)


def linha(ops, chave):
    v = [t[chave] for t in ops if t.get(chave) is not None]
    if not v:
        return dict(n=0)
    return dict(n=len(v), ganhas=sum(x > 0 for x in v), media=round(float(np.mean(v)), 4), soma=round(float(sum(v)), 2), certeza=round(E.certeza(v, [t["desde"] for t in ops if t.get(chave) is not None], 28), 3))


def minutos(moeda, hora, ler):
    import okx
    for _ in range(3):
        try:
            v = ler("/api/v5/market/history-candles", instId=okx.contrato(moeda), bar="1m", after=hora + H1, limit=100)
            return sorted([int(x[0])] + [float(y) for y in x[1:5]] for x in v if hora <= int(x[0]) < hora + H1)
        except Exception as e:
            erro = e
    print("sem minutos:", moeda, hora, erro, flush=True)
    return []


def conta(ops, periodos):
    out = {}
    for nome, a, b in periodos:
        x = [t for t in ops if a <= t["desde"] < b]
        out[nome] = {str(q): dict(vale=linha(x, f"r{q}"), fixo=linha(x, f"f{q}")) for q in ATRASOS}
    return out


def principal():
    from concurrent.futures import ThreadPoolExecutor
    from corrigida import ler_base
    from financiamento import ms
    from pesquisa import ler_com_limite
    custo = L.CUSTOS["Cripto, Bybit"]
    base = {m: s for m, s in ler_base(ms(2020, 11), ms(2026), "historico/base-cripto.pkl").items() if len(s) > 24 * 200}
    ops = [dict(t, ativo=m, ate=U.saiu(t)) for m, s in base.items() for t in C.entradas(s, custo)]
    ops = [t for t in ops if ms(2021) <= t["desde"] and t["ate"] < ms(2026)]
    guarda = "historico/minutos.pkl"
    um = pickle.load(open(guarda, "rb")) if os.path.exists(guarda) else {}
    falta = [(t["ativo"], t["desde"]) for t in ops if (t["ativo"], t["desde"]) not in um]
    print(len(ops), "entradas,", len(falta), "horas de 1 minuto para ler", flush=True)
    with ThreadPoolExecutor(6) as ex:
        for k, v in zip(falta, ex.map(lambda k: minutos(*k, ler_com_limite), falta)):
            um[k] = v
    pickle.dump(um, open(guarda, "wb"))
    onde = {m: {v[0]: i for i, v in enumerate(s)} for m, s in base.items()}
    pior = 0
    for t in ops:
        s, k, m = base[t["ativo"]], onde[t["ativo"]][t["desde"]], um[(t["ativo"], t["desde"])]
        t["r"] = t["res"] / t["risco"]
        for q in ATRASOS:
            for fixo, letra in ((False, "r"), (True, "f")):
                o = refazer(s, k, m, t, q, custo, fixo)
                t[f"{letra}{q}"] = o and o["res"] / o["risco"]
        if t["r0"] is not None:
            pior += abs(t["r0"] - t["r"]) > .01
        t["cheia"] = all(t[f"r{q}"] is not None for q in ATRASOS)
    cheias = [t for t in ops if t["cheia"]]
    print("com todos os minutos:", len(cheias), "| atraso zero diferente do original:", pior, flush=True)
    pr = [("estudo", ms(2021), ms(2025)), ("conferencia", ms(2025), ms(2026))]
    dentro, fora = K.escolher(ops, lambda t: t["nota"] >= C.PERFEITA)
    sem_teto, _ = K.escolher(ops, lambda t: t["nota"] >= C.PERFEITA, 99)
    out = dict(feito=int(time.time() * 1000), atrasos=ATRASOS, entradas=len(ops), completas=len(cheias), diferentes=pior,
               original={n: dict(teto=linha([t for t in dentro if a <= t["desde"] < b], "r"), sem_teto=linha([t for t in sem_teto if a <= t["desde"] < b], "r"), recusadas=linha([t for t in fora if a <= t["desde"] < b], "r")) for n, a, b in pr},
               carteira=conta([t for t in dentro if t["cheia"]], pr + [("tudo", ms(2021), ms(2026))]), todas=conta(cheias, pr + [("tudo", ms(2021), ms(2026))]))
    # o que o atraso custa, operação por operação, em todas as entradas
    out["custo_atraso"] = {str(q): dict(media=round(float(np.mean([t[f"r{q}"] - t["r0"] for t in cheias])), 4), erro=round(float(np.std([t[f"r{q}"] - t["r0"] for t in cheias]) / len(cheias) ** .5), 4)) for q in ATRASOS}
    print("ORIGINAL", json.dumps(out["original"]), flush=True)
    for nome in ("carteira", "todas"):
        for p, v in out[nome].items():
            for q, z in v.items():
                print(nome.upper(), p, q, "min | vale", z["vale"], "| fixo", z["fixo"], flush=True)
    print("CUSTO DO ATRASO", out["custo_atraso"], flush=True)
    with open(os.path.join(E.P.AQUI, "docs", "atraso.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)


if __name__ == "__main__":
    principal()
