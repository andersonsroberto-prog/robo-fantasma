"""Ações depois do balanço: quando o resultado surpreende, o preço continua andando para o mesmo lado? Escrito em 31/12/2026,
antes de ver qualquer preço ou resultado. O Anderson aprovou o teste no mesmo dia.

Motivo: a conta dele na OKX lista quase só ações e ETFs entre os contratos novos. O efeito é famoso (post-earnings announcement drift).
O que eu já sabia pela web: um estudo de 2022 diz que ele sumiu nas ações grandes desde 2006, e dois trabalhos mais novos discordam.

Quem entra: as empresas que estavam no S&P 500 no começo de 2021, pela lista da Wikipédia daquela data, para não escolher quem deu certo depois.
Quando: a data e a hora em que a empresa entregou o balanço à SEC (formulário 8-K, item 2.02). Antes das 16h de Nova York vale o pregão
do mesmo dia; depois disso, o seguinte. É o "dia da reação".
Surpresa: quanto a ação andou no dia da reação, menos o S&P 500 (SPY), dividido pela oscilação normal dela nos 60 pregões anteriores.

A regra, uma versão só:
  1. entra só no quarto mais forte: surpresa maior que a de 75% dos balanços de todas as empresas nos 365 dias anteriores
  2. do lado da surpresa: subiu, compra; caiu, vende. Na abertura do pregão seguinte ao da reação
  3. stop a 2 oscilações (ATR de 14, já com o dia da reação), alvo a 2 vezes o risco (piso do Anderson), prazo de 20 pregões
No mesmo candle, o stop vem antes do alvo. Se abre além do stop, sai na abertura, que é pior.
Custos: taxa de 0,055% e escorregão de 0,05% por ponta, 0,15% quando sai no stop. Quem está comprado paga 0,03% de financiamento por dia corrido;
quem está vendido não recebe nada. É estimativa, porque esses contratos são novos e não têm histórico longo de taxa.

Régua, com estudo de 2021 a 2024 e conferência em 2025 (só entradas até 30/11, para nenhuma encostar em 2026):
  1. lucro médio por operação nos dois períodos, já com custos
  2. certeza de 95% no estudo e 80% na conferência de que o lucro não é sorte, sorteando meses inteiros, porque as ações andam juntas
  3. a mesma certeza de ganhar da comparação justa: a mesma ação, lado, stop, alvo, prazo e custo, entrando 25, 30, 35 e 40 pregões depois
  4. pelo menos 200 operações no estudo e 50 na conferência
  Quem passa vira candidata e vai para a conta fantasma por 90 dias. É 1 tentativa.
Só informação, sem aprovar: compras e vendas separadas, o lado contrário, os três quartos mais fracos, e o quarto mais forte sem custo.
Conta em dinheiro, com o plano de 31/12: 5.000 de capital, 3% do saldo em risco por operação, lucro reinvestido, até 5 posições, soma das posições
de no máximo 2 vezes o saldo (limite da OKX Austrália), e desliga se o saldo cair a 3.000. No mesmo dia, a surpresa maior entra primeiro.

Correção de 31/12/2026, depois do primeiro resultado, a pedido do Anderson: o financiamento de 0,03% por dia era alto demais. O real, medido pelo
`taxas.py` em 60 ações, fica perto de zero; a distância entre compra e venda é que é maior, uns 0,2%. A linha "custo medido" refaz a conta assim.

O que o teste não mede: o preço é o da bolsa, e o contrato da OKX pode ter menos volume e abrir diferente; só entra empresa grande, e a OKX lista
também empresas pequenas; as que saíram da bolsa não têm preço no Yahoo, e o programa conta quantas são.
"""
import datetime
import gzip
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import zoneinfo
from bisect import bisect_left
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from mercados import yahoo

