"""As 12 estratégias de um post ("12 strategies, one rule each", arwazaz_). Escrito em 31/12/2026, antes de ver qualquer resultado.

O Anderson pediu para testar todas as que ainda não tinham sido testadas. Ficam de fora as já reprovadas aqui: rompimento de 20 candles,
varredura de liquidez (rompimento falso) e IA (Kronos, Professor). O post só dá a entrada; a saída e os números que faltam são de livro, uma versão só.
Decide no fechamento do dia e opera na abertura seguinte. Só compra, como no post:
  ema        EMA de 20 acima da EMA de 50; sai quando cruza de volta
  bollinger  fecha abaixo da banda inferior (20 dias, 2 desvios); sai quando fecha na média de 20 ou acima
  ifr2       IFR de 2 abaixo de 10 com o preço acima da média de 200; sai quando fecha acima da média de 5 (Larry Connors)
  Cada uma em 4 grupos: 12 índices, 10 matérias-primas, 10 moedas e as criptos com contrato em janeiro de 2021 (12 tentativas)
Carteiras (decide no fechamento e troca no fechamento do dia seguinte):
  pares      a razão entre dois ativos passa de 2 desvios da média de 60 dias: vende o caro, compra o barato; sai quando volta à média ou em 60 dias.
             6 pares de mercado e 3 de cripto (2 tentativas)
  rotacao    os 7 ativos do post (ouro, Nasdaq, prata, Bitcoin, iene, petróleo, euro): fica nos 3 que mais subiram em 12 meses, troca por mês (1)
Dentro do dia:
  abertura   S&P 500: primeiro candle de 3 minutos que fecha acima da máxima dos 30 minutos iniciais, compra; stop na mínima deles; sai no fim do pregão (1)
  grade      Bitcoin e Ethereum, 1 hora: degraus de 1%, 20 lotes de 5% do saldo; compra quando desce um degrau, vende um degrau acima; sem stop (1)
  formador   Bitcoin e Ethereum, 1 minuto: ordens a 0,05% de cada lado do último preço, lotes de 5%, no máximo 10 lotes. Conta de favor: se o preço
             passou da ordem, ela foi pega inteira, sem fila (1)
  arbitragem BTC/USDT, ETH/USDT e ETH/BTC à vista, 1 minuto: diferença maior que 3 taxas de 0,10%; executa na abertura do minuto seguinte (1)
São 19 tentativas. Custos: spreads e financiamento de `mercados.py`; criptos 0,05% de taxa e 0,05% de escorregão por ponta com o financiamento da época;
S&P 0,005% por ponta; ordens limite de cripto 0,02%.
Períodos: mercados, estudo de 2005 a 2019 e conferência de 2020 a 2024 (2025 e 2026 guardados); criptos e S&P por minuto, 2021 a 2024 e 2025 (2026 guardado).
Régua, no retorno diário da carteira com o mesmo peso em cada ativo:
  1. lucro com custos nos dois períodos
  2. vantagem com certeza de 95% e 80%, trocando o sinal de blocos de 28 dias. Para quem só compra, a vantagem é contra ficar parado com a
     exposição média da própria regra: sem isso, qualquer compra em índice ganharia ponto só porque a bolsa subiu
  "Candidata" passa em 1 e 2. Com 19 tentativas, "aprovada" pede também 99,7% nos dois períodos juntos.
"""
import json
import os
import sys
import time

import numpy as np

import cacador_novas as V
import erros as E

AQUI, DIA, H1 = os.path.dirname(os.path.abspath(__file__)), 86400000, 3600000
PARES = [("^GSPC", "^NDX"), ("GC=F", "SI=F"), ("USO", "BNO"), ("EURUSD=X", "GBPUSD=X"), ("AUDUSD=X", "NZDUSD=X"), ("^GDAXI", "^STOXX50E")]
PARES_CRIPTO = [("ETHUSDT", "BTCUSDT"), ("LTCUSDT", "BCHUSDT"), ("SOLUSDT", "AVAXUSDT")]
ROTA = ["GC=F", "^NDX", "SI=F", "BTC-USD", "USDJPY=X", "USO", "EURUSD=X"]


