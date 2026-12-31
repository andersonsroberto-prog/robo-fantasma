"""Filtro de mercado lateral nas regras de média do Anderson. Escrito em 31/12/2026, antes de ver qualquer resultado.

Pedido dele: "add uma aí para identificar mercado lateral". Uma versão só, com o medidor clássico e os números do livro de Welles Wilder:
  ADX de 14, calculado no mesmo gráfico da regra. Abaixo de 25 é mercado lateral: nenhuma posição nova abre.
  A posição que já existe segue até o próprio sinal de saída. Quando o ADX volta a 25 e o preço ainda está do lado certo, entra.
Entra em duas regras já reprovadas sem o filtro, com os mesmos mercados, custos, períodos e régua delas:
  `sma20.py`       SMA de 20 no 1 hora
  `duas_medias.py` duas SMAs, 138 combinações, escolhidas com o passado e provadas no ano seguinte
São quatro tentativas (cada regra nas criptos e no ouro). Além da régua de cada regra, a pergunta é se o filtro ajuda de verdade:
  com filtro contra sem filtro, dia a dia, e com filtro contra um filtro errado de propósito, que é o mesmo ADX atrasado 90 dias.
  O errado bloqueia igual em quantidade, mas na hora errada. Se ele ajudar o mesmo tanto, o mérito é só de operar menos.
Só informação: Bitcoin sozinho, sem custo, ouro sem o financiamento estimado, e os dias de 22 a 31/12/2026 no Bitcoin. 2026 continua guardado.
"""
import json
import os
import time

import numpy as np

import cacador_novas as V
import duas_medias as D
import erros as E
import sma20 as S

AQUI = os.path.dirname(os.path.abspath(__file__))
N, LIMITE, ATRASO = 14, 25.0, 90


