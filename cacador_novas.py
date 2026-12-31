"""O Caçador em moedas que ele nunca viu, com o financiamento que foi pago de verdade. Escrito em 31/12/2026, antes de ver o resultado.

O Anderson aprovou o teste e desconfiou da taxa, com razão: os testes cobravam 0,03% por dia dos dois lados. Na vida real um lado paga ao outro.
Aqui entra cada pagamento da época, na hora em que foi feito, e quem está vendido recebe quando a taxa é positiva.

Moedas: todas as que já tinham contrato na Binance em janeiro de 2021, inclusive as que morreram, menos as 20 em que o Caçador já foi testado.
Assim ninguém é escolhido por ter dado certo. Candles de 1 hora e financiamento do arquivo público da Binance, de 11/2020 a 12/2025.
A regra é a do `cacador.py`, sem nenhuma mudança: nota 9 ou 10, entrada na abertura seguinte, alvo de 2 vezes o risco, prazo de 7 dias.
A nota também não muda: a marca "custo leve" segue com a conta antiga. A carteira é a do robô ao vivo: uma por moeda, no máximo 5 de uma vez.
Custos: taxa da OKX (0,05% a mercado e 0,02% na ordem do alvo), escorregão de 0,05% por ponta e 0,15% no stop, mais que nos testes antigos,
porque estas moedas têm menos volume. Financiamento real.

Régua, uma tentativa, estudo de 2021 a 2024 e conferência em 2025:
  1. lucro médio por operação nos dois períodos
  2. certeza de 95% no estudo e 80% na conferência, trocando o sinal de blocos de 28 dias (a mesma conta dos 87% das 20 moedas)
  3. pelo menos 100 operações no estudo e 20 na conferência
  Quem passa vira candidata: vai para a conta fantasma por 90 dias, e 2026 continua guardado para a prova final.
Só informação, sem aprovar: as 20 moedas antigas com a conta antiga e com a corrigida, as 80 juntas, compras e vendas, notas menores e sem custo.
Dinheiro: o plano de 31/12, em `balanco.dinheiro`: 5.000, 3% do saldo por operação, reinvestindo, soma das posições até 2 vezes o saldo, desliga em 3.000.
"""
import json
import os
import time
from bisect import bisect_right
from concurrent.futures import ThreadPoolExecutor

import numpy as np

import balanco as B
import cacador as C
import carteira as K
import erros as E
import okx
import pesquisa_nova as N
import repique_limite as L
from cacador_teste import MAIS
from financiamento import VISAO, contratos_de, linhas, ms, tempo
from ouro import saiu

AQUI = os.path.dirname(os.path.abspath(__file__))
ANTIGO = L.CUSTOS["Cripto, Bybit"]                         # a nota usa sempre este
NOVO = (.0002, .0005, .0015, .0005)                        # alvo, a mercado, escorregão no stop, escorregão a mercado
PERIODOS = [("estudo", ms(2021), ms(2025)), ("conferencia", ms(2025), ms(2026))]
VELHAS = [m + "USDT" for m in okx.MOEDAS + MAIS]


def baixar(simbolo):
    meses = [f"{a}-{m:02d}" for a in range(2020, 2026) for m in range(1, 13) if (a, m) >= (2020, 11)]
    c = {tempo(r[0]): [tempo(r[0])] + [float(x) for x in r[1:6]] for m in meses for r in linhas(f"{VISAO}futures/um/monthly/klines/{simbolo}/1h/{simbolo}-1h-{m}.zip")}
    f = sorted((tempo(r[0]), float(r[2])) for m in meses for r in linhas(f"{VISAO}futures/um/monthly/fundingRate/{simbolo}/{simbolo}-fundingRate-{m}.zip"))
    return simbolo, [c[t] for t in sorted(c) if c[t][4] > 0], f


class Taxas:
    """Soma do financiamento pago por quem está comprado entre duas horas."""

    def __init__(self, f):
        self.t = [x[0] - x[0] % 60000 for x in f]
        self.s = np.concatenate([[0], np.cumsum([x[1] for x in f])]) if f else np.zeros(1)

    def entre(self, a, b):
        return float(self.s[bisect_right(self.t, b)] - self.s[bisect_right(self.t, a)])


def sem_financiamento(f, *a, **q):
    """Roda `f` sem o financiamento estimado, para somar o real depois."""
    antes, N.FINANC_DIA = N.FINANC_DIA, 0
    try:
        return f(*a, **q)
    finally:
        N.FINANC_DIA = antes


def entradas(s, f, custo, real=True):
    """As entradas do Caçador, com o financiamento de verdade (real) ou com o estimado de antes."""
    if not real:
        return C.entradas(s, custo, 0, ANTIGO)
    tx, ops = Taxas(f), sem_financiamento(C.entradas, s, custo, 0, ANTIGO)
    for t in ops:
        pago = t["lado"] * tx.entre(t["desde"], t["ate"]) * t["qtd"] * t["entrada"]
        t["financ"] = pago / t["risco"]
        t["res"] -= pago
        t["custo"] += pago
    return ops