# ---- contas
def ema(x, n):
    out, e, k = np.empty(len(x)), x[0], 2 / (n + 1)
    for i, v in enumerate(x):
        e += k * (v - e)
        out[i] = e
    return out


def media(x, n):
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        c = np.cumsum(np.concatenate([[0], x]))
        out[n - 1:] = (c[n:] - c[:-n]) / n
    return out


def desvio(x, n):
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        out[n - 1:] = np.lib.stride_tricks.sliding_window_view(x, n).std(1)
    return out


def ifr(x, n):
    out, d = np.full(len(x), np.nan), np.diff(x)
    if len(x) <= n:
        return out
    g, p = np.maximum(d[:n], 0).mean(), np.maximum(-d[:n], 0).mean()
    for i in range(n, len(x)):
        if i > n:
            g, p = (g * (n - 1) + max(d[i - 1], 0)) / n, (p * (n - 1) + max(-d[i - 1], 0)) / n
        out[i] = 100 * g / (g + p) if g + p > 0 else 50
    return out


def estado(entra, sai):
    """1 enquanto comprado: liga com `entra`, desliga com `sai`."""
    out, p = np.zeros(len(entra)), 0
    for i in range(len(entra)):
        p = 0 if p and sai[i] else 1 if not p and entra[i] and not sai[i] else p
        out[i] = p
    return out


def quer(c, regra):
    """A posição que o fechamento de cada dia manda ter."""
    with np.errstate(invalid="ignore"):
        if regra == "ema":
            return np.where(np.arange(len(c)) >= 50, ema(c, 20) > ema(c, 50), False).astype(float)
        if regra == "bollinger":
            m = media(c, 20)
            return estado(c < m - 2 * desvio(c, 20), c >= m)
        return estado((ifr(c, 2) < 10) & (c > media(c, 200)), c > media(c, 5))