def velas(s, h):
    a = np.array([v[:5] for v in s], dtype=float)
    g = (a[:, 0] // (h * D.H1)).astype(np.int64)
    i = np.flatnonzero(np.concatenate([[True], g[1:] != g[:-1]]))
    return np.maximum.reduceat(a[:, 2], i), np.minimum.reduceat(a[:, 3], i), a[np.concatenate([i[1:], [len(a)]]) - 1, 4]


def adx(h, l, c, n=N):
    """ADX de Wilder. Vale nan até ter 2n candles."""
    m, out = len(c), np.full(len(c), np.nan)
    if m < 2 * n + 1:
        return out
    sobe, desce = h[1:] - h[:-1], l[:-1] - l[1:]
    mais, menos = np.where((sobe > desce) & (sobe > 0), sobe, 0.0).tolist(), np.where((desce > sobe) & (desce > 0), desce, 0.0).tolist()
    tr = np.maximum(h[1:], c[:-1]) - np.minimum(l[1:], c[:-1])
    tr = tr.tolist()
    a, p, q, dx, x = sum(tr[:n]), sum(mais[:n]), sum(menos[:n]), [], None
    for i in range(n - 1, m - 1):
        if i >= n:
            a, p, q = a - a / n + tr[i], p - p / n + mais[i], q - q / n + menos[i]
        d = 100 * abs(p - q) / (p + q) if p + q > 0 else 0.0
        if x is None:
            dx.append(d)
            if len(dx) == n:
                x = sum(dx) / n
        else:
            x = (x * (n - 1) + d) / n
        if x is not None:
            out[i + 1] = x
    return out


def porta(s, h):
    """Verdadeiro quando o mercado NÃO está lateral."""
    return np.nan_to_num(adx(*velas(s, h)), nan=0.0) >= LIMITE


def porta_errada(s, h):
    p, k = porta(s, h), ATRASO * 24 // h
    return np.concatenate([np.zeros(min(k, len(p)), dtype=bool), p[:-k]])[:len(p)] if k < len(p) else np.zeros(len(p), dtype=bool)


def sma(s, custo, f=(), por_dia=0.0, filtro=porta):
    """A regra da SMA de 20, com a porta. Mesmas contas de `sma20.operar`, mas pode ficar de fora."""
    x = S.lados([v[4] for v in s])
    if filtro:
        x = D.esperar_porta(x, filtro(s, 1))
    taxa, desliza = custo
    tx, ops = V.Taxas(list(f)), []
    trocas = [i + 1 for i in range(S.N - 1, len(s) - 1) if x[i] != x[i - 1]]
    for a, b in zip(trocas, trocas[1:] + [len(s) - 1]):
        z = int(x[a - 1])
        if b <= a or not z:
            continue
        e, q, t0, t1 = s[a][1], s[b][1], s[a][0], s[b][0]
        fin = (z * tx.entre(t0, t1) + por_dia * (t1 - t0) / S.DIA) if any(custo) else 0
        ops.append(dict(lado=z, t=t0, ate=t1, e=e, s=q, r=float(z * (q - e) / e - (taxa + desliza) * (1 + q / e) - fin)))
    return ops


def por_dia_de(ops):
    """Soma dos resultados pelo dia da entrada."""
    out = np.zeros(D.D1 - D.D0)
    for t in ops:
        k = t["t"] // D.DIA - D.D0
        if 0 <= k < len(out) and t["ate"] // D.DIA < D.D1:
            out[k] += t["r"]
    return out


def compara(a, b, de=0):
    """Quanto `a` rende a mais que `b`, em pontos de % por ano, e a certeza disso."""
    x = np.asarray(a)[de:] - np.asarray(b)[de:]
    return dict(por_ano=round(float(x.mean()) * 36525, 1), certeza=round(E.certeza(x, (np.arange(len(x)) + de + D.D0) * D.DIA, 28), 4))


def retrato_sma(partes, dinheiro=False):
    """`partes`: por moeda, as listas com filtro, sem filtro, filtro errado e com filtro sem custo."""
    junto = [[t for p in partes for t in p[k]] for k in range(4)]
    dia = [np.mean([por_dia_de(p[k]) for p in partes], axis=0) for k in range(3)]
    z = [S.periodos(x) for x in junto]
    out = dict(com=z[0], sem=z[1], errado=z[2], com_sem_custo=z[3], passou=S.passou(z[0]), contra_sem=compara(dia[0], dia[1]), contra_errado=compara(dia[0], dia[2]))
    if dinheiro:
        out["dinheiro"] = {k: S.dinheiro(junto[i], V.PERIODOS[0][1], V.PERIODOS[-1][2]) for i, k in ((0, "com"), (1, "sem"), (2, "errado"), (3, "com_sem_custo"))}
    return out


def uma_sma(a):
    s, custo, f, por_dia = a
    return [sma(s, custo, f, por_dia, porta), sma(s, custo, f, por_dia, None), sma(s, custo, f, por_dia, porta_errada), sma(s, S.ZERO, (), 0.0, porta)]


def uma_duas(a):
    s, custo, f, por_dia = a
    return [D.correr(s, custo, f, por_dia, p) for p in (porta, None, porta_errada)]


def retrato_duas(partes):
    fora = []
    z = [D.prova(*D.juntas([p[k] for p in partes]), fora) for k in range(3)]
    de = D.ANOS[1]
    return dict(com=z[0], sem=z[1], errado=z[2], contra_sem=compara(fora[0], fora[1], de), contra_errado=compara(fora[0], fora[2], de))


def principal():
    from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
    import dukas
    import okx
    from pesquisa import ler_com_limite
    from rodada import ms
    ouro = [v for v in dukas.ler("XAUUSD") if V.ms(2020) <= v[0] < V.ms(2026)]
    assert len(ouro) > 25000, f"ouro incompleto: {len(ouro)}"
    out = dict(feito=int(time.time() * 1000), adx=N, limite=LIMITE, lateral={"ouro": {g: round(1 - float(porta(ouro, h).mean()), 3) for g, h in D.GRAFICOS.items()}})
    out["sma_ouro"] = retrato_sma([uma_sma((ouro, S.OURO, (), .0003))], True)
    out["duas_ouro"] = retrato_duas([uma_duas((ouro, D.OURO, (), .0003))])
    out["duas_ouro_sem_financiamento"] = retrato_duas([uma_duas((ouro, D.OURO, (), 0.0))])
    with ThreadPoolExecutor(16) as ex:
        dados = {m: (s, f) for m, s, f in ex.map(V.baixar, V.contratos_de("2021-01")) if len(s) > 24 * 60}
    b, bf = dados["BTCUSDT"]
    out["lateral"]["bitcoin"] = {g: round(1 - float(porta(b, h).mean()), 3) for g, h in D.GRAFICOS.items()}
    out["sma_bitcoin"], out["duas_bitcoin"] = retrato_sma([uma_sma((b, S.BTC, bf, 0.0))], True), retrato_duas([uma_duas((b, D.BTC, bf, 0.0))])
    with ProcessPoolExecutor() as ex:
        out["sma_criptos"] = retrato_sma(list(ex.map(uma_sma, [(s, S.CRIPTO, f, 0.0) for s, f in dados.values()])))
        out["duas_criptos"] = retrato_duas(list(ex.map(uma_duas, [(s, D.CRIPTO, f, 0.0) for s, f in dados.values()])))
    out["moedas"] = len(dados)
    try:
        s = okx.candles("BTC-USDT-SWAP", ms("2026-12-10"), int(time.time() * 1000) // D.H1 * D.H1, ler_com_limite, "1H", 0)
        out["marcados"] = {n: [t for t in sma(s, S.BTC, filtro=p) if t["t"] >= ms("2026-12-22")] for n, p in (("com", porta), ("sem", None))}
    except Exception as e:
        out["marcados"] = f"não deu para ler: {e}"
    with open(os.path.join(AQUI, "docs", "lateral.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    principal()
