"""Segunda pesquisa: regras lentas, que decidem por dia ou por semana e por isso pagam pouca taxa.

Escrito antes de ver qualquer resultado:
  - 9 candidatas com parâmetros de livro, sem ajuste nenhum
  - estudo em 2021 a 2024, conferência em 2025; 2026 continua guardado
  - passa quem lucrar nos dois períodos, vencer 95% dos sorteios no estudo e 80% em 2025
  - com 9 candidatas, a pura sorte aprovaria menos de uma em dez pesquisas como esta
Custos: 0,05% por ordem, escorregão do motor da Órbita e 0,03% ao dia de financiamento nos dois lados.
"""
import json
import os
import sys
import time

import okx
import orbita as O
from motor import DIA

H4 = 4 * 3600 * 1000
FINANC_DIA = 0.0003
VELHAS = ["BTC", "ETH", "SOL", "XRP", "LTC"]                      # moedas em que a Pulso já foi vista
PERIODOS = [("estudo", "2021-01-01", "2025-01-01"), ("conferencia", "2025-01-01", "2026-01-01")]


def diario(s):
    g = {}
    for v in s:
        g.setdefault(v[0] - v[0] % DIA, []).append(v)
    return [[t, x[0][1], max(v[2] for v in x), min(v[3] for v in x), x[-1][4], sum(v[5] for v in x)] for t, x in sorted(g.items()) if len(x) == 6]


def atr(d, i, n=14):
    return sum(max(d[k][2] - d[k][3], abs(d[k][2] - d[k - 1][4]), abs(d[k][3] - d[k - 1][4])) for k in range(i - n + 1, i + 1)) / n


def sinal(x):
    return (x > 0) - (x < 0)