def juntar(base, custo, real=True):
    out = []
    for m, (s, f) in base.items():
        for t in entradas(s, f, custo, real):
            t.update(ativo=m, r=t["res"] / t["risco"], ate=saiu(t))
            if PERIODOS[0][1] <= t["desde"] and t["ate"] < PERIODOS[-1][2]:
                out.append(t)
    return out


def medir(ops, a, b):
    x = [t for t in ops if a <= t["desde"] < b]
    if not x:
        return dict(n=0, media=0.0, certeza=0.0)
    r = [t["r"] for t in x]
    return dict(n=len(x), acerto=round(float(np.mean([v > 0 for v in r])), 4), media=round(float(np.mean(r)), 4), certeza=round(E.certeza(r, [t["desde"] for t in x], 28), 4),
                custo=round(float(np.mean([t["custo"] / t["risco"] for t in x])), 4), financ=round(float(np.mean([t.get("financ", 0) for t in x])), 4),
                anos={str(y): [len(q), round(float(np.mean(q)), 4)] for y in range(2021, 2026) if (q := [t["r"] for t in x if time.gmtime(t["desde"] / 1000).tm_year == y])})


def periodos(ops):
    return {n: medir(ops, a, b) for n, a, b in PERIODOS + [("tudo", PERIODOS[0][1], PERIODOS[-1][2])]}


def carteira(todas, serve=lambda t: t["nota"] >= C.PERFEITA):
    return K.escolher(todas, serve)[0]


def candidata(z):
    ok = lambda p, c, n: p["media"] > 0 and p["certeza"] >= c and p["n"] >= n
    return ok(z["estudo"], .95, 100) and ok(z["conferencia"], .80, 20)


def dinheiro(todas):
    ops = sorted((dict(t=t["desde"], fim=t["ate"], r=t["r"], d=t["risco"] / t["qtd"] / t["entrada"], acao=t["ativo"], nota=t["nota"]) for t in todas if t["nota"] >= C.PERFEITA),
                 key=lambda o: (o["t"], -o["nota"], o["acao"]))
    return {n: B.dinheiro(ops, a, b) for n, a, b in PERIODOS + [("tudo", PERIODOS[0][1], PERIODOS[-1][2])]}


def analisar(novas, velhas):
    todas = juntar(novas, NOVO)
    z = periodos(carteira(todas))
    v_antes, v_certo = juntar(velhas, ANTIGO, False), juntar(velhas, ANTIGO)
    info = {"20 antigas, conta antiga": carteira(v_antes), "20 antigas, financiamento real": carteira(v_certo), "novas, conta antiga": carteira(juntar(novas, ANTIGO, False)),
            "80 juntas, financiamento real": carteira(todas + juntar(velhas, NOVO)), "novas, compras": [t for t in carteira(todas) if t["lado"] > 0], "novas, vendas": [t for t in carteira(todas) if t["lado"] < 0],
            "novas, sem limite de 5": K.escolher(todas, lambda t: t["nota"] >= C.PERFEITA, 999)[0], "novas, nota 7 e 8": carteira(todas, lambda t: 7 <= t["nota"] <= 8), "novas, sem custo": carteira(juntar({m: (s, []) for m, (s, _) in novas.items()}, L.CUSTOS["Sem custo"]))}
    return dict(resultado=z, candidata=candidata(z), dinheiro=dinheiro(todas), informa={k: periodos(v) for k, v in info.items()})


def principal():
    nomes = contratos_de("2021-01")
    assert len(nomes) > 60 and all(v in nomes for v in VELHAS), "a lista de janeiro de 2021 não veio como se esperava"
    with ThreadPoolExecutor(16) as p:
        dados = {m: (s, f) for m, s, f in p.map(baixar, nomes)}
    curtas = [m for m, (s, f) in dados.items() if len(s) < 24 * 60 or not f]
    dados = {m: x for m, x in dados.items() if m not in curtas}
    novas, velhas = {m: x for m, x in dados.items() if m not in VELHAS}, {m: x for m, x in dados.items() if m in VELHAS}
    acabou = [m for m, (s, _) in novas.items() if s[-1][0] < ms(2025, 12)]
    print(len(novas), "moedas novas:", " ".join(sorted(novas)), "| deixaram de existir:", len(acabou), "| curtas demais:", curtas, "| antigas:", len(velhas), flush=True)
    out = dict(feito=int(time.time() * 1000), novas=sorted(novas), acabaram=acabou, curtas=curtas, **analisar(novas, velhas))
    print(json.dumps(out, ensure_ascii=False, indent=1))
    with open(os.path.join(AQUI, "docs", "cacador_novas.json"), "w") as f:
        json.dump(out, f, ensure_ascii=False)


if __name__ == "__main__":
    principal()
