"""XRP05 Delta, o robô da Órbita do Anderson que liderava a mesa em 01/01/2027. Escrito em 02/01/2027, antes de ver qualquer resultado.

Ele somava US$ 121,92 em 6 operações, 5 com lucro, e o Anderson pediu para montar o robô aqui e testar a regra. Como ele descreveu:
  - candle de 1 hora do contrato XRPUSDT, média e desvio padrão dos últimos 20 fechamentos, com o atual
  - fecha mais de 1,65 desvio abaixo da média: compra; acima: vende. Entrada na abertura seguinte
  - stop a 1,6 ATR, no mínimo 0,30% da entrada; alvo a 1,375 vez a distância do stop
  - sinal contrário ou 14 candles em posição: sai na abertura seguinte
  - risco de 0,15% do patrimônio e posição de até 2,5% dele; taxa de 0,055% por execução
O que ele não disse e vale aqui: desvio populacional e ATR de 14 em média simples, como na Órbita original; stop e alvo no mesmo candle contam como
stop; abertura além do stop sai na abertura; sem pausa entre operações; sinal contrário já abre o outro lado na mesma abertura.
O que já se sabe: a regra Delta em 1 hora, em 5 moedas juntas e com outra conta de custo, perdeu de 2022 a 2024 e em 2025 (`orbita_pesquisa.json`).
O XRP foi escolhido por liderar 60 robôs em poucos dias. Por isso o teste que vale é em anos que não serviram para escolher.

Prova: XRPUSDT da Binance, 1 hora, financiamento pago na época. Estudo de 2021 a 2024, conferência em 2025. 2026 continua guardado. Uma tentativa.
Passa se cumprir as três, no resultado por operação em % da posição:
  1. lucro médio com a taxa dele (0,055%, sem escorregão) nos dois períodos
  2. certeza de 95% no estudo e 80% na conferência, trocando o sinal de blocos de 28 dias
  3. continua com lucro nos dois períodos com escorregão de 0,02% por ponta e 0,10% no stop
Só informação: sem custo, compras, vendas, as outras 4 moedas, com a pausa de 2 candles, e com que frequência 6 operações seguidas têm 5 acertos.
Dinheiro: 5.000, tudo reinvestido, de dois jeitos: o tamanho dele (0,15% e 2,5%) e 1% de risco com posição de até 1 vez o saldo.

Ao vivo: a mesma função, com o preço da OKX, conta fantasma de 5,000 nos dois tamanhos. Recalcula tudo desde o início a cada hora. Não há ordem nem chave aqui.
"""
import json
import os
import sys
import time

H1, DIA = 3600000, 86400000
AQUI = os.path.dirname(os.path.abspath(__file__))
N, DESVIOS, ATR, STOP, MINIMO, RAZAO, PRAZO = 20, 1.65, 14, 1.6, .003, 1.375, 14
DELE, REAL, ZERO = (.00055, 0, 0), (.00055, .0002, .0010), (0, 0, 0)                 # taxa, escorregão por ponta, escorregão no stop
TAMANHOS = {"dele": (.0015, .025), "maior": (.01, 1.0)}                              # risco e posição máxima, em fração do saldo
SALDO = 5000.0


def sinais(v):
    """Para cada candle fechado: (lado, ATR). Só olha para trás."""
    out = [(0, None)] * len(v)
    tr = [v[0][2] - v[0][3]] + [max(b[2] - b[3], abs(b[2] - a[4]), abs(b[3] - a[4])) for a, b in zip(v, v[1:])]
    for i in range(max(N, ATR) - 1, len(v)):
        x = [c[4] for c in v[i - N + 1:i + 1]]
        m = sum(x) / N
        d = (sum((y - m) ** 2 for y in x) / N) ** .5
        c = x[-1]
        out[i] = (1 if c < m - DESVIOS * d else -1 if c > m + DESVIOS * d else 0, sum(tr[i - ATR + 1:i + 1]) / ATR)
    return out


