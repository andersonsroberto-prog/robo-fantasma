"""VWAP e EMA de 9 no gráfico de 3 minutos, a regra de um vídeo. Escrito em 31/12/2026, antes de ver qualquer resultado.

O Anderson mandou um vídeo de algo.jan que testa a estratégia de austin.daytrades ("mais de 200 mil dólares em outubro"). Nas palavras da tela:
  1. se a VWAP cruza para cima da EMA9, compra de put; 2. se cruza para baixo, compra de call; 3. sai se o candle romper a EMA9, ou em −30%.
VWAP ancorada na sessão, fonte OHLC/4. O gráfico dele tem 5 candles a cada 15 minutos (3 minutos) e pontos que lembram o S&P 500.
Como regra exata, uma versão só:
  EMA de 9 cruza para cima da VWAP no fechamento, com o candle fechado acima da EMA: comprado na abertura seguinte. Venda é o espelho.
  Sai na abertura seguinte ao candle que fecha do outro lado da EMA9, ou no fim da sessão. Sem alvo, porque ele não dá.
  O −30% é do preço da opção e não existe aqui: ficou de fora. A operação é no próprio ativo, não em opções.
Três mercados, três tentativas:
  S&P 500 (Dukascopy), só no pregão de 9h30 às 16h de Nova York, VWAP desde 9h30. Custo de 0,005% por ponta
  Ouro à vista (Dukascopy), sessão das 18h às 17h de Nova York. Custo da Pepperstone Razor: 0,0125% por ponta
  20 criptos (Binance, as mesmas dos testes antigos), sessão do dia em UTC. 0,05% de taxa e 0,02% de escorregão por ponta
Volume: de verdade nas criptos; na Dukascopy é o volume dela, não o da bolsa.
Régua: estudo de 2021 a 2024, conferência em 2025, 2026 guardado. Em % da posição, por operação, já com custos:
  1. lucro médio nos dois períodos   2. certeza de 95% e 80%, trocando o sinal de blocos de 28 dias
Só informação: sem custo, compras, vendas, Bitcoin sozinho, e quanto de custo por ponta zeraria a regra.
Dinheiro: 5.000, posição do tamanho do saldo, sem alavancagem, reinvestindo.
"""
import datetime
import json
import lzma
import os
import struct
import sys
import time
from zoneinfo import ZoneInfo

import numpy as np

import cacador_novas as V
import sma20 as S

AQUI = os.path.dirname(os.path.abspath(__file__))
NY, M1, M3, DIA = ZoneInfo("America/New_York"), 60000, 180000, 86400000
CUSTO = {"sp500": .00005, "ouro": .000125, "criptos": .0007}
SIMBOLO = {"sp500": "USA500IDXUSD", "ouro": "XAUUSD"}


def baixar_duka(simbolo, de, ate, limite_min):
    """Um arquivo de 1 minuto por dia, numa conexão só."""
    import http.client
    os.makedirs("minutos", exist_ok=True)
    t0, con, novos, falhas, d = time.time(), None, 0, 0, datetime.date(de, 1, 1)
    while d < datetime.date(ate + 1, 1, 1):
        arq = f"minutos/{simbolo}-{d}.bi5"
        if d.weekday() != 5 and not os.path.exists(arq):
            for k in range(4):
                if (time.time() - t0) / 60 > limite_min:
                    print("tempo acabou em", d, novos, falhas, flush=True)
                    return False
                try:
                    con = con or http.client.HTTPSConnection("datafeed.dukascopy.com", timeout=45)
                    con.request("GET", f"/datafeed/{simbolo}/{d.year}/{d.month - 1:02d}/{d.day:02d}/BID_candles_min_1.bi5", headers={"User-Agent": "Mozilla/5.0"})
                    r = con.getresponse()
                    b = r.read()
                    if r.status not in (200, 404):
                        raise RuntimeError(f"código {r.status}")
                    with open(arq, "wb") as f:
                        f.write(b if r.status == 200 else b"")
                    novos += 1
                    break
                except Exception as e:
                    con, falhas = None, falhas + 1
                    print(d, str(e)[:60], flush=True)
                    time.sleep(10 * (k + 1))
            time.sleep(.5)
        if d.day == 1 and d.month in (1, 7):
            print(simbolo, d, novos, "arquivos", falhas, "falhas", round((time.time() - t0) / 60, 1), "min", flush=True)
        d += datetime.timedelta(1)
    return True