# ---- régua
def fecha(x, e, dias, periodos, ops=()):
    """`x`: retorno por dia; `e`: a parte que é vantagem; `dias`: número de cada dia; `ops`: [(dia, resultado)]."""
    out = {}
    for n, a, b in periodos + [("tudo", periodos[0][1], periodos[-1][2])]:
        q = (dias >= a // DIA) & (dias < b // DIA)
        y, z = x[q], e[q]
        if not len(y):
            out[n] = dict(soma=0.0, certeza=0.0, n=0)
            continue
        c = 5000 * np.cumprod(1 + np.maximum(y, -1))
        r = np.array([v for d, v in ops if a // DIA <= d < b // DIA])
        anos = (b - a) / DIA / 365.25
        out[n] = dict(soma=round(float(y.sum()) * 100, 1), por_ano=round(float(y.sum()) * 100 / anos, 2), vantagem_ano=round(float(z.sum()) * 100 / anos, 2), saldo=round(float(c[-1])),
                      maior_queda=round(float((1 - c / np.maximum.accumulate(np.maximum(c, 5000))).max()) * 100, 1), certeza=round(E.certeza(z, dias[q] * DIA, 28), 4),
                      n=len(r), acerto=round(float((r > 0).mean()) * 100, 1) if len(r) else None, media=round(float(r.mean()) * 100, 4) if len(r) else None)
    s, c = (out[p[0]] for p in periodos)
    out["candidata"] = bool(s["soma"] > 0 and c["soma"] > 0 and s["certeza"] >= .95 and c["certeza"] >= .80)
    out["aprovada"] = bool(out["candidata"] and out["tudo"]["certeza"] >= .997)
    return out


def ativo(t, o, c, regra, custo, por_dia, periodos, f=()):
    """Um ativo: (dia, retorno, vantagem, retorno parado, operações)."""
    d = t // DIA
    pos = np.concatenate([[0], quer(c, regra)[:-1]])
    antes = np.concatenate([[0], pos[:-1]])
    prox = np.append(o[1:], c[-1])
    ret, passa = prox / o - 1, np.append(np.diff(d), 1)
    fin = por_dia * passa
    if len(f):
        tx = V.Taxas(list(f))
        k = np.searchsorted(tx.t, np.append(t, t[-1] + DIA), side="right")
        fin = tx.s[k[1:]] - tx.s[k[:-1]]
    x, e = pos * (ret - fin) - custo * np.abs(pos - antes), np.zeros(len(pos))
    for _, a, b in periodos:
        q = (t >= a) & (t < b)
        if q.any():
            e[q] = x[q] - pos[q].mean() * (ret[q] - fin[q])
    s, ops = np.concatenate([[0], np.cumsum(np.log1p(ret) - fin)]), []
    lig, des = np.flatnonzero((pos == 1) & (antes == 0)), np.flatnonzero((pos == 0) & (antes == 1))
    for i, a in enumerate(lig):
        ops.append((int(d[a]), float(np.expm1(s[des[i] if i < len(des) else len(pos)] - s[a]) - 2 * custo)))
    return d, x, e, ret, ops


def carteira(partes, periodos):
    """Mesmo peso em cada ativo que negocia no dia."""
    a, b = min(p[0][0] for p in partes), max(p[0][-1] for p in partes)
    n, x, e, r = (np.zeros(b - a + 1) for _ in range(4))
    for d, xx, ee, rr, _ in partes:
        n[d - a] += 1
        x[d - a] += xx
        e[d - a] += ee
        r[d - a] += rr
    ok = n > 0
    dias, n = np.arange(a, b + 1)[ok], n[ok]
    z = fecha(x[ok] / n, e[ok] / n, dias, periodos, [o for p in partes for o in p[4]])
    z["parado"] = {k: fecha(r[ok] / n, r[ok] / n, dias, periodos)[k]["saldo"] for k in ("estudo", "conferencia", "tudo")}
    return z


# ---- pares e rotação
def alinhar(series):
    """Fechamentos lado a lado: dias em que o primeiro ativo negocia; os outros repetem o último preço, até 5 dias."""
    d0, out = series[0][0], [series[0][1]]
    for d, c in series[1:]:
        k = np.searchsorted(d, d0, side="right") - 1
        v = np.where(k >= 0, c[np.maximum(k, 0)], np.nan)
        out.append(np.where((k >= 0) & (d0 - d[np.maximum(k, 0)] <= 5), v, np.nan))
    return d0, np.array(out)


def par(d, a, b, custo, por_dia):
    """Um par: (dia, retorno, retorno, retorno, operações). Metade do saldo em cada ponta."""
    ok = ~(np.isnan(a) | np.isnan(b))
    d, a, b = d[ok], a[ok], b[ok]
    x = np.log(a / b)
    z, pos, p, ha = (x - media(x, 60)) / np.where(desvio(x, 60) > 0, desvio(x, 60), np.nan), np.zeros(len(x)), 0, 0
    for i in range(len(x)):
        if p and (p * z[i] >= 0 or i - ha >= 60):
            p = 0
        elif not p and abs(z[i]) > 2:
            p, ha = -int(np.sign(z[i])), i
        pos[i] = p
    ra, rb = np.append(0, a[1:] / a[:-1] - 1), np.append(0, b[1:] / b[:-1] - 1)
    vale = np.concatenate([[0, 0], pos[:-2]])                                  # decide no fechamento i, troca no fechamento i+1, rende a partir do i+2
    antes = np.concatenate([[0], vale[:-1]])
    r = vale * (ra - rb) / 2 - custo * np.abs(vale - antes) - por_dia * np.abs(vale) * np.append(0, np.diff(d))
    s, muda, ops = np.concatenate([[0], np.cumsum(r)]), np.flatnonzero(vale != antes), []
    for i, k in enumerate(muda):
        if vale[k]:
            fim = muda[i + 1] if i + 1 < len(muda) else len(vale)
            ops.append((int(d[k]), float(s[fim] - s[k] - custo)))
    return d, r, r, r, ops


def rotacao(d, c, custos, por_dia, quantos=3, atras=252):
    """`c`: [ativo, dia]. Fica nos `quantos` que mais subiram em 12 meses; comparação: todos os que existiam, com o mesmo peso."""
    n = c.shape[1]
    mes = np.array([time.gmtime(int(x) * 86400)[:2] for x in d])
    w, alvo = np.zeros_like(c), np.zeros(len(c))
    tudo, alvo2 = np.zeros_like(c), np.zeros(len(c))
    for i in range(n):
        w[:, i], tudo[:, i] = alvo, alvo2                                       # pesos que rendem do fechamento i ao i+1
        if i >= atras and i + 1 < n and (mes[i + 1] != mes[i]).any():
            v = c[:, i] / c[:, i - atras] - 1
            tem = np.flatnonzero(~np.isnan(v))
            if len(tem) > quantos:
                alvo, alvo2 = np.zeros(len(c)), np.zeros(len(c))
                alvo[tem[np.argsort(-v[tem])[:quantos]]] = 1 / quantos
                alvo2[tem] = 1 / len(tem)
    ret = np.nan_to_num(np.diff(c, axis=1) / c[:, :-1])
    passa = np.diff(d)
    f = lambda q: np.append(0, (q[:, :-1] * (ret - np.outer(por_dia, passa))).sum(0) - (np.abs(np.diff(np.concatenate([np.zeros((len(c), 1)), q], 1), axis=1))[:, :-1] * np.array(custos)[:, None]).sum(0))
    x, y = f(w), f(tudo)
    return x, y, w


# ---- dentro do dia
def abertura(a, s, custo):
    """S&P: uma operação por dia no máximo. Devolve [(dia, resultado, vantagem)]. Vantagem: contra comprar na mesma hora em todos os dias."""
    ini = np.flatnonzero(np.concatenate([[True], s[1:] != s[:-1]]))
    fim, out, grade = np.concatenate([ini[1:], [len(s)]]), [], {}
    for i, j in zip(ini, fim):
        if s[i] < 0 or j - i < 100:                                            # pregão curto ou com buraco
            continue
        for k in range(i + 10, j):
            grade.setdefault((time.gmtime(a[i, 0] / 1000).tm_year, int((a[k, 0] - a[i, 0]) // 180000)), []).append(a[j - 1, 4] / a[k, 1] - 1)
        q = a[i:j, 0] < a[i, 0] + 1800000
        teto, chao = a[i:j][q, 2].max(), a[i:j][q, 3].min()
        k = i + int(q.sum())
        sobe = np.flatnonzero(a[k:j - 1, 4] > teto)
        if not len(sobe):
            continue
        k += int(sobe[0]) + 1
        e = a[k, 1]
        bate = np.flatnonzero(a[k:j, 3] <= chao)
        sai = min(a[k + bate[0], 1], chao) if len(bate) else a[j - 1, 4]
        out.append((int(a[i, 0] // DIA), float(sai / e - 1 - custo * (1 + sai / e)), (time.gmtime(a[i, 0] / 1000).tm_year, int((a[k, 0] - a[i, 0]) // 180000))))
    return [(d, r, r - float(np.mean(grade[g]))) for d, r, g in out]


def caminho(o, h, l, c):
    return (o, l, h, c) if c >= o else (o, h, l, c)


def grade(s, f, degrau=.01, lotes=20, taxa=.0002):
    """Escada de ordens. Devolve (dias, retorno por dia, exposição por dia, [(dia, resultado do lote)]). Lote de 1/`lotes` do saldo inicial."""
    b, tx = np.log1p(degrau), V.Taxas(list(f))
    nivel = lambda j: float(np.exp(j * b))
    tem, caixa, ops, dias, valor, expo, px = {}, 0.0, [], [], [], [], np.floor(np.log(s[0][1]) / b)
    lote, ant = 1 / lotes, s[0][0]
    for t, o, h, l, c, *_ in s:
        caixa -= sum(tem.values()) * o * tx.entre(ant, t)
        ant = t
        for p in caminho(o, h, l, c):
            x = np.log(p) / b
            while np.floor(x) < px:                                            # desceu: passa pelo degrau px
                j = int(px)
                if j not in tem and len(tem) < lotes:
                    tem[j] = lote / nivel(j)
                    caixa -= lote * (1 + taxa)
                px -= 1
            while np.floor(x) > px:                                            # subiu: passa pelo degrau px+1 e vende o lote de baixo
                px += 1
                q = tem.pop(int(px) - 1, None)
                if q:
                    v = q * nivel(int(px))
                    caixa += v * (1 - taxa)
                    ops.append((int(t // DIA), float(v * (1 - taxa) / lote - 1 - taxa)))
        q = sum(tem.values()) * c
        if dias and dias[-1] == t // DIA:
            valor[-1], expo[-1] = caixa + q, q
        else:
            dias.append(int(t // DIA)), valor.append(caixa + q), expo.append(q)
    return np.array(dias), np.diff(np.concatenate([[0], valor])), np.array(expo), ops


def formador(a, meio=.0005, lote=.05, maximo=10, taxa=.0002):
    """Ordens dos dois lados a cada minuto. `a`: [tempo, abertura, máxima, mínima, fechamento]. Devolve (dias, retorno por dia, [voltas], pegas)."""
    t, h, l, c = a[:, 0].astype(np.int64).tolist(), a[:, 2].tolist(), a[:, 3].tolist(), a[:, 4].tolist()
    n, caixa, moedas, dias, valor, pegas = 0, 0.0, 0.0, [], [], 0
    for i in range(1, len(t)):
        if t[i] - t[i - 1] == 60000:
            m = c[i - 1]
            b, v, antes = m * (1 - meio), m * (1 + meio), n
            if l[i] < b and antes < maximo:
                n, moedas, caixa, pegas = n + 1, moedas + lote / b, caixa - lote * (1 + taxa), pegas + 1
            if h[i] > v and antes > -maximo:
                n, moedas, caixa, pegas = n - 1, moedas - lote / v, caixa + lote * (1 - taxa), pegas + 1
        d = t[i] // DIA
        if dias and dias[-1] == d:
            valor[-1] = caixa + moedas * c[i]
        else:
            dias.append(d), valor.append(caixa + moedas * c[i])
    return np.array(dias), np.diff(np.concatenate([[0], valor])), pegas


def arbitragem(eu, bu, eb, taxa=.001):
    """Três preços no mesmo minuto. Devolve as oportunidades: [(dia, se pegasse na hora, pegando na abertura seguinte)]."""
    t = np.intersect1d(np.intersect1d(eu[:, 0], bu[:, 0]), eb[:, 0])
    x, y, z = (k[np.searchsorted(k[:, 0], t)] for k in (eu, bu, eb))
    torto = np.log(x[:, 4]) - np.log(y[:, 4]) - np.log(z[:, 4])
    depois = np.log(x[1:, 1]) - np.log(y[1:, 1]) - np.log(z[1:, 1])
    q = np.flatnonzero((np.abs(torto[:-1]) > 3 * taxa) & (np.diff(t) == 60000))
    return [(int(t[i] // DIA), float(abs(torto[i]) - 3 * taxa), float(np.sign(torto[i]) * depois[i] - 3 * taxa)) for i in q], len(t), float(np.median(np.abs(torto)))


# ---- rodadas
def diarias():
    from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
    import mercados as M
    out, prec = {}, {}
    for g, lista in M.GRUPOS.items():
        for cod, nome, spread, com in lista:
            c, _ = M.limpar(M.yahoo(cod, M.ms("2003-06-01"), M.ms("2025-01-01")))
            a = np.array(c)
            prec[cod] = a[:, 0].astype(np.int64), a[:, 1], a[:, 4], M.custo_de(c, spread, com)[1] + .0001, M.FINANC[g]
            print(nome, len(a), flush=True)
    for g, lista in M.GRUPOS.items():
        for regra in ("ema", "bollinger", "ifr2"):
            out[f"{regra}|{g}"] = carteira([corta(ativo(*prec[x[0]][:3], regra, prec[x[0]][3], prec[x[0]][4], M.PERIODOS), M.PERIODOS[0][1]) for x in lista], M.PERIODOS)
    partes = []
    for a, b in PARES:
        d, c = alinhar([(prec[k][0] // DIA, prec[k][2]) for k in (a, b)])
        partes.append(corta(par(d, c[0], c[1], (prec[a][3] + prec[b][3]) / 2, max(prec[a][4], prec[b][4])), M.PERIODOS[0][1]))
    out["pares|Mercados"] = carteira(partes, M.PERIODOS)
    bt = np.array([v for v in M.yahoo("BTC-USD", M.ms("2014-09-01"), M.ms("2025-01-01"))])
    prec["BTC-USD"] = bt[:, 0].astype(np.int64), bt[:, 1], bt[:, 4], .001, .0003
    ordem = ["^NDX"] + [k for k in ROTA if k != "^NDX"]
    d, c = alinhar([(prec[k][0] // DIA, 1 / prec[k][2] if k == "USDJPY=X" else prec[k][2]) for k in ordem])
    x, y, w = rotacao(d, c, [prec[k][3] for k in ordem], [prec[k][4] for k in ordem])
    z = fecha(x, x - y, d, M.PERIODOS)
    z["parado"] = {k: fecha(y, y, d, M.PERIODOS)[k]["saldo"] for k in ("estudo", "conferencia", "tudo")}
    z["tempo_em_cada"] = {k: round(float((w[i] > 0).mean()), 2) for i, k in enumerate(ordem)}
    sem = [i for i, k in enumerate(ordem) if k != "BTC-USD"]                    # só informação
    x, y, _ = rotacao(d, c[sem], [prec[ordem[i]][3] for i in sem], [prec[ordem[i]][4] for i in sem])
    z["sem_bitcoin"] = dict(fecha(x, x - y, d, M.PERIODOS), parado=fecha(y, y, d, M.PERIODOS)["tudo"]["saldo"])
    out["rotacao|Os 7 do post"] = z
    with ThreadPoolExecutor(16) as ex:
        dados = {m: (s, f) for m, s, f in ex.map(V.baixar, V.contratos_de("2021-01")) if len(s) > 24 * 60}
    dia = {}
    for m, (s, f) in dados.items():
        a = np.array([v[:5] for v in s])
        g = (a[:, 0] // DIA).astype(np.int64)
        i = np.flatnonzero(np.concatenate([[True], g[1:] != g[:-1]]))
        dia[m] = g[i] * DIA, a[i, 1], a[np.concatenate([i[1:], [len(a)]]) - 1, 4], f
    for regra in ("ema", "bollinger", "ifr2"):
        out[f"{regra}|Criptos"] = carteira([corta(ativo(*dia[m][:3], regra, .001, 0, V.PERIODOS, dia[m][3]), V.PERIODOS[0][1]) for m in dia], V.PERIODOS)
    partes = []
    for a, b in PARES_CRIPTO:
        d, c = alinhar([(dia[k][0] // DIA, dia[k][2]) for k in (a, b)])
        partes.append(corta(par(d, c[0], c[1], .001, 0), V.PERIODOS[0][1]))
    out["pares|Criptos"] = carteira(partes, V.PERIODOS)
    out["moedas"] = len(dia)
    return out


def corta(p, a):
    """Tira os dias antes do começo do estudo."""
    q = p[0] >= a // DIA
    return p[0][q], p[1][q], p[2][q], p[3][q], [o for o in p[4] if o[0] >= a // DIA]


def minutos():
    import vwap9 as W
    assert W.baixar_duka("USA500IDXUSD", 2021, 2025, 150), "não deu tempo de baixar tudo"
    a = W.tres(W.ler_duka("USA500IDXUSD"))
    s = W.sessao(a[:, 0], "sp500")
    a, s = a[s >= 0], s[s >= 0]
    out = {}
    for nome, custo in (("abertura|S&P 500", W.CUSTO["sp500"]), ("abertura_sem_custo|S&P 500", 0.0)):
        ops = abertura(a, s, custo)
        d = np.array([o[0] for o in ops])
        out[nome] = fecha(np.array([o[1] for o in ops]), np.array([o[2] for o in ops]), d, V.PERIODOS, [(o[0], o[1]) for o in ops])
    return out


def ler_minutos(a):
    from financiamento import VISAO, linhas, tempo
    pasta, m = a
    meses = [f"{y}-{k:02d}" for y in range(2021, 2026) for k in range(1, 13)]
    x = np.array([[tempo(r[0])] + [float(v) for v in r[1:5]] for q in meses for r in linhas(f"{VISAO}{pasta}/monthly/klines/{m}/1m/{m}-1m-{q}.zip")])
    return x[np.unique(x[:, 0], return_index=True)[1]]


def livro():
    """Grade, formador de mercado e arbitragem."""
    from concurrent.futures import ProcessPoolExecutor
    out, pg, pf = {}, [], []
    for m in ("BTCUSDT", "ETHUSDT"):
        _, s, f = V.baixar(m)
        s = [v for v in s if V.PERIODOS[0][1] <= v[0] < V.PERIODOS[-1][2]]
        d, x, ex, ops = grade(s, f)
        a = np.array([v[:5] for v in s])
        u = np.searchsorted(a[:, 0] // DIA, d, side="right") - 1
        fech = a[u, 4]
        ret, e = np.diff(np.concatenate([[a[0, 1]], fech])) / np.concatenate([[a[0, 1]], fech[:-1]]), x.copy()
        for _, p0, p1 in V.PERIODOS:
            q = (d >= p0 // DIA) & (d < p1 // DIA)
            e[q] = x[q] - ex[q].mean() * ret[q]
        pg.append((d, x, e, ret, ops))
    out["grade|Bitcoin e Ethereum"] = carteira(pg, V.PERIODOS)
    out["grade|Bitcoin e Ethereum"]["por_moeda"] = {m: fecha(p[1], p[2], p[0], V.PERIODOS)["tudo"] for m, p in zip(("Bitcoin", "Ethereum"), pg)}
    with ProcessPoolExecutor(3) as ex:
        fb, fe, eu, bu, eb = ex.map(ler_minutos, [("futures/um", "BTCUSDT"), ("futures/um", "ETHUSDT"), ("spot", "ETHUSDT"), ("spot", "BTCUSDT"), ("spot", "ETHBTC")])
    for nome, taxa in (("formador", .0002), ("formador_sem_taxa", 0.0)):
        partes, pegas = [], []
        for a in (fb, fe):
            d, x, n = formador(a, taxa=taxa)
            partes.append((d, x, x, x, [])), pegas.append(n)
        out[f"{nome}|Bitcoin e Ethereum"] = dict(carteira(partes, V.PERIODOS), pegas=pegas)
    ops, n, meio = arbitragem(eu, bu, eb)
    dias = np.arange(V.PERIODOS[0][1] // DIA, V.PERIODOS[-1][2] // DIA)
    for nome, k in (("arbitragem", 2), ("arbitragem_na_hora", 1)):
        x = np.zeros(len(dias))
        for o in ops:
            x[o[0] - dias[0]] += o[k]
        out[f"{nome}|BTC, ETH e USDT"] = dict(fecha(x, x, dias, V.PERIODOS, [(o[0], o[k]) for o in ops]), minutos=n, diferenca_do_meio=round(meio * 100, 4))
    return out


if __name__ == "__main__":
    parte = sys.argv[1]
    z = dict(feito=int(time.time() * 1000), **dict(diarias=diarias, minutos=minutos, livro=livro)[parte]())
    with open(os.path.join(AQUI, "docs", f"doze_{parte}.json"), "w", encoding="utf-8") as f:
        json.dump(z, f, ensure_ascii=False)
    print(json.dumps(z, ensure_ascii=False, indent=1))
