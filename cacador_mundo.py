"""Caçador, notas 9 e 10, em 22 mercados que ele nunca viu. Escrito em 30/12/2026, antes do resultado.

Por que este teste: em 3 índices ele ficou positivo (+0,16 risco por operação, 42% de acerto), quase igual às criptos, mas
com 65 operações em 13 anos. É pouco para dizer qualquer coisa. Aqui a pergunta é uma só, com todos os mercados juntos:
  8 índices (Dow, FTSE, CAC, Euro Stoxx, Nikkei, ASX, Hang Seng, Suíça), prata, cobre, Brent e WTI, e 10 pares de moedas.
Nasdaq, S&P, DAX e ouro ficam de fora, porque já foram vistos. A regra e a nota não mudam.
Estudo de 2012 a 2019, conferência de 2020 a 2024. 2025 e 2026 continuam guardados.
Passa com: lucro médio nos dois períodos, já com custos; certeza de 95% no estudo e 80% na conferência contra entrar a mercado em
outra hora do mesmo tipo (`mercados_hora.py`), por semanas; e pelo menos 60 e 20 operações.
Só informação: por grupo, por nota e compras contra vendas. E uma conferência do programa: o robô do ouro no ouro de 07/2022 a
12/2024, período em que o lucro dele já era conhecido por outra fonte de preço.
"""
import json
import os
import time

import mercados as M
import mercados_hora as H
import priceaction as P

C = lambda x: (x, x, .0002, .0001)
MERCADOS = {"USA30IDXUSD": ("Dow Jones", "Índices", C(.00005)), "GBRIDXGBP": ("FTSE", "Índices", C(.0001)), "FRAIDXEUR": ("CAC", "Índices", C(.0001)), "EUSIDXEUR": ("Euro Stoxx", "Índices", C(.0002)),
            "JPNIDXJPY": ("Nikkei", "Índices", C(.00015)), "AUSIDXAUD": ("ASX", "Índices", C(.0001)), "HKGIDXHKD": ("Hang Seng", "Índices", C(.0003)), "CHEIDXCHF": ("Suíça", "Índices", C(.00015)),
            "XAGUSD": ("Prata", "Matérias-primas", C(.0005)), "COPPERCMDUSD": ("Cobre", "Matérias-primas", C(.0004)), "BRENTCMDUSD": ("Brent", "Matérias-primas", C(.0003)), "LIGHTCMDUSD": ("WTI", "Matérias-primas", C(.0003)),
            **{c: (n, "Moedas", C(.00005)) for c, n in dict(EURUSD="Euro", GBPUSD="Libra", USDJPY="Iene", AUDUSD="Dólar australiano", USDCAD="Dólar canadense", USDCHF="Franco suíço", NZDUSD="Dólar neozelandês",
                                                               EURJPY="Euro/iene", GBPJPY="Libra/iene", EURGBP="Euro/libra").items()}}
PERIODOS = H.PERIODOS["Índices"]


def principal():
    from concurrent.futures import ProcessPoolExecutor
    import dukas
    base = {}
    for cod, (nome, _, _) in MERCADOS.items():
        s = [v for v in dukas.ler(cod) if v[0] < PERIODOS[-1][2]]
        print(f"{nome:18}{len(s):7} horas", time.strftime("de %Y-%m", time.gmtime(s[0][0] / 1000)) if s else "", flush=True)
        if len(s) > 24 * 260:
            base[cod] = s
    ouro = dukas.ler("XAUUSD")
    with ProcessPoolExecutor() as ex:
        feito = dict(zip(base, ex.map(H.operar, base.values(), [MERCADOS[c][2] for c in base])))
        au = ex.submit(H.operar, ouro, H.MERCADOS["XAUUSD"][2]).result()
    novo = [t for t in au["recuo"] if t["t"] >= M.ms("2022-07-01")]
    print("CONFERÊNCIA robô do ouro, 07/2022 em diante:", P.linha(novo), flush=True)
    ops = [dict(t, m=c) for c in feito for t in feito[c]["cacador"]]
    z = H.julgar(ops, PERIODOS)
    if z["veredito"] == "candidata":
        z["veredito"] = "passou"                                                         # uma tentativa só: não há conta de várias
    dentro = [t for t in ops if PERIODOS[0][1] <= t["t"] < PERIODOS[-1][2]]
    z["grupos"] = {g: P.linha([t for t in dentro if MERCADOS[t["m"]][1] == g]) for g in ("Índices", "Matérias-primas", "Moedas")}
    z["lados"] = {n: P.linha([t for t in dentro if t["lado"] == l]) for n, l in (("compras", 1), ("vendas", -1))}
    z["cada"] = {MERCADOS[c][0]: P.linha([t for t in dentro if t["m"] == c]) for c in feito}
    z["anos"] = {a: P.linha([t for t in dentro if time.gmtime(t["t"] / 1000).tm_year == a]) for a in range(2012, 2025)}
    rec = [t for c in feito for t in feito[c]["recuo"]]
    z["recuo_informacao"] = {n: P.linha([t for t in rec if a <= t["t"] < b]) for n, a, b in PERIODOS}
    for k, v in z.items():
        print(k, json.dumps(v, ensure_ascii=False), flush=True)
    with open(os.path.join(M.AQUI, "docs", "cacador_mundo.json"), "w", encoding="utf-8") as f:
        json.dump(dict(feito=int(time.time() * 1000), resultado=z, ouro_depois=P.linha(novo)), f, ensure_ascii=False)


if __name__ == "__main__":
    principal()
