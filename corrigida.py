"""A regra corrigida pelos erros. Escrita em 31/12/2026, depois da autópsia (`erros.py`) e antes de rodar.

O que a autópsia de 61.650 operações mostrou, e a correção que sai de cada coisa. Só entrou lição que valeu no estudo E em 2025:
  1. Direção: somando tudo, zero. Só os rompimentos acertaram a direção (rompimento de 20 candles e fundo ou topo duplo, nos dois
     gráficos). -> só esses dois sinais.
  2. Volume: sinal com volume acima do normal rendeu mais (+0,09 no estudo, +0,04 em 2025). -> volume do candle acima da média de 20.
  3. Stop curto: a metade com stop menor rendeu pior (-0,12 e -0,07), porque a taxa pesa mais e o ruído tira da operação (31% dos
     stops foram violinada). -> stop de pelo menos 1,5 oscilação, com o alvo acompanhando em 2 vezes.
  4. Taxa: foi ela que transformou o zero em prejuízo (0,085 risco por operação). -> entrar com ordem limite no preço de fechamento
     do sinal, que paga 0,02% e não escorrega. Vale 1 candle; se o preço não voltar até ela, não entra.
Não entraram, porque mudaram de lado em 2025: estrutura do Bitcoin, lugar na faixa de 100 candles, alta das últimas 60 e financiamento
(que em 2025 só separava compra de venda).

Uma versão só. O passado aqui não prova nada, porque foi dele que saíram as lições. Serve de porteiro: se não tiver lucro nos dois
períodos com 95% e 80% de certeza (blocos de 4 semanas), nem gasta os preços guardados.
Prova final, uma vez só: 2026, preços que esta regra e estas lições nunca viram. Passa com lucro médio positivo, já com custos, 80% de
certeza por blocos de 4 semanas e pelo menos 20 operações.
Para mostrar o que cada correção faz, o passado também roda passo a passo: sem nada, + volume, + stop, + ordem limite.
"""
import json
import os
import pickle
import sys
import time

import numpy as np

import erros as E
import priceaction as P
import repique as R
import repique_limite as L

SINAIS, STOP_MIN = ("rompe", "duplo"), 1.5
PASSOS = {"como estava": (False, 1.0, False), "+ volume": (True, 1.0, False), "+ stop maior": (True, STOP_MIN, False), "+ ordem limite": (True, STOP_MIN, True)}
CORRIGIDA = "+ ordem limite"


def preencher(p, k, e, horas):
    """Compra limite em `e`: só enche se o preço passar dela, não só encostar."""
    for j in range(k, min(k + horas, p.n)):
        if p.l[j] < e:
            return j
    return None


def levar_limite(p, i, e, d, prazo, custo):
    """Como priceaction.levar, com entrada de ordem limite: taxa de limite, sem escorregar. No candle da entrada o alvo não conta."""
    tl, tm, es, em = custo
    stop, alvo, fim = e - d, e + 2 * d, i + prazo
    s, b = p.l[i:fim] <= stop, p.h[i:fim] >= alvo
    b[0] = False
    ks, kb = int(s.argmax()) if s.any() else prazo, int(b.argmax()) if b.any() else prazo
    if ks <= kb and ks < prazo:
        j = i + ks
        sai = min(p.o[j], stop) if ks else stop
        sai, taxa = sai - abs(sai) * es, tm
    elif kb < prazo:
        j, sai, taxa = i + kb, alvo, tl
    else:
        j, sai, taxa = fim, p.o[fim] - abs(p.o[fim]) * em, tm
    gasto = abs(e) * tl + abs(sai) * taxa + (abs(e) * P.FINANC_DIA * (j - i) / 24 if any(custo) else 0)
    return (sai - e - gasto) / d, j