def operar(v, custo=DELE, f=None, pausa=0, desde=0):
    """Devolve (operações fechadas, posição aberta, sinal esperando a próxima abertura). `f`: financiamento entre duas horas."""
    taxa, desliza, no_stop = custo
    s, ops, p, livre = sinais(v), [], None, 0

    def fechar(i, preco, motivo, ate, esc):
        x = preco * (1 - p["lado"] * esc)
        fin = p["lado"] * f(p["t"], ate) if f else 0.0
        r = p["lado"] * (x - p["entrada"]) / p["entrada"] - taxa * (1 + x / p["entrada"]) - fin
        ops.append(dict(p, saida=x, ate=ate, motivo=motivo, r=r, velas=i - p["i"] + (motivo in ("stop", "alvo"))))

    for i in range(1, len(v)):
        t, o, h, l = v[i][:4]
        z, atr = s[i - 1]
        if t - v[i - 1][0] != H1:                                                    # falha nos preços: não decide em cima de candle velho
            z = 0
        if p and (z == -p["lado"] or i - p["i"] >= PRAZO):
            fechar(i, o, "contrário" if z == -p["lado"] else "prazo", t, desliza)
            p, livre = None, i + pausa
        if not p and z and t >= desde and i >= livre:
            e = o * (1 + z * desliza)
            dist = max(STOP * atr, MINIMO * e)
            p = dict(lado=z, t=t, i=i, entrada=e, stop=e - z * dist, alvo=e + z * dist * RAZAO, dist=dist / e)
        if p:
            k = p["lado"]
            if k * (o - p["stop"]) <= 0 and i > p["i"]:
                fechar(i, o, "stop", t, no_stop)
            elif k * ((l if k > 0 else h) - p["stop"]) <= 0:
                fechar(i, p["stop"], "stop", t + H1, no_stop)
            elif k * ((h if k > 0 else l) - p["alvo"]) >= 0:
                fechar(i, p["alvo"], "alvo", t + H1, 0)
            else:
                continue
            p, livre = None, i + 1 + pausa
    z = s[-1][0]
    espera = z if z and (not p or z == -p["lado"]) else 0
    return ops, p, espera


def conta(ops, tam, saldo=SALDO):
    """Saldo depois de cada operação, tudo reinvestido. Devolve [(hora, saldo)] e a maior queda."""
    risco, teto = TAMANHOS[tam]
    curva, topo, queda = [], saldo, 0.0
    for t in ops:
        saldo *= 1 + min(risco / t["dist"], teto) * t["r"]
        topo = max(topo, saldo)
        queda = max(queda, 1 - saldo / topo)
        curva.append((t["ate"], saldo))
    return curva, queda


# ---- teste no passado
def medir(ops, a, b):
    import numpy as np
    import erros as E
    x = [t for t in ops if a <= t["t"] and t["ate"] < b]
    if not x:
        return dict(n=0, media=0.0, certeza=0.0)
    r = np.array([t["r"] for t in x])
    z = dict(n=len(x), acerto=round(float((r > 0).mean()), 4), media=round(float(r.mean()) * 100, 4), ganho=round(float(r[r > 0].mean()) * 100, 3), perda=round(float(r[r <= 0].mean()) * 100, 3),
             certeza=round(E.certeza(r, [t["t"] for t in x], 28), 4), motivos={m: sum(t["motivo"] == m for t in x) for m in ("alvo", "stop", "contrário", "prazo")},
             anos={str(y): [len(q), round(float(np.mean(q)) * 100, 4)] for y in range(2021, 2026) if (q := [t["r"] for t in x if time.gmtime(t["t"] / 1000).tm_year == y])})
    for k in TAMANHOS:
        c, q = conta(x, k)
        z["saldo_" + k], z["queda_" + k] = round(c[-1][1], 2), round(q, 4)
    return z


def periodos(ops):
    import cacador_novas as V
    return {n: medir(ops, a, b) for n, a, b in V.PERIODOS + [("tudo", V.PERIODOS[0][1], V.PERIODOS[-1][2])]}


def passou(dele, real):
    e, c = dele["estudo"], dele["conferencia"]
    return bool(e["media"] > 0 and c["media"] > 0 and e["certeza"] >= .95 and c["certeza"] >= .80 and real["estudo"]["media"] > 0 and real["conferencia"]["media"] > 0)


def sequencias(ops, n=6, ganhas=5):
    """Em quantas janelas de `n` operações seguidas houve pelo menos `ganhas` acertos."""
    g = [t["r"] > 0 for t in ops]
    j = [sum(g[i:i + n]) >= ganhas for i in range(len(g) - n + 1)]
    return round(sum(j) / len(j), 4) if j else None


