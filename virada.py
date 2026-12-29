"""Virada do estocástico com IFR, e a gestão "metade no alvo, stop no empate".

Inspirada no que José Mograbi conta em entrevistas públicas: gráfico semanal, estocástico e IFR, vender parte
no alvo e levar o resto, e subir o stop para a entrada depois do primeiro nível de ganho. Ele não publicou os
parâmetros, então estes são os mais comuns, escolhidos antes de ver qualquer resultado e sem ajuste:
  - estocástico lento de 8 com média de 3, IFR de 14
  - compra: o estocástico estava abaixo de 20 e virou para cima junto com o IFR. Venda: o espelho, acima de 80
  - entra no candle seguinte, só se ele romper a máxima (ou a mínima) do candle da virada; stop do outro lado
  - sai na virada contrária
Quatro candidatas: semanal e diário, cada um com duas gestões:
  - simples: posição inteira até a virada contrária ou o stop
  - parcial: com 1 vez o risco de ganho, stop na entrada; com 2 vezes, vende metade; o resto vai até a virada contrária
Régua das regras lentas: estudo de 2021 a 2024, conferência em 2025, 2026 guardado, lucro nos dois períodos.
Aqui o estudo exige 99% dos sorteios, e não 95%: em 600 mundos inventados, de sorte pura, esta regra passava
de 95% em 7% a 21% das vezes, porque ganha pouco e perde muito em horas diferentes. Com 99%, passa em 3% a 8%.
"""
import json
import os
import time

import okx
import orbita as O
import pesquisa_nova as N
from motor import DIA


