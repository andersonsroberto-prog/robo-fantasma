"""Outros mercados: as regras que chegaram mais perto nas criptos valem em índices, matérias-primas e moedas?

Pedido do Anderson em 30/12/2026. Escrito antes de ver qualquer resultado. São preços que estas regras nunca viram, então
nada aqui foi ajustado: as regras vêm prontas das criptos, e uma vem de artigo.
  rompimento   as três figuras de rompimento do `priceaction.py` (20 candles, reteste, fundo e topo duplo), alvo de 2 vezes
               o risco. É a confirmação da pista de 30/12: rompimento ganha de entrar em outra hora da mesma tendência
  canal        Canal de 20 dias: entra no rompimento de 20 dias e sai quando perde o extremo de 10 (stop móvel das Tartarugas)
  momento28    Momento de 28 dias, a regra do Esquadrão Momento: compra o que subiu em 4 semanas, vende o que caiu, decide por semana
  momento12m   Momento de 12 meses (Moskowitz, Ooi e Pedersen, 2012): o mesmo com 12 meses, decide por mês. Nunca testada aqui
As três últimas têm stop de 3 oscilações (ATR de 14) e, depois do stop, esperam a regra mudar, como em `pesquisa_nova.py`.

Preços: candles diários do Yahoo, desde 2005. Estudo de 2005 a 2019, conferência de 2020 a 2024. 2025 e 2026 ficam guardados.
Três grupos: 12 índices (com o Ibovespa), 10 matérias-primas e 10 moedas. Petróleo, gás e grãos entram por ETF, porque o
preço do fundo já carrega a troca de contrato; o futuro emendado do Yahoo não.
Custos: spreads da Pepperstone onde ela publica (US500, NAS100, US30, US2000 em 28/12/2026; moedas com US$ 7 por lote) e
estimativa minha para cima no resto; financiamento de 4,4% ao ano nos dois lados (2,2% nas moedas). Sem dividendos.
São 4 regras em 3 grupos: 12 tentativas. Régua, para cada uma:
  1. lucro médio por operação, com custos, nos dois períodos
  2. vantagem que não é sorte: 95% no estudo e 80% na conferência, contando meses inteiros do grupo todo.
     rompimento: contra o mesmo mercado, lado, stop e alvo, na mesma estrutura, 5 a 60 dias depois (igual ao `priceaction.py`)
     as outras: contra ficar parado no lado médio da própria regra. Sem isso, qualquer regra que mais compra do que vende
     ganharia ponto só porque a bolsa subiu
  3. pelo menos 60 operações no estudo e 20 na conferência
  "Candidata" passa em 1, 2 e 3. "Aprovada" tem também 99,6% de certeza nos dois períodos juntos (5% dividido por 12).
Só informação: as 12 figuras uma por uma, e cada mercado sozinho.
Segunda rodada em 30/12/2026: a primeira perdia as segundas-feiras de verão nos futuros e nas moedas (12% dos dias). Só a
leitura da data mudou; nenhuma regra mudou. Os índices já estavam certos.
"""
import datetime
import json
import os
import time
import urllib.parse
import urllib.request

import numpy as np

import priceaction as P

AQUI, DIA = P.AQUI, P.DIA
# (código no Yahoo, nome, spread em pontos do próprio preço, comissão por lado em fração)
GRUPOS = {
    "Índices": [("^GSPC", "S&P 500", .4, 0), ("^NDX", "Nasdaq 100", 1.0, 0), ("^DJI", "Dow Jones", 2.0, 0), ("^RUT", "Russell 2000", .3, 0), ("^GDAXI", "DAX, Alemanha", 1.5, 0), ("^FTSE", "FTSE, Londres", 1.5, 0),
                ("^FCHI", "CAC, Paris", 1.5, 0), ("^STOXX50E", "Euro Stoxx 50", 2.0, 0), ("^N225", "Nikkei, Japão", 10, 0), ("^AXJO", "ASX 200, Austrália", 1.5, 0), ("^HSI", "Hang Seng", 10, 0), ("^BVSP", "Ibovespa", 20, .00002)],
    "Matérias-primas": [("GC=F", "Ouro", .52, .0000135), ("SI=F", "Prata", .05, 0), ("HG=F", "Cobre", .005, 0), ("PL=F", "Platina", 3, 0), ("USO", "Petróleo WTI", .04, .0002), ("BNO", "Petróleo Brent", .03, .0002),
                        ("UNG", "Gás natural", .02, .0002), ("CORN", "Milho", .02, .0002), ("SOYB", "Soja", .03, .0002), ("WEAT", "Trigo", .01, .0002)],
    "Moedas": [("EURUSD=X", "Euro", .00002, .000035), ("GBPUSD=X", "Libra", .00004, .000035), ("USDJPY=X", "Iene", .003, .000035), ("AUDUSD=X", "Dólar australiano", .00002, .000035), ("USDCAD=X", "Dólar canadense", .00003, .000035),
               ("USDCHF=X", "Franco suíço", .00003, .000035), ("NZDUSD=X", "Dólar neozelandês", .00003, .000035), ("EURJPY=X", "Euro/iene", .006, .000035), ("GBPJPY=X", "Libra/iene", .01, .000035), ("EURGBP=X", "Euro/libra", .00004, .000035)]}
