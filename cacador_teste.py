"""Quanto maior a nota, mais a entrada acerta? Escrito antes do resultado, em 30/12/2026.

20 criptos com contrato antigo na OKX (as 10 de sempre e mais 10 fixadas aqui), estudo de 2021 a 2024 e conferência em 2025.
O ouro entra como informação, com os custos da Pepperstone. 2026 das criptos continua guardado.
Régua das "perfeitas" (nota 9 ou 10): lucro nos dois períodos, vencer 95% dos sorteios no estudo e 80% na conferência.
Ao lado: o resultado por nota, e a parte das escolhas ao acaso, com o mesmo número de entradas, que as perfeitas vencem.
"""
import json
import os
import random
import time

import cacador as C
import okx
import orbita as O
import repique_limite as L

MAIS = ["DOT", "UNI", "ATOM", "ETC", "TRX", "FIL", "AAVE", "XLM", "ALGO", "CRV"]
GRUPOS = [("3 a 6", 3, 6), ("7 e 8", 7, 8), ("9 e 10", 9, 10)]


def linha(ops):
    n = len(ops)
    return dict(n=n, acerto=round(sum(t["res"] > 0 for t in ops) / n, 3), media=round(sum(t["res"] / t["risco"] for t in ops) / n, 3), liquido=round(sum(t["res"] for t in ops), 1),
                custo=round(sum(t["custo"] / t["risco"] for t in ops) / n, 3)) if n else dict(n=0)


def retrato(ops, a, b):
    x = [t for t in ops if a <= t["desde"] < b]
    r = [t["res"] / t["risco"] for t in x]
    out = dict(notas={str(k): linha([t for t in x if t["nota"] == k]) for k in range(3, 11)}, grupos={g: linha([t for t in x if i <= t["nota"] <= j]) for g, i, j in GRUPOS}, todas=linha(x))
    boas = [t["res"] / t["risco"] for t in x if t["nota"] >= C.PERFEITA]
    if len(boas) >= 5:
        g, m = random.Random(7), sum(boas) / len(boas)
        out["vence_escolha_ao_acaso"] = round(sum(sum(g.sample(r, len(boas))) / len(boas) < m for _ in range(4000)) / 4000, 3)
    out["marcas"] = [[linha([t for t in x if t["pontos"][k] == z]) for z in (1, 0)] for k in range(3, 10)]
    return out


def pesquisar(base, custo, pr, real):
    todas = [dict(t, moeda=m) for m, s in base.items() for t in C.entradas(s, custo, 0, real)]
    boas = [dict(t, moeda=m) for m, s in base.items() for t in C.fila([t for t in C.entradas(s, custo, C.PERFEITA, real)])]
    x = dict({n: O.medir(boas, a, b) for n, a, b in pr})
    return dict(perfeitas=x, aprovado=O.aprovado(x), **{"por_nota_" + n: retrato(todas, a, b) for n, a, b in pr})


def principal():
    from concurrent.futures import ThreadPoolExecutor
    import pesquisa_nova as N
    from pesquisa import ler_com_limite
    from rodada import ms
    pr = [(n, ms(a), ms(b)) for n, a, b in N.PERIODOS]
    ouro = okx.candles("XAUT-USDT", ms("2022-01-01"), ms("2026-12-30"), ler_com_limite, "1H", 0, True)
    saida = dict(feito=int(time.time() * 1000), nomes=C.NOMES, ouro=retrato(C.entradas(ouro, L.CUSTOS["Pepperstone"]), 0, 9e15))
    print("OURO", json.dumps({k: saida["ouro"][k] for k in ("grupos", "todas")}), saida["ouro"].get("vence_escolha_ao_acaso"), flush=True)
    moedas = okx.MOEDAS + MAIS
    with ThreadPoolExecutor(6) as ex:
        base = dict(zip(moedas, ex.map(lambda m: okx.candles(m, ms("2020-11-01"), pr[-1][2], ler_com_limite, "1H", 0, True), moedas)))
    print("DADOS", {m: (len(s), time.strftime("%Y-%m", time.gmtime(s[0][0] / 1000)) if s else None) for m, s in base.items()}, flush=True)
    base = {m: s for m, s in base.items() if len(s) > 24 * 200}
    for q in ("Cripto, Bybit", "Sem custo"):
        # a marca "custo leve" usa sempre o custo real; sem custo, muda só a conta do dinheiro
        x = saida[q] = pesquisar(base, L.CUSTOS[q], pr, L.CUSTOS["Cripto, Bybit"])
        print("CACADOR", q, json.dumps(dict(perfeitas=x["perfeitas"], aprovado=x["aprovado"])), flush=True)
        for n, _, _ in pr:
            y = x["por_nota_" + n]
            print(" ", n, "todas", y["todas"], "| escolha ao acaso", y.get("vence_escolha_ao_acaso"), flush=True)
            for k, v in list(y["grupos"].items()) + list(y["notas"].items()):
                print("    nota", k, v, flush=True)
            for k, v in zip(C.NOMES[3:], y["marcas"]):
                print("    marca", k, "com", v[0], "sem", v[1], flush=True)
    with open(os.path.join(O.AQUI, "docs", "cacador_teste.json"), "w", encoding="utf-8") as f:
        json.dump(saida, f, ensure_ascii=False)


if __name__ == "__main__":
    principal()