def ler_duka(simbolo, escala=1000):
    """[tempo, abertura, máxima, mínima, fechamento, volume] de 1 minuto."""
    partes = []
    for n in sorted(os.listdir("minutos")):
        if not n.startswith(simbolo + "-"):
            continue
        b = open(f"minutos/{n}", "rb").read()
        if not b:
            continue
        t0 = int(datetime.datetime.fromisoformat(n[len(simbolo) + 1:-4]).replace(tzinfo=datetime.timezone.utc).timestamp() * 1000)
        x = np.frombuffer(lzma.decompress(b), dtype=np.dtype([("t", ">u4"), ("o", ">u4"), ("c", ">u4"), ("l", ">u4"), ("h", ">u4"), ("v", ">f4")]))
        x = x[x["v"] > 0]
        partes.append(np.stack([t0 + x["t"].astype(float) * 1000, *(x[k].astype(float) / escala for k in "ohlc"), x["v"].astype(float)], 1))
    return np.concatenate(partes)


def ny(t):
    """(dia, minuto do dia) em Nova York, com horário de verão."""
    h = (t // 3600000).astype(np.int64)
    u, inv = np.unique(h, return_inverse=True)
    d = [datetime.datetime.fromtimestamp(int(x) * 3600, NY) for x in u]
    return np.array([x.toordinal() for x in d])[inv], np.array([x.hour * 60 for x in d])[inv] + (t // M1 % 60).astype(int)


def sessao(t, mercado):
    """Número da sessão de cada candle; −1 fora dela."""
    if mercado == "criptos":
        return (t // DIA).astype(np.int64)
    dia, m = ny(t)
    if mercado == "sp500":
        return np.where((m >= 570) & (m < 960), dia, -1)
    return np.where(m >= 1080, dia + 1, np.where(m < 1020, dia, -1))


def tres(a):
    """1 minuto vira 3 minutos."""
    g = (a[:, 0] // M3).astype(np.int64)
    i = np.flatnonzero(np.concatenate([[True], g[1:] != g[:-1]]))
    f = np.concatenate([i[1:], [len(a)]]) - 1
    return np.stack([g[i] * float(M3), a[i, 1], np.maximum.reduceat(a[:, 2], i), np.minimum.reduceat(a[:, 3], i), a[f, 4], np.add.reduceat(a[:, 5], i)], 1)


def linhas(a, s):
    """(EMA de 9 contínua, VWAP que recomeça a cada sessão), com a fonte OHLC/4 na VWAP."""
    c, k = a[:, 4].tolist(), .2
    e, x = [0.0] * len(c), c[0]
    for i, v in enumerate(c):
        x += k * (v - x)
        e[i] = x
    pv, vol = np.cumsum(a[:, 1:5].mean(1) * a[:, 5]), np.cumsum(a[:, 5])
    ini = np.maximum.accumulate(np.where(np.concatenate([[True], s[1:] != s[:-1]]), np.arange(len(s)), 0))
    p0, v0 = np.where(ini > 0, pv[ini - 1], 0), np.where(ini > 0, vol[ini - 1], 0)
    return np.array(e), (pv - p0) / np.maximum(vol - v0, 1e-12)


def operar(a, s, custo):
    """Operações [(lado, entrada em ms, saída em ms, preço de entrada, preço de saída, resultado)]."""
    e, w = linhas(a, s)
    o, c, n = a[:, 1], a[:, 4], len(a)
    acima, mesma = e > w, np.concatenate([[False], (s[1:] == s[:-1]) & (s[1:] >= 0)])
    antes = np.concatenate([[False], acima[:-1]])
    sinal = np.where(mesma & acima & ~antes & (c > e), 1, np.where(mesma & ~acima & antes & (c < e), -1, 0))
    fura = {1: np.flatnonzero(c < e), -1: np.flatnonzero(c > e)}
    fim = np.concatenate([np.flatnonzero(s[1:] != s[:-1]), [n - 1]])           # último candle de cada sessão
    ops, livre = [], 0
    for i in np.flatnonzero(sinal):
        if i < livre or i + 1 >= n or s[i + 1] != s[i]:
            continue
        x, k = int(sinal[i]), i + 1
        f, u = fura[x], int(fim[np.searchsorted(fim, k)])
        j = np.searchsorted(f, k)
        j = int(f[j]) if j < len(f) else n
        sai, preco, livre = (j + 1, o[j + 1], j) if j < u else (u, c[u], u)
        ops.append(dict(lado=x, t=int(a[k, 0]), ate=int(a[sai, 0]), e=float(o[k]), s=float(preco), r=float(x * (preco - o[k]) / o[k] - custo * (1 + preco / o[k]))))
    return ops


def retrato(ops, dinheiro=True):
    p = S.periodos(ops)
    out = dict(periodos=p, passou=bool(S.passou(p)), compras=S.periodos([t for t in ops if t["lado"] > 0]), vendas=S.periodos([t for t in ops if t["lado"] < 0]))
    if dinheiro:
        out["dinheiro"] = {n: S.dinheiro(ops, a, b) for n, a, b in V.PERIODOS + [("tudo", V.PERIODOS[0][1], V.PERIODOS[-1][2])]}
    return out


def completo(partes, custo, dinheiro):
    """`partes`: [(candles, sessão)] por ativo."""
    com, sem = ([t for a, s in partes for t in operar(a, s, q)] for q in (custo, 0.0))
    z = dict(retrato(com, dinheiro), sem_custo=retrato(sem, dinheiro), custo=custo)
    z["custo_que_zera"] = round(float(np.mean([t["r"] for t in sem])) / 2 * 100, 5) if sem else None
    z["minutos"] = round(float(np.median([t["ate"] - t["t"] for t in com])) / M1, 1) if com else None
    return z


def uma_cripto(m):
    from financiamento import VISAO, linhas as baixa, tempo
    meses = [f"{a}-{k:02d}" for a in range(2021, 2026) for k in range(1, 13)]
    a = np.array([[tempo(r[0])] + [float(x) for x in r[1:6]] for q in meses for r in baixa(f"{VISAO}futures/um/monthly/klines/{m}/3m/{m}-3m-{q}.zip")])
    a = a[np.unique(a[:, 0], return_index=True)[1]]
    s = sessao(a[:, 0], "criptos")
    return m, len(a), operar(a, s, CUSTO["criptos"]), operar(a, s, 0.0)


def principal(mercado):
    if mercado == "criptos":
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(4) as ex:
            r = list(ex.map(uma_cripto, V.VELHAS))
        com, sem = [t for x in r for t in x[2]], [t for x in r for t in x[3]]
        z = dict(retrato(com, False), sem_custo=retrato(sem, False), custo=CUSTO["criptos"], custo_que_zera=round(float(np.mean([t["r"] for t in sem])) / 2 * 100, 5), candles={x[0]: x[1] for x in r},
                 minutos=round(float(np.median([t["ate"] - t["t"] for t in com])) / M1, 1))
        b = next(x for x in r if x[0] == "BTCUSDT")
        z["bitcoin"] = dict(retrato(b[2]), sem_custo=retrato(b[3]))
    else:
        assert baixar_duka(SIMBOLO[mercado], 2021, 2025, 150), "não deu tempo de baixar tudo"
        a = tres(ler_duka(SIMBOLO[mercado]))
        s = sessao(a[:, 0], mercado)
        dias = len(np.unique(s[s >= 0]))
        print(mercado, len(a), "candles de 3 minutos,", dias, "sessões, de", a[0, 1], "a", a[-1, 4], flush=True)
        assert dias > 1200 and .3 < a[-1, 4] / a[0, 1] < 5, "dados incompletos"
        z = dict(completo([(a, s)], CUSTO[mercado], True), sessoes=dias, candles=len(a))
        z["lista"] = [round(t["r"] * 1e4, 1) for t in operar(a, s, CUSTO[mercado])]                       # em centésimos de %, para o testador
    z["feito"] = int(time.time() * 1000)
    with open(os.path.join(AQUI, "docs", f"vwap9_{mercado}.json"), "w", encoding="utf-8") as f:
        json.dump(z, f, ensure_ascii=False)
    print(json.dumps({k: v for k, v in z.items() if k != "lista"}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    principal(sys.argv[1])