def operar(nome, s, custo, passo=CORRIGIDA):
    """Operações de um ativo, uma por vez (os dois sinais e os dois gráficos juntos)."""
    com_volume, minimo, limite = PASSOS[passo]
    cand = []
    for graf, (horas, prazo, _) in P.GRAFICOS.items():
        c = R.juntar(s, horas)
        if len(c) < 120:
            continue
        vm = E.juntar_volume(s, horas)
        vol = np.array([vm.get(x[0], 0.0) for x in c])
        for lado in (1, -1):
            p, v = P.Serie(s, lado), P.Leitura(c, lado)
            onde = np.searchsorted(p.t, v.t + horas * R.H1)
            figs = P.figuras(v)
            for regra in SINAIS:
                for i, _, stop, _ in figs[regra]:
                    k, A = int(onde[i]), v.a[i]
                    if i < 100 or k >= p.n or p.t[k] != v.t[i] + horas * R.H1:
                        continue
                    if com_volume and vol[i] < vol[i - 19:i + 1].mean():
                        continue
                    j, e = (preencher(p, k, v.c[i], horas), v.c[i]) if limite else (k, p.o[k])
                    if j is None or j + prazo >= p.n:
                        continue
                    d = max(e - stop, minimo * A)
                    if d > 4 * A:
                        continue
                    r, sai = levar_limite(p, j, e, d, prazo, custo) if limite else P.levar(p, j, e, d, prazo, custo)
                    cand.append(dict(ativo=nome, regra=regra, graf=graf, lado=lado, t=int(p.t[j]), sinal=int(p.t[k]), ate=int(p.t[sai]), r=float(r)))
    return E.sem_sobrepor(cand)


def resumo(ops, periodos):
    z = E.julgar(ops, "r", periodos, 28, 1)
    z["sinais"] = {f"{n}, {g}": E.linha([t["r"] for t in ops if t["regra"] == n and t["graf"] == g]) for n in SINAIS for g in P.GRAFICOS}
    z["lados"] = {n: E.linha([t["r"] for t in ops if t["lado"] == l]) for n, l in (("compras", 1), ("vendas", -1))}
    z["anos"] = {a: E.linha([t["r"] for t in ops if E.ANO_DE(t["t"]) == a]) for a in range(2021, 2027)}
    return z


def ler_base(de, ate, arquivo):
    if os.path.exists(arquivo):
        with open(arquivo, "rb") as f:
            return pickle.load(f)
    from concurrent.futures import ThreadPoolExecutor
    import okx
    from cacador_teste import MAIS
    from pesquisa import ler_com_limite
    moedas = okx.MOEDAS + MAIS
    with ThreadPoolExecutor(6) as ex:
        base = dict(zip(moedas, ex.map(lambda m: okx.candles(m, de, ate, ler_com_limite, "1H", 0, True), moedas)))
    os.makedirs(os.path.dirname(arquivo), exist_ok=True)
    with open(arquivo, "wb") as f:
        pickle.dump(base, f)
    return base


def principal():
    from concurrent.futures import ProcessPoolExecutor
    import financiamento as F
    custo, arq = L.CUSTOS["Cripto, Bybit"], os.path.join(P.AQUI, "docs", "corrigida.json")
    pr = [("estudo", F.ms(2021), F.ms(2025)), ("conferencia", F.ms(2025), F.ms(2026))]
    base = {m: s for m, s in ler_base(F.ms(2020, 11), F.ms(2026), "historico/base-cripto.pkl").items() if len(s) > 24 * 200}
    print(len(base), "moedas", flush=True)
    out = dict(feito=int(time.time() * 1000), passos={})
    with ProcessPoolExecutor() as ex:
        for passo in PASSOS:
            ops = [t for x in ex.map(operar, base, base.values(), [custo] * len(base), [passo] * len(base)) for t in x if t["t"] >= pr[0][1]]
            z = out["passos"][passo] = resumo(ops, pr)
            print("PASSO", f"{passo:16}", z["veredito"], {k: z[k] for k in ("estudo", "conferencia", "juntos")}, flush=True)
            print("     ", {k: z[k] for k in ("sinais", "lados", "anos")}, flush=True)
    z = out["passos"][CORRIGIDA]
    if z["veredito"] == "reprovada":
        print("PORTEIRO: não passou no passado; 2026 continua guardado", flush=True)
    else:
        nova = ler_base(F.ms(2025, 6), F.ms(2026, 12) + 30 * P.DIA, "historico/base-cripto-2026.pkl")
        ops = [t for m, s in nova.items() for t in operar(m, s, custo) if t["t"] >= F.ms(2026)]
        r = E.linha([t["r"] for t in ops])
        r["certeza"] = round(E.certeza([t["r"] for t in ops], [t["t"] for t in ops], 28), 4)
        r["passou"] = r["n"] >= 20 and r["media"] > 0 and r["certeza"] >= .80
        r["lados"] = {n: E.linha([t["r"] for t in ops if t["lado"] == l]) for n, l in (("compras", 1), ("vendas", -1))}
        out["final"] = r
        print("PROVA FINAL 2026", r, flush=True)
    with open(arq, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)


if __name__ == "__main__":
    principal()