AQUI, DIA = os.path.dirname(os.path.abspath(__file__)), 86400000
NY = zoneinfo.ZoneInfo("America/New_York")
ATR_N, STOP, ALVO, PRAZO, FORTE, NORMAL = 14, 2, 2, 20, .75, 60
TAXA, ESCORREGA, ESCORREGA_STOP, FINANC_DIA = .00055, .0005, .0015, .0003
COMPARA = (25, 30, 35, 40)
MEDIDO = (.0005, .0010, .0020)                                             # taxa da OKX, escorregão e escorregão no stop, medidos em 31/12/2026
CAPITAL, RISCO, VAGAS, ALAVANCA, PISO = 5000.0, .03, 5, 2.0, 3000.0
ms = lambda s: int(datetime.datetime.fromisoformat(s + "T00:00:00+00:00").timestamp() * 1000)
PERIODOS = [("estudo", ms("2021-01-01"), ms("2025-01-01")), ("conferencia", ms("2025-01-01"), ms("2025-12-01"))]
DE, ATE = ms("2019-06-01"), ms("2026-01-01")
QUEM = ("robo-fantasma " + os.environ.get("SEC_CONTATO", "")).strip()               # a SEC exige nome e e-mail de contato; o e-mail fica só no Secret do GitHub


# ---- leitura
def pegar(url, vezes=6):
    erro = None
    for k in range(vezes):
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": QUEM, "Accept-Encoding": "gzip"}), timeout=40)
            b = r.read()
            return gzip.decompress(b) if b[:2] == b"\x1f\x8b" else b
        except urllib.error.HTTPError as e:
            corpo = e.read()
            corpo = gzip.decompress(corpo) if corpo[:2] == b"\x1f\x8b" else corpo
            erro = f"{e.code}: " + re.sub(r"\s+", " ", re.sub(r"<style.*?</style>|<[^>]+>", " ", corpo.decode("utf-8", "replace"), flags=re.S))[:700]
            if e.code in (401, 403):                                      # recusa não se contorna: para e mostra o motivo
                break
            time.sleep(2 * (k + 1))
        except Exception as e:
            erro = str(e)[:120]
            time.sleep(2 * (k + 1))
    raise RuntimeError(f"não respondeu: {url} ({erro})")


def empresas():
    """Os números (CIK) das empresas do S&P 500 na última versão da página da Wikipédia antes de 05/01/2021."""
    u = ("https://en.wikipedia.org/w/api.php?action=query&format=json&formatversion=2&prop=revisions&titles=List_of_S%26P_500_companies"
         "&rvlimit=1&rvprop=content%7Ctimestamp&rvslots=main&rvstart=2021-01-05T00:00:00Z&rvdir=older")
    r = json.loads(pegar(u))["query"]["pages"][0]["revisions"][0]
    return sorted(set(re.findall(r"\b0\d{9}\b", r["slots"]["main"]["content"]))), r["timestamp"]


def dia_da_reacao(aceito):
    """Dia (ms) do primeiro pregão que pôde reagir, antes de olhar o calendário da bolsa. A SEC grava a hora em UTC."""
    t = datetime.datetime.fromisoformat(aceito.replace("Z", "+00:00")).astimezone(NY)
    d = t.date() + datetime.timedelta(days=t.hour >= 16)
    return ms(d.isoformat())


def balancos(cik):
    """(código atual na bolsa ou None, nome, [horas dos balanços])"""
    j = json.loads(pegar(f"https://data.sec.gov/submissions/CIK{cik}.json"))
    time.sleep(.5)
    partes = [j["filings"]["recent"]]
    for f in j["filings"].get("files", []):
        if f["filingTo"] >= "2019-12-01" and f["filingFrom"] < "2026-01-01":
            partes.append(json.loads(pegar("https://data.sec.gov/submissions/" + f["name"])))
            time.sleep(.5)
    horas = sorted({h for p in partes for fo, it, h in zip(p["form"], p["items"], p["acceptanceDateTime"])
                    if fo == "8-K" and "2.02" in it.split(",") and "2019-12-01" <= h[:10] < "2025-12-31"})
    return (j["tickers"][0] if j["tickers"] else None), j["name"], horas


