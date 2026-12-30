"""O Kronos sabe QUANTO o preço vai balançar? Escrito em 30/12/2026, antes de olhar as previsões por esse ângulo.

A direção dele já foi reprovada. Aqui a pergunta é só o tamanho do movimento, que serve para o stop e para o
tamanho da posição. Já se sabia que a faixa dele é estreita demais (31% a 45% em vez de 80%); por isso toda
medida passa pelo mesmo ajuste de escala, refeito a cada semana só com o que já aconteceu.

Dados: as 16.390 previsões guardadas do teste de 29/12 (10 moedas, uma por dia, 24 horas, 3 dias e 7 dias).
Alvo: a agitação que de fato aconteceu no prazo, medida nos candles de 1 hora (raiz da média dos movimentos ao quadrado).
Medidas:
  ATR       o ATR (14) de 4 horas, dividido pelo preço: é o que os robôs usam hoje
  Kronos    a largura da faixa de 10% a 90% dos 200 futuros
  Memória   a agitação das últimas 24 horas, dos últimos 7 e dos últimos 28 dias: conta simples, sem IA
Erro: diferença ao quadrado entre o logaritmo previsto e o real. Menor é melhor.

Três perguntas, por prazo:
  1. O Kronos erra menos que o ATR?                          (a promessa: se não ganhar do ATR, não entra)
  2. Memória com Kronos erra menos que só a Memória?         (ele acrescenta algo que uma conta simples não dá?)
  3. A Memória erra menos que o ATR?                         (dá para melhorar sem IA nenhuma?)
Passa a pergunta com certeza de 95% no estudo (10/2024 a 06/2025) e de 80% na conferência (07 a 12/2025).
A certeza vem de reamostrar blocos de 14 dias, com todas as moedas do mesmo dia juntas.
Os 90 primeiros dias só servem para o primeiro ajuste. 2026 segue guardado.
O Kronos entra se passar na 1 e na 2 no mesmo prazo. O que passar ainda precisa provar, em outro teste, que melhora o
resultado dos robôs: prever melhor a agitação não é o mesmo que ganhar mais.

Segunda medida, escrita depois de ver a primeira perder em 24 horas e em 3 dias (30/12/2026):
  Kronos no caminho   o balanço candle a candle dentro de 50 futuros novos (`kronos_agitacao.py`), em vez da distância
                      entre os finais. É a comparação mais parecida com o alvo, então é a chance mais justa para ele.
Mesma régua. Como é uma segunda tentativa nos mesmos dados, se passar ainda precisa confirmar em 2026.
Preço previsto abaixo de 1% do atual (acontece em 7 dias, até negativo) conta como 1%.
"""
import glob
import json
import os
import sys
import time

import numpy as np

import okx
import repique_limite as L
from kronos_teste import P10, P90, T
from motor import DIA

H1 = 3600 * 1000
AQUI = os.path.dirname(os.path.abspath(__file__))
PRAZOS = {"24 horas": 1, "3 dias": 3, "7 dias": 7}
PERIODOS = [("estudo", "2024-10-01", "2025-07-01"), ("conferencia", "2025-07-01", "2026-01-01")]
TENTATIVAS = {"faixa": "kronos", "caminho": "kc"}
MEDIDAS = {"ATR": ["atr"], "Kronos": ["kronos"], "Memória": ["m1", "m7", "m28"], "Memória + Kronos": ["m1", "m7", "m28", "kronos"]}
PERGUNTAS = [("Kronos ganha do ATR", "Kronos", "ATR"), ("Kronos acrescenta à Memória", "Memória + Kronos", "Memória"), ("Memória ganha do ATR", "Memória", "ATR")]
AQUECE, REFAZ, BLOCO, MINIMO = 90, 7, 14, 1e-5