FINANC = {"Índices": .00012, "Matérias-primas": .00012, "Moedas": .00006}                          # por dia corrido
REGRAS = {"rompimento": "Rompimento, alvo de 2 vezes", "canal": "Canal de 20 dias, stop móvel", "momento28": "Momento de 28 dias", "momento12m": "Momento de 12 meses"}
ROMPE = ("rompe", "reteste", "duplo")
TENTATIVAS, STOP = len(REGRAS) * len(GRUPOS), 3
ms = lambda s: int(datetime.datetime.fromisoformat(s + "T00:00:00+00:00").timestamp() * 1000)
PERIODOS = [("estudo", ms("2005-01-01"), ms("2020-01-01")), ("conferencia", ms("2020-01-01"), ms("2025-01-01"))]


def yahoo(codigo, de, ate):
    """Candles diários [ts do dia, abertura, máx, mín, fech]."""
    url = f"/v8/finance/chart/{urllib.parse.quote(codigo)}?period1={de // 1000}&period2={ate // 1000}&interval=1d"
    erro = None
    for k in range(6):
        try:
            q = urllib.request.Request(f"https://query{1 + k % 2}.finance.yahoo.com{url}", headers={"User-Agent": "Mozilla/5.0"})
            r = json.load(urllib.request.urlopen(q, timeout=30))["chart"]["result"][0]
            z, fuso = r["indicators"]["quote"][0], r["meta"].get("gmtoffset", 0)
            c = {}
            for t, *v in zip(r["timestamp"], z["open"], z["high"], z["low"], z["close"]):
                if all(x and x > 0 for x in v):
                    d = (t + fuso + 6 * 3600) // 86400 * DIA                              # o fuso vem sem horário de verão: sem as 6 horas, a segunda virava domingo
                    c[d] = [d] + v
            return [c[d] for d in sorted(c)]
        except Exception as e:
            erro = str(e)[:90]
            time.sleep(3 * (k + 1))
    raise RuntimeError(f"{codigo}: {erro}")


