"""E se o stop fosse um pouco mais largo? Pergunta do Anderson, em 30/12/2026.

Mesma regra de repique_limite.py, mudando só o tamanho do stop. O risco em dinheiro é sempre 1% da conta, então com
stop maior a posição fica menor. Dois jeitos: o alvo fica parado onde estava, ou anda junto e continua em 2 vezes o stop.
É exploração em dados já vistos: serve para entender, não para aprovar o melhor número da tabela.
"""
import json
import os
import time

import okx
import orbita as O
import repique as R
import repique_limite as L

LARGURAS = (.75, 1.0, 1.25, 1.5, 2.0, 3.0)


def tabela(series, de, ate, custo):
    out = {}
    for jeito, alvo in (("alvo parado", 2.0), ("alvo junto", None)):
        for w in LARGURAS:
            ops = [t for s in series for t in L.limite(s, max(de, s[0][0]), custo, w, alvo) if de <= t["desde"] < ate]
            for nome, z in (("vendas", -1), ("compras", 1)):
                x = [t for t in ops if t["lado"] == z]
                out.setdefault(nome, {}).setdefault(jeito, {})[str(w)] = dict(n=len(x), acerto=round(sum(t["res"] > 0 for t in x) / len(x), 3), liquido=round(sum(t["res"] for t in x), 1),
                                                                            por_operacao=round(sum(t["res"] / t["risco"] for t in x) / len(x), 3)) if x else dict(n=0)
    return out


def principal():
    from concurrent.futures import ThreadPoolExecutor
    from pesquisa import ler_com_limite
    from rodada import ms
    saida = dict(ouro={})
    for i in ("XAUT-USDT", "XAU-USDT-SWAP"):
        s = okx.candles(i, ms("2022-01-01"), ms("2026-12-30") + 14 * R.H1, ler_com_limite, "1H", 0)
        saida["ouro"][i] = tabela([s], 0, 9e15, L.CUSTOS["Pepperstone"])
        print("OURO", i, json.dumps(saida["ouro"][i]), flush=True)
    with ThreadPoolExecutor(5) as ex:
        base = list(ex.map(lambda m: okx.candles(m, ms("2020-11-01"), ms("2026-01-01"), ler_com_limite, "1H", 0), okx.MOEDAS))
    saida["cripto"] = tabela(base, ms("2021-01-01"), ms("2026-01-01"), L.CUSTOS["Cripto, Bybit"])
    print("CRIPTO", json.dumps(saida["cripto"]), flush=True)
    json.dump(dict(feito=int(time.time() * 1000), larguras=LARGURAS, **saida), open(os.path.join(O.AQUI, "docs", "repique_stop.json"), "w", encoding="utf-8"), ensure_ascii=False)


if __name__ == "__main__":
    principal()