# ---- a operação
class Acao:
    def __init__(self, codigo, c, horas):
        self.codigo = codigo
        a = np.array([v[:5] for v in c], dtype=float)
        self.t = a[:, 0].astype(np.int64)
        self.o, self.h, self.l, self.c = a[:, 1], a[:, 2], a[:, 3], a[:, 4]
        antes = np.concatenate([self.o[:1], self.c[:-1]])
        soma = np.concatenate([[0], np.cumsum(np.maximum(self.h, antes) - np.minimum(self.l, antes))])
        self.atr = np.full(len(a), np.nan)
        self.atr[ATR_N - 1:] = (soma[ATR_N:] - soma[:-ATR_N]) / ATR_N
        self.ret = np.concatenate([[0], np.diff(np.log(self.c))])
        self.horas = horas


def surpresas(acoes, spy):
    """[(dia, surpresa, ação, posição do candle da reação)], em ordem de dia. Balanços a menos de 30 pregões do anterior são correções e ficam de fora."""
    base, out = dict(zip(spy.t.tolist(), spy.ret.tolist())), []
    for a in acoes:
        ult = -99
        for h in a.horas:
            i = bisect_left(a.t, dia_da_reacao(h))
            if i >= len(a.t) or a.t[i] - dia_da_reacao(h) > 5 * DIA or i < NORMAL + 1 or i - ult < 30:
                continue
            ult = i
            x = [a.ret[k] - base.get(int(a.t[k]), 0) for k in range(i - NORMAL, i)]
            s = float(np.std(x))
            if s > 0:
                out.append((int(a.t[i]), (a.ret[i] - base.get(int(a.t[i]), 0)) / s, a, i))
    return sorted(out, key=lambda x: (x[0], x[2].codigo))


def separar(sur):
    """(fortes, fracos). O corte só usa balanços de dias anteriores, dos últimos 365 dias."""
    dias, forca = np.array([x[0] for x in sur]), np.array([abs(x[1]) for x in sur])
    fortes, fracos = [], []
    for x in sur:
        a, b = np.searchsorted(dias, x[0] - 365 * DIA), np.searchsorted(dias, x[0])
        if b - a < 100:
            continue
        (fortes if abs(x[1]) > np.quantile(forca[a:b], FORTE) else fracos).append(x)
    return fortes, fracos


def operar(a, i, lado, custos=True):
    """Entra na abertura do candle i+1, com o que se sabia no fechamento do candle i. Resultado em riscos."""
    if i + 1 >= len(a.t) or not a.atr[i] > 0:
        return None
    k, entra = i + 1, a.o[i + 1]
    d = STOP * a.atr[i]
    if d >= entra * .9:
        return None
    stop, alvo, sai, motivo, esc = entra - lado * d, entra + lado * ALVO * d, None, "prazo", ESCORREGA
    fim = min(k + PRAZO, len(a.t) - 1)
    for j in range(k, fim + 1):
        if j == k + PRAZO:
            sai = a.o[j]
            break
        contra, favor = (a.l[j], a.h[j]) if lado > 0 else (a.h[j], a.l[j])
        if lado * (contra - stop) <= 0:
            sai, motivo, esc = (a.o[j] if lado * (a.o[j] - stop) < 0 else stop), "stop", ESCORREGA_STOP
            break
        if lado * (favor - alvo) >= 0:
            sai, motivo = alvo, "alvo"
            break
    if sai is None:
        sai, motivo = a.c[j], "acabou"
    dias = (a.t[j] - a.t[k]) / DIA
    if custos == "medido":                                                # taxas.py: financiamento perto de zero, metade da distância compra e venda por ponta
        custo = (MEDIDO[0] + MEDIDO[1]) * entra + (MEDIDO[0] + MEDIDO[1 if motivo != "stop" else 2]) * sai
    else:
        custo = (TAXA + ESCORREGA) * entra + (TAXA + esc) * sai + (FINANC_DIA * dias * entra if lado > 0 else 0) if custos else 0
    return dict(t=int(a.t[k]), fim=int(a.t[j]), r=float((lado * (sai - entra) - custo) / d), d=float(d / entra), motivo=motivo, acao=a.codigo, lado=lado)