def limpar(c):
    """Tira erro de cotação: máxima e mínima coerentes, sem fim de semana, sem pico que volta no candle seguinte. Devolve (candles, quantos mexeu)."""
    c = [v[:] for v in c if (v[0] // DIA + 3) % 7 < 5]                                  # 01/01/1970 foi quinta-feira
    f, n, out = np.array([v[4] for v in c]), 0, []
    pulo = np.abs(np.diff(np.log(f)))
    tipico = np.concatenate([[np.median(pulo)] * 60, [np.median(pulo[max(0, i - 60):i]) for i in range(60, len(pulo) + 1)]])[:len(c)]
    for i, v in enumerate(c):
        lim = max(12 * tipico[i], .004)
        ant = out[-1][4] if out else v[4]
        prox = c[i + 1][4] if i + 1 < len(c) else v[4]
        if abs(np.log(v[4] / ant)) > lim and abs(np.log(prox / ant)) < .3 * abs(np.log(v[4] / ant)):
            n += 1
            continue
        o = v[1] if abs(np.log(v[1] / v[4])) < max(3 * lim, abs(np.log(ant / v[4])) * 1.5) else ant
        hi, lo = max(o, v[4]), min(o, v[4])
        h, l = min(max(v[2], hi), hi * np.exp(lim)), max(min(v[3], lo), lo * np.exp(-lim))
        n += h != v[2] or l != v[3] or o != v[1]
        out.append([v[0], float(o), float(h), float(l), float(v[4])])
    return out, int(n)


def custo_de(c, spread, comissao):
    """(ordem limite, a mercado, escorregão no stop, escorregão a mercado) em fração do preço. O spread é medido contra o preço do fim da série."""
    m = spread / float(np.median([v[4] for v in c[-250:]])) / 2 + comissao
    return m, m, .0002, .0001


# ---- regras que ficam posicionadas
def _semana(c, i):
    return i + 1 < len(c) and (c[i + 1][0] // DIA + 3) // 7 != (c[i][0] // DIA + 3) // 7


def _mes(c, i):
    d = lambda k: time.gmtime(c[k][0] / 1000).tm_mon
    return i + 1 < len(c) and d(i + 1) != d(i)


def alvos(c, regra):
    """Lado que a regra quer no fechamento de cada dia, só com o que já aconteceu."""
    h, l, f = (np.array([v[k] for v in c]) for k in (2, 3, 4))
    out, p = np.zeros(len(c), dtype=int), 0
    for i in range(len(c)):
        if regra == "canal":
            if i >= 20:
                if p and p * (f[i] - (l[i - 10:i].min() if p > 0 else h[i - 10:i].max())) < 0:
                    p = 0
                if not p:
                    p = 1 if f[i] > h[i - 20:i].max() else -1 if f[i] < l[i - 20:i].min() else 0
        else:
            n, vira = (20, _semana) if regra == "momento28" else (252, _mes)
            if i >= n and vira(c, i):
                p = int(np.sign(f[i] - f[i - n]))
        out[i] = p
    return out


def segurar(c, alvo, custo, financ):
    """Fica do lado que a regra mandar, com stop de 3 oscilações. Devolve as operações em riscos e o lado de cada dia."""
    _, tm, es, em = custo
    g = P.Leitura(c, 1)
    a, n, ops, lado = g.a, len(c), [], np.zeros(len(c))
    i = 20
    while i < n - 1:
        s = int(alvo[i])
        if not s:
            i += 1
            continue
        k = i + 1
        e = c[k][1] * (1 + s * em)
        dist = STOP * a[i]
        stop, sai, motivo = e - s * dist, None, None
        while True:
            v = c[k]
            lado[k] = s                                                                   # no dia do stop também: tirar esse dia seria esconder a perda
            if s * ((v[3] if s > 0 else v[2]) - stop) <= 0:
                sai, motivo = (v[1] if k > i + 1 and s * (v[1] - stop) < 0 else stop) * (1 - s * es), "stop"
                break
            if k == n - 1:
                sai, motivo = v[4] * (1 - s * em), "fim"
                break
            if alvo[k] != s:
                k += 1
                sai, motivo = c[k][1] * (1 - s * em), "regra"
                break
            k += 1
        gasto = (e + sai) * tm + e * financ * (c[k][0] - c[i + 1][0]) / DIA
        ops.append(dict(lado=s, t=c[i + 1][0], ate=c[k][0], r=float((s * (sai - e) - gasto) / dist), motivo=motivo))
        if motivo == "fim":
            break
        # no stop, espera a regra mudar; na virada, o candle da saída já é o da entrada seguinte
        i = k - 1 if motivo == "regra" else next((j for j in range(k, n) if alvo[j] != s), n)
    return ops, lado


def por_dia(c, lado, de, ate):
    """[(mês, vantagem do dia)]: o lado menos o lado médio da regra no período, vezes o quanto o preço andou, em oscilações.

    O lado médio de cada dia deixa de fora os 300 dias seguintes: a alta de hoje empurra o lado de amanhã, e contá-la dos dois
    lados deixava a conta pessimista com as regras lentas (certeza média de 30%, e não 50%, em mercado de pura sorte).
    """
    g = P.Leitura(c, 1)
    x = [k for k in range(21, len(c)) if de <= c[k][0] < ate]
    if len(x) < 100:
        return []
    p, q, s = x[0], x[-1] + 1, np.concatenate([[0], np.cumsum(lado)])
    media = lambda k: (s[q] - s[p] - (s[min(q, k + 301)] - s[k])) / (q - p - (min(q, k + 301) - k))
    return [(c[k][0] // (28 * DIA), float((lado[k] - media(k)) * (c[k][4] - c[k - 1][4]) / g.a[k - 1])) for k in x]


def certeza_dias(x, g, vezes=20000):
    b = {}
    for k, d in x:
        b[k] = b.get(k, 0) + d
    if len(b) < 10:
        return None
    w = np.array(list(b.values()))
    s = (g.integers(0, 2, (vezes, len(w))) * 2 - 1) @ w
    return float((s < w.sum()).mean() + (s == w.sum()).mean() / 2)


# ---- figuras no diário, com a comparação justa do priceaction.py
def figuras(c, custo, financ, quais=None):
    ops, antes = [], P.FINANC_DIA
    P.FINANC_DIA = financ * 24 * 1.4                                                      # levar() conta em horas; aqui cada candle é 1 dia útil, ou 1,4 corrido
    try:
        for lado in (1, -1):
            v = P.Leitura(c, lado)
            igual = {}
            for e in (-1, 0, 1):
                z = np.where(v.estr == e, np.arange(v.n), v.n)
                igual[e] = np.minimum.accumulate(z[::-1])[::-1]
            for nome, fs in P.figuras(v).items():
                if nome not in (quais or P.NOMES):
                    continue
                livre = 0
                for i, ordem, stop, vale in fs:
                    if i + 1 < livre or i + 1 >= v.n or not (x := P.entrar(v, i + 1, ordem, stop, vale)):
                        continue
                    j, e = x
                    dist = max(e - stop, v.a[i])
                    if dist > 4 * v.a[i] or j + 30 >= v.n:
                        continue
                    r, sai = P.levar(v, j, e, dist, 30, custo, ordem is not None)
                    livre = sai + 1
                    u = [int(igual[v.estr[i]][i + m]) if i + m < v.n else v.n for m in P.ESPACOS]
                    serve = all(z + 31 < v.n for z in u)
                    y = [P.levar(v, z + 1, v.o[z + 1], dist / v.a[i] * v.a[z], 30, custo)[0] for z in u] if serve else []
                    ops.append(dict(regra=nome, lado=lado, t=int(v.t[j]), ate=int(v.t[sai]), r=float(r), par=float(np.mean(y)) if y else None))
    finally:
        P.FINANC_DIA = antes
    return ops


def um_mercado(c, custo, financ):
    fig = figuras(c, custo, financ)
    out = dict(figuras=fig, rompimento=dict(ops=[t for t in fig if t["regra"] in ROMPE]))
    for r in ("canal", "momento28", "momento12m"):
        ops, lado = segurar(c, alvos(c, r), custo, financ)
        out[r] = dict(ops=ops, dias=[por_dia(c, lado, a, b) for _, a, b in PERIODOS])
    return out


def linha(ops):
    if not ops:
        return dict(n=0)
    r = np.array([t["r"] for t in ops])
    return dict(n=len(r), acerto=round(float((r > 0).mean()), 3), media=round(float(r.mean()), 3), soma=round(float(r.sum()), 1))


def julgar(mercados, regra):
    """`mercados`: o que um_mercado devolveu para cada um do grupo."""
    g, z = np.random.default_rng(7), {}
    ops = [t for m in mercados for t in m[regra]["ops"]]
    for k, (nome, a, b) in enumerate(PERIODOS):
        x = [t for t in ops if a <= t["t"] < b]
        z[nome] = linha(x)
        if regra == "rompimento":
            c, d = P.certeza(x, 28, g), [t["r"] - t["par"] for t in x if t["par"] is not None]
        else:
            dias = [d for m in mercados for d in m[regra]["dias"][k]]
            c, d = certeza_dias(dias, g), [v for _, v in dias]
        z[nome].update(certeza=None if c is None else round(c, 4), vantagem=round(float(np.mean(d)), 4) if d else None)
    x = [t for t in ops if PERIODOS[0][1] <= t["t"] < PERIODOS[-1][2]]
    c = P.certeza(x, 28, g) if regra == "rompimento" else certeza_dias([d for m in mercados for q in m[regra]["dias"] for d in q], g)
    z["juntos"] = dict(linha(x), certeza=None if c is None else round(c, 4))
    e, f = z["estudo"], z["conferencia"]
    ok = e["n"] >= 60 and f["n"] >= 20 and e["media"] > 0 and f["media"] > 0 and (e["certeza"] or 0) >= .95 and (f["certeza"] or 0) >= .80
    z["veredito"] = "aprovada" if ok and z["juntos"]["certeza"] >= 1 - .05 / TENTATIVAS else "candidata" if ok else "reprovada"
    z["compras"], z["vendas"] = (linha([t for t in x if t["lado"] == l]) for l in (1, -1))
    z["anos"] = {a: round(sum(t["r"] for t in x if time.gmtime(t["t"] / 1000).tm_year == a), 1) for a in range(2005, 2025)}
    return z


def principal():
    from concurrent.futures import ProcessPoolExecutor
    de, ate, base = ms("2003-06-01"), PERIODOS[-1][2], {}
    for grupo, lista in GRUPOS.items():
        for cod, nome, spread, com in lista:
            c, mexeu = limpar(yahoo(cod, de, ate))
            if len(c) < 1500 or c[-1][0] < ms("2024-12-20"):
                print("FORA:", cod, nome, len(c), flush=True)
                continue
            base[cod] = (c, custo_de(c, spread, com), FINANC[grupo])
            print(f"{grupo:16}{cod:10}{nome:20}{len(c):6} candles desde {time.strftime('%Y-%m', time.gmtime(c[0][0] / 1000))}, {mexeu} corrigidos, custo por lado {100 * base[cod][1][1]:.4f}%", flush=True)
            time.sleep(.5)
    with ProcessPoolExecutor() as ex:
        feito = dict(zip(base, ex.map(um_mercado, *zip(*base.values()))))
    grupos = {g: [cod for cod, *_ in l if cod in feito] for g, l in GRUPOS.items()}
    r = {}
    for regra in REGRAS:
        for g, cods in list(grupos.items()) + [("Todos", list(feito))]:
            z = r[f"{regra}|{g}"] = julgar([feito[c] for c in cods], regra)
            if g == "Todos":
                z["veredito"] = "informação"
            print(f"{regra:11}{g:16}{z['veredito']:11}", "estudo", z["estudo"], "| conferência", z["conferencia"], "| juntos", z["juntos"], "| C", z["compras"].get("media"), "V", z["vendas"].get("media"), flush=True)
    dentro = lambda x: [t for t in x if PERIODOS[0][1] <= t["t"] < PERIODOS[-1][2]]
    fig = {f"{n}|{g}": dict(linha(x), vantagem=round(float(np.mean([t["r"] - t["par"] for t in x if t["par"] is not None])), 3))
           for n in P.NOMES for g, cods in grupos.items() if (x := dentro([t for c in cods for t in feito[c]["figuras"] if t["regra"] == n]))}
    for k, z in fig.items():
        print("FIGURA", f"{k:28}", z, flush=True)
    nomes = {cod: nome for l in GRUPOS.values() for cod, nome, *_ in l}
    cada = {c: dict(nome=nomes[c], desde=base[c][0][0][0], **{r_: linha(dentro(feito[c][r_]["ops"])) for r_ in REGRAS}) for c in feito}
    for c, z in cada.items():
        print("MERCADO", f"{z['nome']:20}", {r_: (z[r_]["n"], z[r_].get("media")) for r_ in REGRAS}, flush=True)
    # curva de cada regra e grupo, em riscos somados mês a mês, para desenhar
    curvas = {}
    for k in r:
        regra, g = k.split("|")
        mes, tot = {}, 0
        for t in dentro([t for c in (grupos[g] if g != "Todos" else feito) for t in feito[c][regra]["ops"]]):
            d = time.gmtime(t["ate"] / 1000)
            mes[(d.tm_year - 2005) * 12 + d.tm_mon - 1] = mes.get((d.tm_year - 2005) * 12 + d.tm_mon - 1, 0) + t["r"]
        curvas[k] = [round(tot := tot + mes.get(m, 0), 1) for m in range(240)]
    with open(os.path.join(AQUI, "docs", "mercados.json"), "w", encoding="utf-8") as f:
        json.dump(dict(feito=int(time.time() * 1000), regras=REGRAS, grupos=grupos, resultado=r, figuras=fig, mercados=cada, curvas=curvas, tentativas=TENTATIVAS), f, ensure_ascii=False)


if __name__ == "__main__":
    principal()
