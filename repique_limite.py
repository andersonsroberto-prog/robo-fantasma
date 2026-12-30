"""Venda no repique com ordem limite: a ordem espera na MA28 de 1 hora, em vez de entrar a mercado depois da falha.

Escrito antes de ver qualquer resultado, em 30/12/2026:
  1. diário e 4 horas em baixa, pela mesma definição de repique.py
  2. o último candle de 1 hora fechou abaixo da MA28, e a MA28 está caindo
  3. a ordem de venda fica no valor da MA28 do último fechamento e muda de hora em hora; só conta se o preço passar dela
  4. stop a 1 ATR (14) do gráfico de 4 horas, alvo de 2 vezes o risco com ordem limite, no máximo 7 dias
  Compra é o espelho. Uma regra só, sem variação.
Na hora em que a ordem é pega, o stop conta (o preço passou por ela para chegar lá) e o alvo não (pode ter sido antes).
Régua de sempre nas 10 criptos: 2021 a 2024, conferência em 2025, 2026 guardado, 95% e 80% dos sorteios.
O ouro entra como informação, com os custos da Bybit e da Pepperstone, e com a versão a mercado ao lado para comparar.
"""
import json
import os
import time

import okx
import orbita as O
import pesquisa_nova as N
import repique as R
from motor import DIA

H1 = R.H1
# taxa da ordem limite, taxa a mercado, escorregão no stop e escorregão a mercado (fração do preço)
CUSTOS = {"Cripto, Bybit": (.0002, .00055, .0010, .0002), "Bybit ouro": (0.0, .000275, .0002, .0001),
          "Pepperstone": (.000025, .000025, .0002, .0001), "Sem custo": (0.0, 0.0, 0.0, 0.0)}


def atr4(s):
    """{hora em que o candle de 4 h fechou: ATR de 14}"""
    c, out = R.juntar(s, 4), {}
    a = [v[2] - v[3] if not i else max(v[2] - v[3], abs(v[2] - c[i - 1][4]), abs(v[3] - c[i - 1][4])) for i, v in enumerate(c)]
    for i in range(14, len(c)):
        out[c[i][0] + 4 * H1] = sum(a[i - 13:i + 1]) / 14
    return out


def posicao(s, i, x, lado, e, dist, custo, limite=True, razao=2, c=O.C):
    """Posição de `lado` aberta em e, no candle i, por uma ordem da regra de lado x."""
    tl, tm, es, em = custo
    if not limite:
        e *= 1 + lado * em
    qtd = min(c.capital * c.risco / dist, c.capital / e)
    stop, alvo, t0 = e - lado * dist, e + lado * dist * razao, s[i][0]
    entra = tl if limite else tm
    for j in range(i, len(s)):
        ts, o, h, l = s[j][:4]
        pior, melhor = (l, h) if lado > 0 else (h, l)
        dentro = limite and j == i                                      # só o lado para onde o preço ia é certo
        if j > i and (ts >= t0 + R.PRAZO or j == len(s) - 1):
            p, taxa, motivo = o * (1 - lado * em), tm, "prazo"
        elif lado * (pior - stop) <= 0 and not (dentro and lado != x):
            p, taxa, motivo = (o if j > i and lado * (o - stop) <= 0 else stop) * (1 - lado * es), tm, "stop"
        elif lado * (melhor - alvo) >= 0 and not (dentro and lado == x):
            p, taxa, motivo = alvo, tl, "alvo"
        else:
            continue
        fin = qtd * e * N.FINANC_DIA * (ts - t0) / DIA if any(custo) else 0
        gasto = qtd * (e * entra + p * taxa) + fin
        return dict(lado=lado, entrada=e, qtd=qtd, desde=t0, ate=ts, motivo=motivo, custo=gasto, res=qtd * lado * (p - e) - gasto, risco=qtd * dist)
    return None