def rodar(eventos, vira=1, custos=True, compara=True):
    out = []
    for dia, s, a, i in eventos:
        lado = vira * (1 if s > 0 else -1)
        o = operar(a, i, lado, custos)
        if not o:
            continue
        o["forca"] = abs(s)
        if compara:
            z = [operar(a, i + n, lado, custos) for n in COMPARA if a.t[min(i + n + PRAZO + 1, len(a.t) - 1)] < ATE]
            z = [x["r"] for x in z if x and x["motivo"] != "acabou"]
            o["outra"] = float(np.mean(z)) if z else None
        out.append(o)
    return sorted(out, key=lambda o: (o["t"], -o["forca"]))


# ---- a régua
def certeza(ops, valor, vezes=20000, semente=7):
    """Chance de a média ser maior que zero, sorteando meses inteiros."""
    x = [(o["t"], valor(o)) for o in ops if valor(o) is not None]
    if len(x) < 2:
        return 0.0
    m, r = np.array([str(np.datetime64(t, "ms"))[:7] for t, _ in x]), np.array([v for _, v in x])
    u = np.unique(m)
    soma, n = np.array([r[m == k].sum() for k in u]), np.array([(m == k).sum() for k in u])
    i = np.random.default_rng(semente).integers(0, len(u), (vezes, len(u)))
    return float((soma[i].sum(1) / n[i].sum(1) > 0).mean())


def medir(ops, a, b):
    x = [o for o in ops if a <= o["t"] < b]
    if not x:
        return dict(operacoes=0, media=0.0, acerto=0.0, certeza=0.0, vantagem=0.0, certeza_vantagem=0.0)
    r, dif = [o["r"] for o in x], lambda o: None if o.get("outra") is None else o["r"] - o["outra"]
    v = [dif(o) for o in x if dif(o) is not None]
    return dict(operacoes=len(x), media=round(float(np.mean(r)), 4), acerto=round(float(np.mean([k > 0 for k in r])), 4), certeza=round(certeza(x, lambda o: o["r"]), 4),
                vantagem=round(float(np.mean(v)), 4) if v else 0.0, certeza_vantagem=round(certeza(x, dif), 4), stop_medio=round(float(np.mean([o["d"] for o in x])), 4),
                motivos={k: sum(o["motivo"] == k for o in x) for k in ("alvo", "stop", "prazo", "acabou")},
                anos={str(y): [len(q), round(float(np.mean(q)), 4)] for y in range(2021, 2026) if (q := [o["r"] for o in x if time.gmtime(o["t"] / 1000).tm_year == y])})


def julgar(ops):
    z = {n: medir(ops, a, b) for n, a, b in PERIODOS}
    ok = lambda p, c, n: p["media"] > 0 and p["certeza"] >= c and p["certeza_vantagem"] >= c and p["operacoes"] >= n
    z["candidata"] = ok(z["estudo"], .95, 200) and ok(z["conferencia"], .80, 50)
    return z


