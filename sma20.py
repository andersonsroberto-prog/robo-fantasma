"""Média de 20 no gráfico de 1 hora, sempre posicionado. Regra do Anderson, escrita em 31/12/2026, antes de ver qualquer resultado.

Palavras dele: "Preço acima da SMA de 20 long. Preço abaixo da SMA de 20 short. Encerra a posição quando o preço inverter a ordem."
Como regra exata: candle de 1 hora que FECHA acima da média simples de 20 fechamentos, comprado; abaixo, vendido; igual, fica como está.
A troca é na abertura do candle seguinte: fecha uma posição e abre a contrária. Sem stop e sem alvo, porque ele não pediu.

Duas provas, cada uma com a sua resposta (são duas tentativas):
  Criptos: todas as que já tinham contrato na Binance em janeiro de 2021, inclusive as que morreram. 0,05% de taxa e 0,05% de escorregão
           por ponta, e o financiamento que foi pago na época.
  Ouro à vista (Dukascopy), custo da Pepperstone Razor: 0,0025% de comissão e 0,01% de meio spread por ponta, 0,03% por dia de financiamento.
Régua: estudo de 2021 a 2024, conferência em 2025, 2026 guardado. O resultado é em % da posição, por operação, já com custos:
  1. lucro médio nos dois períodos
  2. certeza de 95% no estudo e 80% na conferência, trocando o sinal de blocos de 28 dias
Só informação: Bitcoin sozinho com escorregão menor (0,02%), compras, vendas, sem custo, e os dias de 22 a 31/12/2026 que ele marcou no Bitcoin.
Dinheiro: 5.000, posição do tamanho do saldo, sem alavancagem, tudo reinvestido.
"""
import json
import os
import time

import numpy as np

import cacador_novas as V
import erros as E

AQUI = os.path.dirname(os.path.abspath(__file__))
N, DIA = 20, 86400000
CRIPTO, BTC, OURO, ZERO = (.0005, .0005), (.0005, .0002), (.000025, .0001), (0.0, 0.0)          # taxa e escorregão por ponta


def lados(f):
    """Lado que cada fechamento manda ter: 1, -1, ou 0 antes de haver média."""
    f = np.asarray(f, dtype=float)
    m = np.convolve(f, np.ones(N) / N, "valid")
    out = np.zeros(len(f), dtype=int)
    folga = f[N - 1:] * 1e-12
    out[N - 1:] = np.where(f[N - 1:] > m + folga, 1, np.where(f[N - 1:] < m - folga, -1, 0))
    for i in range(N, len(out)):
        if out[i] == 0:
            out[i] = out[i - 1]
    return out


def operar(s, custo, f=(), por_dia=0.0):
    """Uma operação por troca de lado. A última fecha no último preço."""
    taxa, desliza = custo
    x, tx, ops = lados([v[4] for v in s]), V.Taxas(list(f)), []
    trocas = [i + 1 for i in range(N - 1, len(s) - 1) if x[i] and x[i] != x[i - 1]]
    for a, b in zip(trocas, trocas[1:] + [len(s) - 1]):
        if b <= a:
            continue
        z, e, q, t0, t1 = int(x[a - 1]), s[a][1], s[b][1], s[a][0], s[b][0]
        fin = (z * tx.entre(t0, t1) + por_dia * (t1 - t0) / DIA) if any(custo) else 0
        r = z * (q - e) / e - (taxa + desliza) * (1 + q / e) - fin
        ops.append(dict(lado=z, t=t0, ate=t1, e=e, s=q, r=float(r)))
    return ops


def medir(ops, a, b):
    x = [t for t in ops if a <= t["t"] and t["ate"] < b]
    if not x:
        return dict(n=0, media=0.0, certeza=0.0)
    r = np.array([t["r"] for t in x])
    return dict(n=len(x), acerto=round(float((r > 0).mean()), 4), media=round(float(r.mean()) * 100, 4), ganho=round(float(r[r > 0].mean()) * 100, 3), perda=round(float(r[r <= 0].mean()) * 100, 3),
                horas=round(float(np.mean([t["ate"] - t["t"] for t in x])) / 3600000, 1), certeza=round(E.certeza(r, [t["t"] for t in x], 28), 4),
                anos={str(y): [len(q), round(float(np.mean(q)) * 100, 3)] for y in range(2021, 2026) if (q := [t["r"] for t in x if time.gmtime(t["t"] / 1000).tm_year == y])})


def periodos(ops):
    return {n: medir(ops, a, b) for n, a, b in V.PERIODOS + [("tudo", V.PERIODOS[0][1], V.PERIODOS[-1][2])]}


def passou(z):
    e, c = z["estudo"], z["conferencia"]
    return e["media"] > 0 and c["media"] > 0 and e["certeza"] >= .95 and c["certeza"] >= .80


def dinheiro(ops, a, b, saldo=5000.0):
    topo, queda, metade = saldo, 0.0, None
    for t in ops:
        if a <= t["t"] and t["ate"] < b:
            saldo *= max(0.0, 1 + t["r"])
            topo = max(topo, saldo)
            queda = max(queda, 1 - saldo / topo)
            if saldo < 2500 and not metade:
                metade = time.strftime("%Y-%m-%d", time.gmtime(t["ate"] / 1000))
    return dict(saldo=round(saldo, 2), maior_queda=round(queda, 4), perdeu_metade_em=metade)


def retrato(ops):
    return dict(periodos=periodos(ops), dinheiro={n: dinheiro(ops, a, b) for n, a, b in V.PERIODOS + [("tudo", V.PERIODOS[0][1], V.PERIODOS[-1][2])]})


def lados_separados(ops):
    return {n: periodos([t for t in ops if t["lado"] == z]) for n, z in (("compras", 1), ("vendas", -1))}


def principal():
    from concurrent.futures import ThreadPoolExecutor
    import dukas
    import okx
    from pesquisa import ler_com_limite
    from rodada import ms
    out = dict(feito=int(time.time() * 1000))
    ouro = [v for v in dukas.ler("XAUUSD") if V.ms(2020) <= v[0] < V.ms(2026)]
    assert len(ouro) > 25000, f"ouro incompleto: {len(ouro)}"
    g = operar(ouro, OURO, por_dia=.0003)
    out["ouro"] = dict(retrato(g), passou=passou(periodos(g)), **lados_separados(g), sem_custo=retrato(operar(ouro, ZERO)))
    with ThreadPoolExecutor(16) as ex:
        dados = {m: (s, f) for m, s, f in ex.map(V.baixar, V.contratos_de("2021-01")) if len(s) > 24 * 60}
    c, z = ([t for m, (s, f) in dados.items() for t in operar(s, k, f)] for k in (CRIPTO, ZERO))
    b, bf = dados["BTCUSDT"]
    out["criptos"] = dict(moedas=len(dados), periodos=periodos(c), passou=passou(periodos(c)), **lados_separados(c), sem_custo=periodos(z))
    out["bitcoin"] = dict(retrato(operar(b, BTC, bf)), sem_custo=retrato(operar(b, ZERO)))
    try:
        s = okx.candles("BTC-USDT-SWAP", ms("2026-12-10"), int(time.time() * 1000) // 3600000 * 3600000, ler_com_limite, "1H", 0)
        out["marcados"] = {n: [t for t in operar(s, k) if t["t"] >= ms("2026-12-22")] for n, k in (("com custo", BTC), ("sem custo", ZERO))}
    except Exception as e:
        out["marcados"] = f"não deu para ler: {e}"
    with open(os.path.join(AQUI, "docs", "sma20.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    principal()