def teste():
    import cacador_novas as V
    from concurrent.futures import ThreadPoolExecutor
    a, b = V.PERIODOS[0][1], V.PERIODOS[-1][2]
    with ThreadPoolExecutor(5) as ex:
        dados = {m: (s, f) for m, s, f in ex.map(V.baixar, ["XRPUSDT", "BTCUSDT", "ETHUSDT", "SOLUSDT", "LTCUSDT"])}
    roda = lambda m, c=DELE, **q: [t for t in operar(dados[m][0], c, V.Taxas(dados[m][1]).entre if any(c) else None, desde=a, **q)[0] if t["ate"] < b]
    x = roda("XRPUSDT")
    dele, real = periodos(x), periodos(roda("XRPUSDT", REAL))
    meses = {}
    for k in TAMANHOS:
        for t, s in conta(x, k)[0]:
            meses.setdefault(time.strftime("%Y-%m", time.gmtime((t - 1) / 1000)), {})[k] = round(s, 2)
    out = dict(feito=int(time.time() * 1000), candles=len(dados["XRPUSDT"][0]), dele=dele, real=real, passou=passou(dele, real), cinco_de_seis=sequencias(x), meses=[[m, *(z.get(k) for k in TAMANHOS)] for m, z in sorted(meses.items())],
               informa=dict(sem_custo=periodos(roda("XRPUSDT", ZERO)), compras=periodos([t for t in x if t["lado"] > 0]), vendas=periodos([t for t in x if t["lado"] < 0]), pausa_2=periodos(roda("XRPUSDT", pausa=2)),
                            **{m[:-4]: periodos(roda(m)) for m in dados if m != "XRPUSDT"}))
    gravar("xrp05_teste.json", out)
    print(json.dumps({k: v for k, v in out.items() if k != "meses"}, ensure_ascii=False, indent=1))


# ---- ao vivo
def gravar(nome, x):
    with open(os.path.join(AQUI, "docs", nome), "w", encoding="utf-8") as f:
        json.dump(x, f, ensure_ascii=False, separators=(",", ":"))


def resumo(t):
    return {k: t[k] for k in ("lado", "t", "entrada", "stop", "alvo", "dist") + (("saida", "ate", "motivo", "r") if "r" in t else ())}


def ao_vivo():
    import okx
    agora, arq = int(time.time() * 1000), os.path.join(AQUI, "inicio_xrp05.txt")
    if not os.path.exists(arq):
        with open(arq, "w") as f:
            f.write(str(agora - agora % H1 + H1))                                    # a primeira abertura que ainda vai acontecer
    inicio = int(open(arq).read())
    v = okx.candles("XRP", min(inicio, agora - 7 * DIA) - 60 * H1, bar="1H")
    if len(v) < 60 or okx.buracos(v, H1):
        raise RuntimeError("XRP: histórico incompleto")                              # melhor manter a rodada anterior
    fin = okx.financiamento("XRP", inicio, passo=H1)
    f = lambda a, b: sum(x for k, x in fin.items() if a < k <= b)
    ops, p, espera = operar(v, DELE, f, desde=inicio)
    fe, contas = v[-1][4], {}
    for k, (risco, teto) in TAMANHOS.items():
        c, q = conta(ops, k)
        s = c[-1][1] if c else SALDO
        aberto = s * min(risco / p["dist"], teto) * (p["lado"] * (fe - p["entrada"]) / p["entrada"] - DELE[0] * (1 + fe / p["entrada"]) - p["lado"] * f(p["t"], agora)) if p else 0.0
        contas[k] = dict(saldo=round(s, 2), aberto=round(aberto, 2), queda=round(q, 4), curva=[[t, round(x, 2)] for t, x in c][-300:])
    # os últimos dias, para conferir com o que a mesa do Anderson mostrou
    antes = operar(v, DELE, desde=v[0][0] + 50 * H1)[0]
    gravar("xrp05.json", dict(atualizado=agora, inicio=inicio, fechou=v[-1][0] + H1, meta_dias=90, saldo=SALDO, preco=fe, contas=contas, pos=resumo(p) if p else None, espera=espera,
                              n=len(ops), ganhas=sum(t["r"] > 0 for t in ops), ultimas=[resumo(t) for t in ops[-30:]], antes=[resumo(t) for t in antes if t["t"] < inicio][-40:] if agora - inicio < 3 * DIA else None,
                              velas=[c[:5] for c in v[-72:]]))
    print("XRP05:", len(ops), "operações", {k: z["saldo"] for k, z in contas.items()}, "posição", p and p["lado"], "espera", espera)


if __name__ == "__main__":
    teste() if "teste" in sys.argv[1:] else ao_vivo()