def dinheiro(ops, a, b):
    """5.000 com 3% do saldo por operação, tudo reinvestido, 5 vagas, posições somando até 2 vezes o saldo, desliga em 3.000."""
    saldo, topo, queda, abertas, feitas, desligou, meses = CAPITAL, CAPITAL, 0.0, [], 0, None, {}

    def fechar(ate):
        nonlocal saldo, topo, queda, desligou
        for o in sorted([o for o in abertas if o["fim"] < ate], key=lambda o: o["fim"]):
            abertas.remove(o)
            saldo += o["r"] * o["risco"]
            topo = max(topo, saldo)
            queda = max(queda, 1 - saldo / topo)
            meses[str(np.datetime64(o["fim"], "ms"))[:7]] = round(saldo, 2)
            if saldo <= PISO and not desligou:
                desligou = str(np.datetime64(o["fim"], "ms"))[:10]
    for o in (o for o in ops if a <= o["t"] < b):
        fechar(o["t"])
        if desligou or len(abertas) >= VAGAS or any(x["acao"] == o["acao"] for x in abertas):
            continue
        cabe = ALAVANCA * saldo - sum(x["risco"] / x["d"] for x in abertas)
        risco = min(RISCO * saldo, cabe * o["d"])
        if risco < RISCO * saldo / 3:                                     # não vale abrir posição pequena demais
            continue
        abertas.append(dict(o, risco=risco))
        feitas += 1
    fechar(10 ** 15)
    anos = (b - a) / DIA / 365.25
    return dict(saldo=round(saldo, 2), operacoes=feitas, por_mes=round((saldo - CAPITAL) / anos / 12, 2), ao_ano=round((max(saldo, 1) / CAPITAL) ** (1 / anos) - 1, 4),
                maior_queda=round(queda, 4), desligou=desligou, curva=meses)


def ler_tudo():
    if "@" not in QUEM:
        sys.exit("Falta o Secret SEC_CONTATO, com o e-mail de contato que a SEC exige de quem lê os dados dela por programa.")
    ciks, quando = empresas()
    print(len(ciks), "empresas na lista de", quando, flush=True)
    assert 480 <= len(ciks) <= 520, "a lista do S&P 500 não foi lida direito"
    with ThreadPoolExecutor(3) as p:
        dados = list(p.map(balancos, ciks))
    apple = next(d for d in dados if d[0] == "AAPL")[2]
    hora = [datetime.datetime.fromisoformat(h.replace("Z", "+00:00")).astimezone(NY).hour for h in apple]
    print("Apple:", len(apple), "balanços, hora em Nova York", sorted(set(hora)), flush=True)
    assert np.median(hora) == 16, "a hora da SEC não está como se esperava"
    vivas = [d for d in dados if d[0] and len(d[2]) >= 4]

    def precos(d):
        try:
            c = yahoo(d[0], DE, ATE)
            return Acao(d[0], c, d[2]) if len(c) > 200 else None
        except RuntimeError as e:
            print("sem preço:", d[0], e, flush=True)
    with ThreadPoolExecutor(3) as p:
        acoes = [a for a in p.map(precos, vivas) if a]
    spy = Acao("SPY", yahoo("SPY", DE, ATE), [])
    conta = dict(lista=len(ciks), quando=quando, sem_codigo=sum(d[0] is None for d in dados), poucos_balancos=sum(bool(d[0]) and len(d[2]) < 4 for d in dados), sem_preco=len(vivas) - len(acoes),
                 com_tudo=len(acoes), balancos=sum(len(a.horas) for a in acoes))
    print(conta, flush=True)
    assert len(acoes) >= 380, "faltou empresa demais"
    return acoes, spy, conta


def analisar(acoes, spy):
    fortes, fracos = separar(surpresas(acoes, spy))
    ops = rodar(fortes)
    P = [(n, a, b) for n, a, b in PERIODOS]
    info = {"compras": [o for o in ops if o["lado"] > 0], "vendas": [o for o in ops if o["lado"] < 0], "contrario": rodar(fortes, -1), "fracos": rodar(fracos), "sem custo": rodar(fortes, custos=False), "custo medido": rodar(fortes, custos="medido")}
    return dict(eventos=len(fortes) + len(fracos), resultado=julgar(ops), dinheiro={n: dinheiro(ops, a, b) for n, a, b in P},
                informa={k: {n: medir(v, a, b) for n, a, b in P} for k, v in info.items()})


def principal():
    acoes, spy, conta = ler_tudo()
    out = dict(feito=int(time.time() * 1000), leitura=conta, **analisar(acoes, spy))
    print(json.dumps(out, ensure_ascii=False, indent=1))
    with open(os.path.join(AQUI, "docs", "balanco.json"), "w") as f:
        json.dump(out, f, ensure_ascii=False)


if __name__ == "__main__":
    principal()