def limite(s, inicio, custo, largura=1.0, alvo=None, lados=(1, -1)):
    """`largura`: stop em ATRs de 4 h. `alvo`: distância do alvo em ATRs; sem ele, vale 2 vezes o stop."""
    m = R.media([v[4] for v in s], 28)
    dia, h4, at = R.lado_maior(s, 24, True), R.lado_maior(s, 4, False), atr4(s)
    ops, ld, lh, a, livre = [], 0, 0, None, inicio
    for i in range(1, len(s) - 1):
        abre = s[i][0]
        ld, lh, a = dia.get(abre, ld), h4.get(abre, lh), at.get(abre, a)
        k = i - 1
        if abre < livre or ld != lh or ld not in lados or a is None or k < 28 + R.QUEDA:
            continue
        x, e = ld, m[k]
        if x * (s[k][4] - e) <= 0 or x * (m[k] - m[k - R.QUEDA]) <= 0 or x * (s[i][1] - e) <= 0:
            continue
        if x * ((s[i][2] if x < 0 else s[i][3]) - e) >= 0:                 # tem de passar da ordem, não só encostar
            continue
        t, o = (posicao(s, i, x, y, e, a * largura, custo, razao=alvo / largura if alvo else 2) for y in (x, -x))
        if t:
            t["oposto"] = o and o["res"]
            ops.append(t)
            livre = t["ate"] + H1
    return ops


def mercado(s, inicio, custo):
    """A versão de antes: vende a mercado depois da falha, com o stop no topo do repique."""
    ops, livre = [], inicio
    for i, x, topo in R.sinais(s)[0]:
        if s[i][0] < livre or i + 2 >= len(s):
            continue
        e = s[i + 1][1]
        dist = x * (e - topo)
        if dist > e * .0005 and (t := posicao(s, i + 1, x, x, e, dist, custo, limite=False)):
            ops.append(t)
            livre = t["ate"]
    return ops


def principal():
    from concurrent.futures import ThreadPoolExecutor
    from pesquisa import ler_com_limite
    from rodada import ms
    pr = [(n, ms(a), ms(b)) for n, a, b in N.PERIODOS]
    ouro = {}
    for i in ("XAU-USDT-SWAP", "XAUT-USDT"):
        s = okx.candles(i, ms("2022-01-01"), ms("2026-12-30") + 14 * H1, ler_com_limite, "1H", 0)
        ouro[i] = dict(de=time.strftime("%Y-%m-%d", time.gmtime(s[0][0] / 1000)))
        for nome, f in (("limite", limite), ("mercado", mercado)):
            for q in ("Bybit ouro", "Pepperstone", "Sem custo"):
                ops = f(s, s[0][0], CUSTOS[q])
                r = ouro[i].setdefault(nome, {})[q] = {l: R.retrato(ops, 0, 9e15, z) for l, z in (("vendas", -1), ("compras", 1))}
                print("OURO", i, nome, q, json.dumps(r), flush=True)
    with ThreadPoolExecutor(5) as ex:
        base = dict(zip(okx.MOEDAS, ex.map(lambda m: okx.candles(m, ms("2020-11-01"), pr[-1][2], ler_com_limite, "1H", 0), okx.MOEDAS)))
    saida = []
    for q in ("Cripto, Bybit", "Sem custo"):
        ops = [dict(t, moeda=m) for m, s in base.items() for t in limite(s, pr[0][1], CUSTOS[q])]
        x = dict(nome="Ordem limite na média", custos=q, capital=O.C.capital * len(base), **{n: O.medir(ops, a, b) for n, a, b in pr})
        x["aprovado"] = O.aprovado(x)
        x["vendas"], x["compras"] = ({n: R.retrato(ops, a, b, z) for n, a, b in pr} for z in (-1, 1))
        x["anos"] = {str(a): round(sum(t["res"] for t in ops if time.gmtime(t["desde"] / 1000).tm_year == a), 1) for a in range(2021, 2026)}
        saida.append(x)
        print("CRIPTO", json.dumps(x, ensure_ascii=False), flush=True)
    json.dump(dict(feito=int(time.time() * 1000), cripto=saida, ouro=ouro), open(os.path.join(O.AQUI, "docs", "repique_limite.json"), "w", encoding="utf-8"), ensure_ascii=False)


if __name__ == "__main__":
    principal()
