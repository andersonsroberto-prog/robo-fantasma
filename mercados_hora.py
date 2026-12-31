"""Robô do ouro e Caçador no gráfico de 1 hora, em ouro e índices que eles nunca viram. Escrito em 30/12/2026, antes do resultado.

As duas regras vão exatamente como estão ao vivo:
  recuo    compra limite na MA28 de 1 hora, com o diário e o 4 horas em alta, stop de 1,5 ATR do 4 horas, alvo de 2 vezes (`ouro.py`)
  cacador  notas 9 e 10 do Caçador, compra e venda (`cacador.py`)
Preços: candles de 1 hora da Dukascopy (compra), lidos devagar por `dukas.py`. Dois grupos:
  Ouro     estudo de 2010 a 2017, conferência de 2018 a junho de 2022. A regra do recuo nasceu olhando o ouro de julho de
           2022 em diante, então só o que veio antes é prova limpa
  Índices  Nasdaq 100, S&P 500 e DAX. Estudo de 2012 a 2019, conferência de 2020 a 2024. 2025 e 2026 ficam guardados
Mercado que fecha: as horas paradas saem e o tempo passa a contar em horas de pregão, então "7 dias" são 168 horas abertas.
O dia vai das 17h às 17h de Nova York, e o candle de 4 horas conta a partir daí.
São 2 regras em 2 grupos: 4 tentativas. Régua, para cada uma:
  1. lucro médio por operação, com custos, nos dois períodos
  2. ganhar de entrar a mercado em outra hora, com o diário e o 4 horas do mesmo jeito, mesmo lado, stop, alvo, prazo e custo:
     a primeira hora assim a partir de 6, 12, 18... 72 horas depois. Certeza de 95% no estudo e 80% na conferência, por semanas
  3. pelo menos 60 operações no estudo e 20 na conferência
  "Aprovada" tem também 98,75% de certeza nos dois períodos juntos (5% dividido por 4).
Só informação: cada mercado sozinho, por ano, e as vendas do recuo.
"""
import datetime
import json
import os
import time
import zoneinfo

import numpy as np

import cacador as C
import mercados as M
import pesquisa_nova as N
import priceaction as P
import repique as R
import repique_limite as L

H1, DIA, NY = R.H1, 24 * R.H1, zoneinfo.ZoneInfo("America/New_York")
MERCADOS = {"XAUUSD": ("Ouro", "Ouro", (.00008, .00008, .0002, .0001)), "USATECHIDXUSD": ("Nasdaq 100", "Índices", (.00005, .00005, .0002, .0001)),
            "USA500IDXUSD": ("S&P 500", "Índices", (.00005, .00005, .0002, .0001)), "DEUIDXEUR": ("DAX", "Índices", (.00007, .00007, .0002, .0001))}
PERIODOS = {"Ouro": [("estudo", M.ms("2010-01-01"), M.ms("2018-01-01")), ("conferencia", M.ms("2018-01-01"), M.ms("2022-07-01"))],
            "Índices": [("estudo", M.ms("2012-01-01"), M.ms("2020-01-01")), ("conferencia", M.ms("2020-01-01"), M.ms("2025-01-01"))]}
REGRAS, TENTATIVAS, FINANC = {"recuo": "Compra no recuo (robô do ouro)", "cacador": "Caçador, notas 9 e 10"}, 4, .00012
ESPERAS = range(6, 73, 6)