def semanal(d, f):
    """Decide no fechamento de domingo (UTC) e mantém a semana toda."""
    out, s = [], 0
    for i, v in enumerate(d):
        if (v[0] // DIA + 4) % 7 == 0:
            s = f(i)
        out.append(s)
    return out


def momento(dias):
    def f(ds):
        return {m: semanal(d, lambda i, d=d: sinal(d[i][4] / d[i - dias][4] - 1) if i >= max(dias, 20) else 0) for m, d in ds.items()}
    return f


def relativa(dias, lado, quantas=3):
    """Compra as `quantas` mais fortes e vende as mais fracas (lado=1), ou o contrário (lado=-1)."""
    def f(ds):
        onde = {m: {v[0]: i for i, v in enumerate(d)} for m, d in ds.items()}

        def nota(m, t):
            i = onde[m].get(t)
            return ds[m][i][4] / ds[m][i - dias][4] - 1 if i is not None and i >= max(dias, 20) else None

        def fila(t):
            x = sorted((n, m) for m in ds if (n := nota(m, t)) is not None)
            return {} if len(x) < 2 * quantas else {**{m: -lado for _, m in x[:quantas]}, **{m: lado for _, m in x[-quantas:]}}
        return {m: semanal(d, lambda i, m=m, d=d: fila(d[i][0]).get(m, 0)) for m, d in ds.items()}
    return f


def canal(entra, sai):
    def f(ds):
        out = {}
        for m, d in ds.items():
            p, r = 0, []
            for i, v in enumerate(d):
                if i >= max(entra, 20):
                    c = v[4]
                    if p and p * (c - (min(x[3] for x in d[i - sai:i]) if p > 0 else max(x[2] for x in d[i - sai:i]))) < 0:
                        p = 0
                    if not p:
                        p = 1 if c > max(x[2] for x in d[i - entra:i]) else -1 if c < min(x[3] for x in d[i - entra:i]) else 0
                r.append(p)
            out[m] = r
        return out
    return f


def medias(a, b):
    def f(ds):
        return {m: [sinal(sum(x[4] for x in d[i - a + 1:i + 1]) / a - sum(x[4] for x in d[i - b + 1:i + 1]) / b) if i >= b else 0 for i in range(len(d))] for m, d in ds.items()}
    return f


CANDIDATAS = [
    ("Pulso de 1 dia, 10 moedas", None, None),
    ("Pulso de 1 dia, 5 moedas novas", None, "novas"),
    ("Momento de 28 dias", momento(28), None),
    ("Momento de 90 dias", momento(90), None),
    ("Força relativa de 28 dias", relativa(28, 1), None),
    ("Volta das mais fracas em 7 dias", relativa(7, -1), None),
    ("Canal de 20 dias", canal(20, 10), None),
    ("Canal de 55 dias", canal(55, 20), None),
    ("Média de 20 contra 100 dias", medias(20, 100), None),
]


def segurar(d, base, alvo, inicio, c=O.C, vivo=False):
    """Mantém o lado enquanto a regra mandar, com stop a 3 ATR. Depois do stop, espera a regra mudar.

    Na pesquisa devolve as operações. Ao vivo devolve também a posição aberta e a situação do robô.
    """
    onde = {v[0]: k for k, v in enumerate(base)}
    ops, i, n = [], 20, len(d)
    pos = pend = None
    estado = "procurando"
    while i < (n if vivo else n - 1):
        s = alvo[i]
        if not s or d[i][0] + DIA < inicio:
            i += 1
            continue
        k = next((k for k in range(i + 1, n) if alvo[k] != s), None)
        k0, dist = onde.get(d[i][0] + DIA), 3 * atr(d, i)
        if k0 is None and vivo and i == n - 1:
            pend, estado = dict(lado=s, dist=dist), "saindo" if pos else "entrando"   # virada: sai e entra na mesma abertura
            break
        if k0 is not None:
            # na pesquisa, quem ainda está aberto no fim dos preços é fechado ali: descartar jogaria fora justo as que estão ganhando
            t_fim = d[k][0] + DIA if k is not None else None
            if not vivo:
                t_fim = min(t_fim or base[-1][0], base[-1][0])
            t, o = (O.simular(base, k0, x, dist, 1e9, t_fim, c) for x in (s, -s))
            t["oposto"] = o.get("res")
            t["dias_oposto"] = (o.get("ate", 0) - o["desde"]) / DIA
            t["gemea"] = o
            if "res" in t:
                ops.append(t)
                estado = "espera" if k is None else "procurando"
            elif vivo:
                pos, estado = t, "saindo" if t_fim is not None else "comprado" if s > 0 else "vendido"
        if k is None:
            break
        i = k
    return dict(ops=ops, pos=pos, pend=pend, estado=estado) if vivo else ops


def financiar(ops):
    for t in ops:
        dia = t["qtd"] * t["entrada"] * FINANC_DIA
        t["res"] -= dia * (t["ate"] - t["desde"]) / DIA
        t["custo"] += dia * (t["ate"] - t["desde"]) / DIA
        if t["oposto"] is not None:
            t["oposto"] -= dia * t.get("dias_oposto", (t["ate"] - t["desde"]) / DIA)
    return ops


def pesquisar(base, periodos):
    ds = {m: diario(s) for m, s in base.items()}
    sin = {m: O.sinais(d) for m, d in ds.items()}
    out = []
    for nome, f, grupo in CANDIDATAS:
        ms_ = [m for m in base if not (grupo == "novas" and m in VELHAS)]
        if f is None:
            ops = [t for m in ms_ for t in O.operar(ds[m], sin[m], 6, DIA, periodos[0][1], base[m], travar=False, rotulo=m)["ops"]]
        else:
            alvo = f({m: ds[m] for m in ms_})
            ops = [t for m in ms_ for t in segurar(ds[m], base[m], alvo[m], periodos[0][1])]
        ops = financiar(ops)
        x = dict(nome=nome, moedas=len(ms_), capital=O.C.capital * len(ms_), **{n: O.medir(ops, a, b) for n, a, b in periodos})
        x["aprovado"] = O.aprovado(x)
        x["anos"] = {str(a): round(sum(t["res"] for t in ops if time.gmtime(t["desde"] / 1000).tm_year == a), 1) for a in range(2021, 2026)}
        out.append(x)
        print(f"{nome:33}", " | ".join(f"{n[:5]} {100 * x[n]['resultado'] / x['capital']:6.1f}% ops {x[n]['operacoes']:4} acerto {x[n]['acerto']} custos {x[n]['custos']:6.0f} queda {x[n]['queda']:6.0f} vence {x[n]['vence']}" for n, _, _ in periodos), x["anos"], "PASSOU" if x["aprovado"] else "", flush=True)
    return out


def principal():
    from concurrent.futures import ThreadPoolExecutor
    from pesquisa import ler_com_limite
    from rodada import ms
    pr = [(n, ms(a), ms(b)) for n, a, b in PERIODOS]
    with ThreadPoolExecutor(5) as ex:
        base = dict(zip(okx.MOEDAS, ex.map(lambda m: okx.candles(m, ms("2020-08-01"), pr[-1][2], ler_com_limite, "4H", 0, True), okx.MOEDAS)))
    for m, s in base.items():
        print(m, len(s), time.strftime("%Y-%m-%d", time.gmtime(s[0][0] / 1000)), "faltam", sum((b[0] - a[0]) // H4 - 1 for a, b in zip(s, s[1:])), flush=True)
    r = pesquisar(base, pr)
    with open(os.path.join(O.AQUI, "docs", "regras_novas.json"), "w", encoding="utf-8") as f:
        json.dump(dict(feito=int(time.time() * 1000), candidatas=r), f, ensure_ascii=False)
    print("aprovadas:", [x["nome"] for x in r if x["aprovado"]] or "nenhuma")


def prova_final():
    """Prova única com 2026, guardado desde o começo. Régua escrita antes de rodar, igual à de 2025:
    lucro acima de zero e pelo menos 80% dos sorteios vencidos. Vale só para a regra que passou."""
    from concurrent.futures import ThreadPoolExecutor
    from pesquisa import ler_com_limite
    from rodada import ms
    arq = os.path.join(O.AQUI, "docs", "prova_2026.json")
    if os.path.exists(arq):
        raise SystemExit("A prova de 2026 já foi feita. Repetir com outra regra estragaria o teste.")
    de, ate = ms("2026-01-01"), ms("2026-12-28")
    with ThreadPoolExecutor(5) as ex:
        base = dict(zip(okx.MOEDAS, ex.map(lambda m: okx.candles(m, ms("2025-09-01"), ate, ler_com_limite, "4H", 0, True), okx.MOEDAS)))
    ds = {m: diario(s) for m, s in base.items()}
    alvo = momento(28)(ds)
    ops = financiar([dict(t, moeda=m) for m in ds for t in segurar(ds[m], base[m], alvo[m], de)])
    x = O.medir(ops, de, ate)
    por = {m: round(sum(t["res"] for t in ops if t["moeda"] == m), 1) for m in ds}
    lado = {n: round(sum(t["res"] for t in ops if t["lado"] == v), 1) for n, v in (("compras", 1), ("vendas", -1))}
    mes = {}
    for t in ops:
        k = time.strftime("%m", time.gmtime(t["ate"] / 1000))
        mes[k] = round(mes.get(k, 0) + t["res"], 1)
    out = dict(regra="Momento de 28 dias", feito=int(time.time() * 1000), capital=O.C.capital * len(ds), **x, passou=x["resultado"] > 0 and (x["vence"] or 0) >= O.VENCE_CONFERENCIA,
               moedas=por, lados=lado, meses=dict(sorted(mes.items())))
    json.dump(out, open(arq, "w", encoding="utf-8"), ensure_ascii=False)
    print("PROVA", json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    prova_final() if "final" in sys.argv[1:] else principal()
