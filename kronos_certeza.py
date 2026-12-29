"""E se o robô só entrar quando o Kronos tiver quase certeza? Ideia do Anderson, em 29/12/2026.

Escrito antes de olhar as previsões por esse ângulo. Usa as mesmas previsões e a mesma régua do teste do Kronos.
Regra "Certeza", uma por prazo: compra se 95% ou mais dos futuros sobem, vende se 95% ou mais caem, e segura
pelo prazo da previsão. Uma nova certeza renova o prazo ou vira a mão. Stop a 3 ATR, taxa e financiamento.
Passa quem lucrar nos dois períodos, vencer 95% dos sorteios no estudo e 80% na conferência. 2026 segue guardado.
"""
import glob
import json
import os
import sys
import time

import okx
import orbita as O
import pesquisa_nova as N
from kronos_teste import P, PERIODOS, REAL, T
from motor import DIA

CERTO = .95
DIAS = {"24 horas": 1, "3 dias": 3, "7 dias": 7}


def lado(p):
    return 1 if p >= CERTO - 1e-9 else -1 if p <= 1 - CERTO + 1e-9 else 0


def alvo(d, por, dias):
    """Lado de cada dia: o da última certeza, enquanto ela estiver dentro do prazo."""
    out, s, ate = [], 0, 0
    for v in d:
        quando = v[0] + DIA
        novo = lado(por[quando][P]) if quando in por else 0
        if novo:
            s, ate = novo, quando + dias * DIA
        out.append(s if quando < ate else 0)
    return out


def acerto(linhas, corte):
    x = [v for v in linhas if v[REAL] is not None and (v[P] >= corte - 1e-9 or v[P] <= 1 - corte + 1e-9)]
    if not x:
        return dict(n=0)
    s = [1 if v[P] > .5 else -1 for v in x]
    return dict(n=len(x), certo=round(sum(a * v[REAL] > 0 for a, v in zip(s, x)) / len(x), 4), ganho=round(sum(a * v[REAL] for a, v in zip(s, x)) / len(x), 5))


def avaliar(base, prev, periodos):
    ds, regras, tabela = {m: N.diario(s) for m, s in base.items()}, [], {}
    for z, dias in DIAS.items():
        if z not in next(iter(prev.values())):
            continue
        todas = [x for m in prev for x in prev[m][z]]
        tabela[z] = dict(todas={str(c): acerto(todas, c) for c in (.5, .8, .9, .95, .99)}, xrp={str(c): acerto(prev.get("XRP", {}).get(z, []), c) for c in (.95, .99)},
                         sobe=acerto([v for v in todas if v[P] > .5], .95), cai=acerto([v for v in todas if v[P] < .5], .95))
        ops = []
        for m in base:
            por = {x[T]: x for x in prev[m][z]}
            ops += [dict(t, moeda=m) for t in N.segurar(ds[m], base[m], alvo(ds[m], por, dias), periodos[0][1])]
        ops = N.financiar(ops)
        x = dict(nome=f"Certeza, {z}", capital=O.C.capital * len(base), **{n: O.medir(ops, a, b) for n, a, b in periodos})
        x["bruto"] = {n: round(sum(t["res"] + t["custo"] for t in ops if a <= t["desde"] < b), 1) for n, a, b in periodos}
        x["xrp"] = round(sum(t["res"] for t in ops if t["moeda"] == "XRP"), 1)
        x["aprovado"] = O.aprovado(x)
        regras.append(x)
    return dict(acertos=tabela, regras=regras)


def principal(pasta):
    from pesquisa import ler_com_limite
    from rodada import ms
    pr = [(n, ms(a), ms(b)) for n, a, b in PERIODOS]
    prev = {d["moeda"]: d["visoes"] for f in glob.glob(os.path.join(pasta, "**", "*.json"), recursive=True) for d in [json.load(open(f))]}
    assert sorted(prev) == sorted(okx.MOEDAS)
    base = {m: okx.candles(m, ms("2024-05-01"), pr[-1][2], ler_com_limite, "4H", 0, True) for m in okx.MOEDAS}
    r = avaliar(base, prev, pr)
    for z, t in r["acertos"].items():
        print(z, json.dumps(t))
    for x in r["regras"]:
        print(x["nome"], json.dumps(x))
    json.dump(dict(feito=int(time.time() * 1000), corte=CERTO, **r), open(os.path.join(O.AQUI, "docs", "kronos_certeza.json"), "w", encoding="utf-8"), ensure_ascii=False)


if __name__ == "__main__":
    principal(sys.argv[1])