class Pregao:
    """Série de 1 hora sem os buracos: a hora k do pregão vira o instante k, e os candles maiores seguem o dia de Nova York."""

    def __init__(self, s):
        self.real = np.array([v[0] for v in s], dtype=np.int64)
        self.s = [[k * H1] + v[1:] for k, v in enumerate(s)]
        fuso, dia, bloco = {}, [], []
        for t in self.real:
            d = int(t) // (6 * H1)
            if d not in fuso:
                fuso[d] = int(datetime.datetime.fromtimestamp(t / 1000, NY).utcoffset().total_seconds()) // 3600
            h = int(t) // H1 + fuso[d] + 7                                              # 17h de Nova York vira meia-noite
            dia.append(h // 24)
            bloco.append(h // 4)
        self.grupo = {24: dia, 4: bloco}

    def juntar(self, s, h):
        """No lugar de repique.juntar: cada candle maior leva a hora em que ficou pronto, a do último candle de 1 hora dele."""
        g, onde = {}, self.grupo[h]
        for v in s:
            g.setdefault(onde[v[0] // H1], []).append(v)
        return [[x[-1][0] + H1 - h * H1, x[0][1], max(v[2] for v in x), min(v[3] for v in x), x[-1][4]] for _, x in sorted(g.items()) if len(x) >= (4 if h == 24 else 1)]


def estados(s):
    """Para cada hora, com o que já fechou antes dela: (diário, 4 horas, ATR do 4 horas)."""
    dia, h4, at = R.lado_maior(s, 24, True), R.lado_maior(s, 4, False), L.atr4(s)
    ld = lh = 0
    a, out = 0.0, []
    for v in s:
        ld, lh, a = dia.get(v[0], ld), h4.get(v[0], lh), at.get(v[0], a)
        out.append((ld, lh, a))
    return out


def operar(serie, custo):
    """{regra: operações com a comparação justa}"""
    p = Pregao(serie)
    antes, financ = R.juntar, N.FINANC_DIA
    R.juntar, N.FINANC_DIA = p.juntar, FINANC * 1.4                                    # 24 horas de pregão são 1,4 dia corrido
    try:
        s = p.s
        base = [v[:5] for v in s]
        est = estados(base)
        chave = np.array([(a + 1) * 3 + b + 1 for a, b, _ in est])
        prox = {}
        for k in set(chave.tolist()):
            z = np.where(chave == k, np.arange(len(s)), len(s))
            prox[k] = np.minimum.accumulate(z[::-1])[::-1]
        brutas = dict(recuo=L.limite(base, 0, custo, C_STOP, lados=(1,)), venda=L.limite(base, 0, custo, C_STOP, lados=(-1,)), cacador=C.fila(C.entradas(s, custo, C.PERFEITA)))
        out = {}
        for nome, ops in brutas.items():
            out[nome] = []
            for t in ops:
                i = t["desde"] // H1
                ref = i - 1 if nome == "cacador" else i                                # o Caçador decide na hora que fechou antes da entrada
                a = est[i][2]
                larg = t["risco"] / t["qtd"] / a if a else None
                u = [int(prox[chave[i]][i + m]) if i + m < len(s) else len(s) for m in ESPERAS]
                if i + 200 >= len(s) or not a:
                    continue
                y = [L.posicao(base, z, t["lado"], t["lado"], base[z][1], larg * est[z][2], custo, limite=False) for z in u] if all(z + 200 < len(s) for z in u) else []
                y = [x["res"] / x["risco"] for x in y if x]
                out[nome].append(dict(lado=t["lado"], t=int(p.real[ref]), r=t["res"] / t["risco"], par=float(np.mean(y)) if len(y) == len(u) else None))
        return out
    finally:
        R.juntar, N.FINANC_DIA = antes, financ


C_STOP = 1.5


def julgar(ops, periodos):
    g, z = np.random.default_rng(7), {}
    for nome, a, b in periodos + [("juntos", periodos[0][1], periodos[-1][2])]:
        z[nome] = P.linha([t for t in ops if a <= t["t"] < b], 7, g)
    e, c = z["estudo"], z["conferencia"]
    ok = e["n"] >= 60 and c["n"] >= 20 and e["media"] > 0 and c["media"] > 0 and (e["certeza"] or 0) >= .95 and (c["certeza"] or 0) >= .80
    z["veredito"] = "aprovada" if ok and z["juntos"]["certeza"] >= 1 - .05 / TENTATIVAS else "candidata" if ok else "reprovada"
    return z


def principal():
    from concurrent.futures import ProcessPoolExecutor
    import dukas
    base = {}
    for cod, (nome, grupo, custo) in MERCADOS.items():
        fim = PERIODOS[grupo][-1][2]
        s = [v for v in dukas.ler(cod) if v[0] < fim]
        meses = sorted({time.strftime("%Y-%m", time.gmtime(v[0] / 1000)) for v in s})
        print(f"{nome:12}{len(s):7} horas, {len(meses)} meses, de {meses[0] if meses else '-'} a {meses[-1] if meses else '-'}", flush=True)
        if len(s) > 24 * 260:
            base[cod] = s
    with ProcessPoolExecutor() as ex:
        feito = dict(zip(base, ex.map(operar, base.values(), [MERCADOS[c][2] for c in base])))
    r, cada = {}, {}
    for regra in REGRAS:
        for grupo, pr in PERIODOS.items():
            ops = [t for c in feito if MERCADOS[c][1] == grupo for t in feito[c][regra]]
            if ops:
                z = r[f"{regra}|{grupo}"] = julgar(ops, pr)
                print(f"{regra:9}{grupo:9}{z['veredito']:11}", {k: z[k] for k in ("estudo", "conferencia", "juntos")}, flush=True)
    for c in feito:
        nome, grupo, _ = MERCADOS[c]
        a, b = PERIODOS[grupo][0][1], PERIODOS[grupo][-1][2]
        for regra in ("recuo", "venda", "cacador"):
            x = [t for t in feito[c][regra] if a <= t["t"] < b]
            anos = {y: round(sum(t["r"] for t in x if time.gmtime(t["t"] / 1000).tm_year == y), 1) for y in range(2010, 2025)}
            cada[f"{nome}|{regra}"] = dict(P.linha(x), anos=anos)
            print("MERCADO", f"{nome:12}{regra:9}", cada[f"{nome}|{regra}"], flush=True)
    # conferência do programa: de 07/2022 em diante o lucro do robô do ouro já era conhecido pelos preços da OKX. Não muda veredito nenhum
    ouro = operar(dukas.ler("XAUUSD"), MERCADOS["XAUUSD"][2])
    depois = {n: P.linha([t for t in ouro["recuo"] if a <= t["t"] < b]) for n, a, b in (("07/2022 a 12/2024", M.ms("2022-07-01"), M.ms("2025-01-01")), ("só 2024", M.ms("2024-01-01"), M.ms("2025-01-01")))}
    print("CONFERÊNCIA ouro", depois, flush=True)
    with open(os.path.join(M.AQUI, "docs", "mercados_hora.json"), "w", encoding="utf-8") as f:
        json.dump(dict(feito=int(time.time() * 1000), regras=REGRAS, resultado=r, mercados=cada, ouro_depois=depois, tentativas=TENTATIVAS, horas={MERCADOS[c][0]: [len(s), s[0][0], s[-1][0]] for c, s in base.items()}), f, ensure_ascii=False)


if __name__ == "__main__":
    principal()