def linhas(s, prev, dias, caminho=None):
    """Uma linha por previsão de uma moeda: dia, medidas conhecidas naquela hora e a agitação que veio depois."""
    t = np.array([v[0] for v in s])
    f = np.array([v[4] for v in s])
    assert (np.diff(t) == H1).all(), "falta candle de 1 hora"
    q = np.concatenate([[0, 0], np.cumsum(np.diff(np.log(f)) ** 2)])       # q[i]: soma dos quadrados até o candle i-1
    agito = lambda i, j: max(float((q[j] - q[i]) / (j - i)) ** .5, MINIMO)      # candles i a j-1, já fechados na abertura do j
    at, out = L.atr4(s), []
    for x in prev:
        i = int((x[T] - t[0]) // H1)                                       # candle que abre na hora da previsão
        if i - 28 * 24 < 1 or i + dias * 24 > len(s) or x[T] not in at:
            continue
        if caminho is not None and x[T] not in caminho:
            continue
        faixa = np.log1p(x[P90]) - np.log1p(max(x[P10], -.99))
        out.append(dict(t=x[T], real=np.log(agito(i, i + dias * 24)), atr=np.log(at[x[T]] / f[i - 1]), kronos=np.log(max(faixa, MINIMO)), **({"kc": np.log(max(caminho[x[T]], MINIMO))} if caminho else {}),
                        **{f"m{d}": np.log(agito(i - d * 24, i)) for d in (1, 7, 28)}))
    return out


def prever(por, medidas, dias):
    """{(moeda, dia): previsão}. Um ajuste só para todas as moedas, com um nível para cada uma, refeito por semana."""
    moedas = sorted(por)
    X = np.array([[float(m == k) for k in moedas] + [x[c] for c in medidas] for m in moedas for x in por[m]])
    y = np.array([x["real"] for m in moedas for x in por[m]])
    t = np.array([x["t"] for m in moedas for x in por[m]])
    saida, ini = np.full(len(y), np.nan), t.min() + AQUECE * DIA
    for a in range(int(ini), int(t.max()) + 1, REFAZ * DIA):
        sabe, agora = t + dias * DIA <= a, (t >= a) & (t < a + REFAZ * DIA)     # só entra no ajuste o que já terminou
        if agora.any():
            saida[agora] = X[agora] @ np.linalg.lstsq(X[sabe], y[sabe], rcond=None)[0]
    return t, y, saida


def certeza(d, g, vezes=4000):
    """Chance de a média de d ser positiva, reamostrando blocos de dias seguidos."""
    n = len(d)
    k = -(-n // BLOCO)
    i = (g.integers(0, n, (vezes, k, 1)) + np.arange(BLOCO)).reshape(vezes, -1)[:, :n] % n
    return float((d[i].mean(1) > 0).mean())


def avaliar(por, dias, periodos, semente=1, coluna="kronos"):
    """por: {moeda: linhas}; `coluna`: qual medida do Kronos está em prova."""
    g, erros, r = np.random.default_rng(semente), {}, dict(erro={}, perguntas={})
    for nome, medidas in MEDIDAS.items():
        t, y, p = prever(por, [coluna if c == "kronos" else c for c in medidas], dias)
        erros[nome] = (y - p) ** 2
        r["erro"][nome] = {n: round(float(erros[nome][(t >= a) & (t < b)].mean()), 5) for n, a, b in periodos}
    for titulo, novo, velho in PERGUNTAS:
        x = {}
        for n, a, b in periodos:
            ds = np.unique(t[(t >= a) & (t < b)])
            d = np.array([(erros[velho] - erros[novo])[t == k].mean() for k in ds])
            x[n] = dict(certeza=round(certeza(d, g), 3), melhora=round(float(1 - r["erro"][novo][n] / r["erro"][velho][n]), 4), dias=len(ds))
        x["passou"] = x["estudo"]["certeza"] >= .95 and x["conferencia"]["certeza"] >= .8
        r["perguntas"][titulo] = x
    r["kronos_entra"] = all(r["perguntas"][p[0]]["passou"] for p in PERGUNTAS[:2])
    r["ligacao"] = {c: round(float(np.mean([np.corrcoef([x[c] for x in v], [x["real"] for x in v])[0, 1] for v in por.values()])), 3) for c in ("atr", coluna, "m1", "m7", "m28")}
    return r


def principal(pasta):
    from pesquisa import ler_com_limite
    from rodada import ms
    pr = [(n, ms(a), ms(b)) for n, a, b in PERIODOS]
    lidos = [json.load(open(f)) for f in glob.glob(os.path.join(pasta, "**", "*.json"), recursive=True)]
    prev = {d["moeda"]: d["visoes"] for d in lidos if "visoes" in d}
    cam = {d["moeda"]: d["caminho"] for d in lidos if "caminho" in d}
    assert sorted(prev) == sorted(cam) == sorted(okx.MOEDAS), "faltam moedas"
    base = {m: okx.candles(m, ms("2024-05-20"), pr[-1][2], ler_com_limite, "1H", 0, True) for m in okx.MOEDAS}
    out = {}
    for z, dias in PRAZOS.items():
        por = {m: linhas(base[m], prev[m][z], dias, {int(a): b for a, b in cam[m][z]}) for m in okx.MOEDAS}
        out[z] = dict(n=sum(map(len, por.values())), abaixo_de_1=sum(x[P10] <= -.99 for m in prev for x in prev[m][z]))
        print(z, out[z])
        for nome, coluna in TENTATIVAS.items():
            r = out[z][nome] = avaliar(por, dias, pr, 1, coluna)
            print("  Kronos pela medida:", nome, "| ligação com o que aconteceu:", r["ligacao"])
            print("   erro", json.dumps(r["erro"], ensure_ascii=False))
            for t, x in r["perguntas"].items():
                print(f"   {t:28}", json.dumps(x), "PASSOU" if x["passou"] else "")
            print("   KRONOS ENTRA" if r["kronos_entra"] else "   Kronos não entra", flush=True)
    json.dump(dict(feito=int(time.time() * 1000), moedas=len(prev), prazos=out), open(os.path.join(AQUI, "docs", "agitacao.json"), "w", encoding="utf-8"), ensure_ascii=False)


if __name__ == "__main__":
    principal(sys.argv[1])
