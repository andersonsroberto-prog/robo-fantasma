"""O Kronos dá dinheiro? Mesma régua das outras regras. Escrito em 29/12/2026, antes de ver qualquer previsão.

Modelo: Kronos-small, sem treino adicional, com os ajustes padrão dos autores (temperatura 1, núcleo 0,9), 200 futuros.
Dados: o treino dele vai até junho de 2024, então o teste começa em 01/07/2024. 2026 fica guardado.
Previsões: uma por dia, na abertura do dia (UTC), para daqui a 24 horas, 3 dias e 7 dias, em 10 moedas.
Regras, duas por prazo, 6 no total:
  - Direção: compra se mais da metade dos futuros termina acima do preço atual, vende se menos da metade.
  - Vantagem: só entra se o Kronos discordar do replay em 10 pontos ou mais, para o lado do Kronos.
    O replay sorteia os próprios movimentos recentes da moeda. É a conta "edge" do vídeo que deu origem ao teste.
Execução: a mesma das regras lentas (stop a 3 ATR, taxa, escorregão e financiamento).
Passa quem lucrar no estudo (07/2024 a 06/2025) e na conferência (07 a 12/2025), vencer 95% dos sorteios no
estudo e 80% na conferência. Quem passar faz uma prova única em 2026.
Com 6 regras, a pura sorte aprovaria alguma em no máximo 1 de cada 17 pesquisas como esta.
"""
import glob
import json
import os
import sys
import time

import okx
import orbita as O
import pesquisa_nova as N
from motor import DIA

PERIODOS = [("estudo", "2024-07-01", "2025-07-01"), ("conferencia", "2025-07-01", "2026-01-01")]
MARGEM = .10
# colunas de cada previsão
T, PRECO, P, P10, P25, P50, P75, P90, RP, R10, R25, R50, R75, R90, REAL = range(15)
REGRAS = {"Direção": lambda x: N.sinal(round(x[P] - .5, 6)),
          "Vantagem": lambda x: N.sinal(x[P] - x[RP]) if abs(x[P] - x[RP]) >= MARGEM - 1e-9 else 0}


def acertos(linhas):
    """Quanto a previsão acerta, sem falar de dinheiro."""
    x = [v for v in linhas if v[REAL] is not None]
    if not x:
        return None
    n, sobe = len(x), sum(v[REAL] > 0 for v in x) / len(x)
    q = lambda f: round(sum(map(f, x)) / n, 4)
    forte = [v for v in x if abs(v[P] - .5) >= .1]
    return dict(n=n, direcao=q(lambda v: (v[P] > .5) == (v[REAL] > 0) if v[P] != .5 else .5), replay_direcao=q(lambda v: (v[RP] > .5) == (v[REAL] > 0)),
                maioria=round(max(sobe, 1 - sobe), 4), erro=q(lambda v: (v[P] - (v[REAL] > 0)) ** 2), erro_replay=q(lambda v: (v[RP] - (v[REAL] > 0)) ** 2),
                faixa=q(lambda v: v[P10] <= v[REAL] <= v[P90]), faixa_replay=q(lambda v: v[R10] <= v[REAL] <= v[R90]),
                fortes=len(forte), fortes_direcao=round(sum((v[P] > .5) == (v[REAL] > 0) for v in forte) / len(forte), 4) if forte else None,
                p_medio=q(lambda v: v[P]), subiu=round(sobe, 4))


def avaliar(base, prev, periodos):
    ds = {m: N.diario(s) for m, s in base.items()}
    visoes, regras = {}, []
    for nome in next(iter(prev.values())):
        por = {m: {x[T]: x for x in prev[m][nome]} for m in prev}
        visoes[nome] = {n: acertos([x for m in por for x in por[m].values() if a <= x[T] < b]) for n, a, b in periodos}
        for r, f in REGRAS.items():
            ops = []
            for m in base:
                alvo = [f(x) if (x := por[m].get(d[0] + DIA)) else 0 for d in ds[m]]
                ops += [dict(t, moeda=m) for t in N.segurar(ds[m], base[m], alvo, periodos[0][1])]
            ops = N.financiar(ops)
            x = dict(nome=f"{r}, {nome}", capital=O.C.capital * len(base), **{n: O.medir(ops, a, b) for n, a, b in periodos})
            x["bruto"] = {n: round(sum(t["res"] + t["custo"] for t in ops if a <= t["desde"] < b), 1) for n, a, b in periodos}
            x["aprovado"] = O.aprovado(x)
            regras.append(x)
    return dict(visoes=visoes, regras=regras)


def principal(pasta):
    from pesquisa import ler_com_limite
    from rodada import ms
    pr = [(n, ms(a), ms(b)) for n, a, b in PERIODOS]
    prev = {d["moeda"]: d["visoes"] for f in glob.glob(os.path.join(pasta, "**", "*.json"), recursive=True) for d in [json.load(open(f))]}
    assert sorted(prev) == sorted(okx.MOEDAS), f"faltam moedas: {set(okx.MOEDAS) - set(prev)}"
    base = {m: okx.candles(m, ms("2024-05-01"), pr[-1][2], ler_com_limite, "4H", 0, True) for m in okx.MOEDAS}
    r = avaliar(base, prev, pr)
    for n, v in r["visoes"].items():
        print(n, json.dumps(v))
    for x in r["regras"]:
        print(f"{x['nome']:22}", {n: x[n] for n, *_ in PERIODOS}, "bruto", x["bruto"], "APROVADA" if x["aprovado"] else "")
    json.dump(dict(feito=int(time.time() * 1000), modelo="Kronos-small", futuros=200, moedas=len(prev), **r), open(os.path.join(O.AQUI, "docs", "kronos.json"), "w", encoding="utf-8"), ensure_ascii=False)


if __name__ == "__main__":
    principal(sys.argv[1])