def semanas(d):
    g = {}
    for v in d:
        g.setdefault(v[0] - (v[0] // DIA - 4) % 7 * DIA, []).append(v)            # semana de segunda a domingo, UTC
    return [[t, x[0][1], max(v[2] for v in x), min(v[3] for v in x), x[-1][4]] for t, x in sorted(g.items()) if len(x) == 7]


def ifr(f, n=14):
    out, s, q = [None] * len(f), 0.0, 0.0
    for i in range(1, len(f)):
        a, b = max(0.0, f[i] - f[i - 1]), max(0.0, f[i - 1] - f[i])
        if i <= n:
            s, q = s + a / n, q + b / n
        else:
            s, q = (s * (n - 1) + a) / n, (q * (n - 1) + b) / n
        if i >= n:
            out[i] = 100 * s / (s + q) if s + q else 50.0
    return out


def estocastico(d, n=8, m=3):
    rap = [None if i < n - 1 else 100 * (d[i][4] - (lo := min(v[3] for v in d[i - n + 1:i + 1]))) / (max(v[2] for v in d[i - n + 1:i + 1]) - lo or 1) for i in range(len(d))]
    return [None if i < n + m - 2 else sum(rap[i - m + 1:i + 1]) / m for i in range(len(d))]


def viradas(d):
    k, r = estocastico(d), ifr([v[4] for v in d])
    out = []
    for i in range(len(d)):
        s = 0
        if i and k[i - 1] is not None and r[i - 1] is not None:
            if k[i - 1] < 20 and k[i] > k[i - 1] and r[i] > r[i - 1]:
                s = 1
            elif k[i - 1] > 80 and k[i] < k[i - 1] and r[i] < r[i - 1]:
                s = -1
        out.append(s)
    return out


def levar(base, i, lado, e0, dist, t_fim, parcial, c=O.C):
    """Entra no preço e0 dentro do candle i e confere stop e alvo a partir do candle seguinte."""
    e = e0 * (1 + lado * c.escorregao)
    qtd = min(c.capital * c.risco / dist, c.capital / e)
    stop, resta, res, custo, fin, t0 = e - lado * dist, qtd, 0.0, qtd * e * c.taxa, 0.0, base[i][0]

    def vende(q, x, ts):
        nonlocal resta, res, custo, fin
        res += q * lado * (x - e)
        custo += q * x * c.taxa
        fin += q * e * N.FINANC_DIA * (ts - t0) / DIA
        resta -= q
    j = i
    for j in range(i + 1, len(base)):
        ts, o, h, l = base[j][:4]
        pior, melhor = (l, h) if lado > 0 else (h, l)
        if ts >= t_fim or j == len(base) - 1:
            vende(resta, o * (1 - lado * c.escorregao), ts)
        elif lado * (pior - stop) <= 0:                                              # na dúvida, o stop vem antes do alvo
            vende(resta, (o if lado * (o - stop) <= 0 else stop) * (1 - lado * c.escorregao_stop), ts)
        elif parcial:
            if lado * (melhor - e) >= 2 * dist and resta == qtd:
                vende(qtd / 2, e + lado * 2 * dist, ts)
            if lado * (melhor - e) >= dist:
                stop = e
        if resta <= 1e-12:
            break
    return dict(lado=lado, entrada=e, qtd=qtd, desde=t0, ate=base[j][0], custo=custo + fin, res=res - custo - fin) if resta <= 1e-12 else None


def operar(d, base, passo, inicio, parcial, c=O.C):
    sin, tempos = viradas(d), [v[0] for v in base]
    onde = {t: k for k, t in enumerate(tempos)}
    ops, livre = [], inicio
    for i, s in enumerate(sin):
        abre = d[i][0] + passo
        if not s or abre < livre or abre not in onde:
            continue
        gat, dist = (d[i][2] if s > 0 else d[i][3]), d[i][2] - d[i][3]
        if dist < c.stop_min * d[i][4] or 2 * c.taxa * d[i][4] > c.custo_max * dist:
            continue
        j = onde[abre]
        while j < len(base) and base[j][0] < abre + passo and s * ((base[j][2] if s > 0 else base[j][3]) - gat) < 0:
            j += 1
        if j >= len(base) - 1 or base[j][0] >= abre + passo:
            continue                                                                 # não rompeu na semana (ou no dia) seguinte
        e0 = s * max(s * base[j][1], s * gat)
        fim = next((d[k][0] + passo for k in range(i + 1, len(d)) if sin[k] == -s), base[-1][0])
        fim = max(fim, base[j][0] + N.H4)
        t, o = (levar(base, j, x, e0, dist, fim, parcial, c) for x in (s, -s))
        if t:
            t["oposto"] = o and o["res"]
            ops.append(t)
            livre = t["ate"]
    return ops


VENCE = .99
CANDIDATAS = [(f"{n}, {'metade no alvo e stop no empate' if p else 'gestão simples'}", g, p) for n, g in (("Semanal", 7), ("Diário", 1)) for p in (False, True)]


def pesquisar(base, periodos):
    ds, out = {m: N.diario(s) for m, s in base.items()}, []
    for nome, g, p in CANDIDATAS:
        ops = [dict(t, moeda=m) for m, d in ds.items() for t in operar(semanas(d) if g == 7 else d, base[m], g * DIA, periodos[0][1], p)]
        x = dict(nome=nome, moedas=len(base), capital=O.C.capital * len(base), **{n: O.medir(ops, a, b) for n, a, b in periodos})
        x["aprovado"] = O.aprovado(x) and x["estudo"]["vence"] >= VENCE
        x["lados"] = {n: {z: round(sum(t["res"] for t in ops if t["lado"] == v and a <= t["desde"] < b), 1) for z, v in (("compras", 1), ("vendas", -1))} for n, a, b in periodos}
        out.append(x)
        print(f"{nome:44}", json.dumps({n: x[n] for n, *_ in periodos}, ensure_ascii=False), x["lados"], "APROVADA" if x["aprovado"] else "", flush=True)
    return out


def principal():
    from concurrent.futures import ThreadPoolExecutor
    from pesquisa import ler_com_limite
    from rodada import ms
    pr = [(n, ms(a), ms(b)) for n, a, b in N.PERIODOS]
    with ThreadPoolExecutor(5) as ex:
        base = dict(zip(okx.MOEDAS, ex.map(lambda m: okx.candles(m, ms("2020-08-01"), pr[-1][2], ler_com_limite, "4H", 0, True), okx.MOEDAS)))
    for m, s in base.items():
        print(m, len(s), time.strftime("%Y-%m-%d", time.gmtime(s[0][0] / 1000)), flush=True)
    r = pesquisar(base, pr)
    json.dump(dict(feito=int(time.time() * 1000), candidatas=r), open(os.path.join(O.AQUI, "docs", "virada.json"), "w", encoding="utf-8"), ensure_ascii=False)


if __name__ == "__main__":
    principal()
