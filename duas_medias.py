"""Duas médias móveis simples, com os períodos escolhidos por backtest e provados no ano seguinte. Escrito em 31/12/2026, antes de ver qualquer resultado.

Pedido do Anderson: comprado com o preço acima da SMA de referência, vendido abaixo, com pelo menos 2 SMAs, e um agente que testa os períodos
e procura acerto, risco e retorno, e consistência fora da amostra.

A lógica, de dois jeitos:
  filtro      fechou acima das duas médias, comprado; abaixo das duas, vendido; entre elas, fora
  cruzamento  média rápida acima da lenta, comprado; abaixo, vendido
Gráficos de 1 hora, 4 horas e 1 dia. Rápida de 5, 10, 20, 30 ou 50 e lenta de 50, 100, 150, 200 ou 300, com a lenta pelo menos 2 vezes a rápida:
são 23 pares x 2 jeitos x 3 gráficos = 138 combinações. Decide no fechamento e opera na abertura do candle seguinte. Sem stop e sem alvo.

Como o agente escolhe, sem espiar: no começo de cada ano ele olha só os anos anteriores (desde 2021), dá uma nota a cada combinação e opera a
melhor no ano que vem. A nota é o retorno médio dividido pelo balanço (Sharpe diário), e vale a média com as vizinhas de período, porque uma
combinação boa cercada de ruins costuma ser sorte. Prova: 2022, 2023, 2024 e 2025, cada um operado com a escolha feita antes dele.

Duas provas, cada uma com a sua resposta (duas tentativas):
  Criptos: todas as que já tinham contrato na Binance em janeiro de 2021, com o mesmo peso. 0,05% de taxa e 0,05% de escorregão por ponta e o financiamento da época
  Ouro à vista (Dukascopy), custo da Pepperstone Razor: 0,0125% por ponta e 0,03% por dia de financiamento
Régua, só nos anos que a escolha não viu:
  1. lucro em 2022 a 2024 juntos e em 2025
  2. certeza de 95% em 2022 a 2024 e 80% em 2025, trocando o sinal de blocos de 28 dias
Só informação: Bitcoin sozinho (escorregão de 0,02%), sem custo, e a melhor combinação olhando os 5 anos de uma vez, que é o resultado enganoso.
2026 continua guardado. Dinheiro: 5.000, posição do tamanho do saldo, sem alavancagem, reinvestindo.
"""
import json
import os
import time

import numpy as np

import cacador_novas as V
import erros as E

AQUI = os.path.dirname(os.path.abspath(__file__))
H1, DIA = 3600000, 86400000
RAPIDAS, LENTAS, GRAFICOS = (5, 10, 20, 30, 50), (50, 100, 150, 200, 300), {"1 hora": 1, "4 horas": 4, "1 dia": 24}
GRADE = [(g, j, r, l) for g in GRAFICOS for j in ("filtro", "cruzamento") for r in RAPIDAS for l in LENTAS if l >= 2 * r]
D0, D1 = V.ms(2021) // DIA, V.ms(2026) // DIA
ANOS = [V.ms(a) // DIA - D0 for a in range(2021, 2027)]                      # onde cada ano começa, em dias
CRIPTO, BTC, OURO, ZERO = .001, .0007, .000125, 0.0                           # custo por ponta


def nome(c):
    return f"{c[0]}, {c[1]} {c[2]}/{c[3]}"


def juntar(s, h):
    """[tempo, abertura, fechamento] do gráfico de `h` horas, com as horas que existirem."""
    a = np.array([[v[0], v[1], v[4]] for v in s], dtype=float)
    g = (a[:, 0] // (h * H1)).astype(np.int64)
    i = np.flatnonzero(np.concatenate([[True], g[1:] != g[:-1]]))
    f = np.concatenate([i[1:], [len(a)]]) - 1
    return a[i, 0].astype(np.int64), a[i, 1], a[f, 2]


def media(f, n):
    out = np.full(len(f), np.nan)
    if len(f) >= n:
        c = np.cumsum(np.concatenate([[0], f]))
        out[n - 1:] = (c[n:] - c[:-n]) / n
    return out


def posicao(f, jeito, mr, ml):
    """O lado que cada fechamento manda ter no candle seguinte."""
    if jeito == "filtro":
        return np.where((f > mr) & (f > ml), 1, np.where((f < mr) & (f < ml), -1, 0))
    return np.where(mr > ml, 1, np.where(mr < ml, -1, 0))


def esperar_porta(lado, porta):
    """Posição nova só abre com a porta aberta; a que já existe segue até o próprio sinal de saída."""
    n = len(lado)
    if not n:
        return lado
    muda = np.concatenate([[True], lado[1:] != lado[:-1]])
    inicio = np.maximum.accumulate(np.where(muda, np.arange(n), 0))
    livre = np.minimum.accumulate(np.where(porta, np.arange(n), n)[::-1])[::-1]          # primeira hora livre a partir de cada uma
    return np.where(np.arange(n) >= livre[inicio], lado, 0)


def correr(s, custo, f=(), por_dia=0.0, porta=None):
    """(retorno por dia [combinação, dia], operações por combinação [(dia da entrada, resultado)], dias com preço)."""
    dias, ops, tem = np.zeros((len(GRADE), D1 - D0)), [], np.zeros(D1 - D0, dtype=bool)
    tx, base = V.Taxas(list(f)), {}
    for g, h in GRAFICOS.items():
        t, o, c = juntar(s, h)
        x = np.append(o[1:], c[-1])                                           # sai na abertura seguinte; o último, no fechamento
        k = np.searchsorted(tx.t, np.append(t, t[-1]), side="right")
        pago = tx.s[k[1:]] - tx.s[k[:-1]] if custo and len(tx.t) else np.zeros(len(t))
        d = t // DIA - D0
        base[g] = t, o, c, x / o - 1, pago, d, {n: media(c, n) for n in set(RAPIDAS + LENTAS)}, porta(s, h) if porta else None
        tem[np.unique(d[(d >= 0) & (d < D1 - D0)])] = True
    for q, (g, jeito, r, l) in enumerate(GRADE):
        t, o, c, ret, pago, d, m, aberta = base[g]
        lado = posicao(c, jeito, m[r], m[l])
        lado = np.concatenate([[0], (lado if aberta is None else esperar_porta(lado, aberta))[:-1]])       # decide no fechamento, vale no candle seguinte
        antes = np.concatenate([[0], lado[:-1]])
        espera = np.concatenate([[0], np.diff(t)]) / DIA                       # noites e fins de semana contam no financiamento
        z = lado * ret - custo * np.abs(lado - antes) - lado * pago - (por_dia * np.abs(antes) * espera if custo else 0)
        ok = (d >= 0) & (d < D1 - D0)
        dias[q] = np.bincount(d[ok], z[ok], minlength=D1 - D0)
        novo = np.flatnonzero((lado != antes) & (lado != 0))
        if len(novo):
            fim = np.concatenate([novo[1:], [len(t)]])
            soma = np.concatenate([[0], np.cumsum(lado * ret - lado * pago)])
            troca = np.flatnonzero(lado != antes)
            sai = np.append(troca, len(t))[np.searchsorted(troca, novo) + 1]
            ops.append((d[novo], soma[sai] - soma[novo] - (2 * custo + (por_dia * (t[np.minimum(sai, len(t) - 1)] - t[novo]) / DIA if custo else 0))))
        else:
            ops.append((np.zeros(0, int), np.zeros(0)))
    return dias, ops, tem


def juntas(partes):
    """Carteira com o mesmo peso em cada moeda que existia no dia."""
    n = np.sum([p[2] for p in partes], axis=0)
    return np.sum([p[0] for p in partes], axis=0) / np.maximum(n, 1), [(np.concatenate([p[1][q][0] for p in partes]), np.concatenate([p[1][q][1] for p in partes])) for q in range(len(GRADE))]


def notas(dias, a, b):
    """Sharpe diário de cada combinação entre os dias a e b, na média com as vizinhas."""
    x = dias[:, a:b]
    s = x.mean(1) / np.maximum(x.std(1), 1e-9)
    s = np.where(x.std(1) > 1e-9, s, -9)
    out = np.zeros(len(GRADE))
    for q, (g, j, r, l) in enumerate(GRADE):
        i, k = RAPIDAS.index(r), LENTAS.index(l)
        out[q] = np.mean([s[w] for w, (g2, j2, r2, l2) in enumerate(GRADE) if (g2, j2) == (g, j) and abs(RAPIDAS.index(r2) - i) + abs(LENTAS.index(l2) - k) <= 1])
    return out


def medir(x, ops=None, de=0):
    """Retrato de uma sequência de retornos diários que começa no dia `de`."""
    c = 5000 * np.cumprod(1 + np.maximum(x, -1))
    topo = np.maximum.accumulate(np.concatenate([[5000], c]))[1:]
    r = dict(soma=round(float(x.sum()) * 100, 1), por_ano=round(float(x.mean()) * 36525, 1), saldo=round(float(c[-1]), 0), maior_queda=round(float((1 - c / topo).max()) * 100, 1),
             certeza=round(E.certeza(x, (np.arange(len(x)) + de + D0) * DIA, 28), 4))
    if ops is not None and len(ops):
        g, p = ops[ops > 0].sum(), -ops[ops <= 0].sum()
        r.update(operacoes=len(ops), acerto=round(float((ops > 0).mean()) * 100, 1), fator_de_lucro=round(float(g / p), 3) if p else None)
    return r


def prova(dias, ops, guarda=None):
    """Anda ano a ano: escolhe com o passado, opera o ano seguinte."""
    fora, feitas, passos = np.zeros(ANOS[-1]), {}, []
    for k in range(1, 5):
        a, b = ANOS[k], ANOS[k + 1]
        q = int(np.argmax(notas(dias, 0, a)))
        d, r = ops[q]
        fora[a:b], feitas[k] = dias[q, a:b], r[(d >= a) & (d < b)]
        no_ano = dias[:, a:b].sum(1)
        passos.append(dict(ano=2021 + k, escolha=nome(GRADE[q]), antes=medir(dias[q, :a], r[(d >= 0) & (d < a)]), no_ano=medir(fora[a:b], feitas[k], a),
                           meio_da_grade=round(float(np.median(no_ano)) * 100, 1), posicao=int((no_ano > no_ano[q]).sum()) + 1))
    e = medir(fora[ANOS[1]:ANOS[4]], np.concatenate([feitas[k] for k in (1, 2, 3)]), ANOS[1])
    c = medir(fora[ANOS[4]:], feitas[4], ANOS[4])
    t = medir(fora[ANOS[1]:], np.concatenate(list(feitas.values())), ANOS[1])
    if guarda is not None:
        guarda.append(fora)
    melhor = int(np.argmax(dias.mean(1) / np.maximum(dias.std(1), 1e-9)))
    return dict(passos=passos, prova=e, conferencia=c, tudo=t, passou=bool(e["soma"] > 0 and c["soma"] > 0 and e["certeza"] >= .95 and c["certeza"] >= .80),
                enganosa=dict(escolha=nome(GRADE[melhor]), **medir(dias[melhor], ops[melhor][1][ops[melhor][0] >= 0])), com_lucro=int((dias.sum(1) > 0).sum()), combinacoes=len(GRADE))


def um(a):
    return correr(*a)


def principal():
    from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
    import dukas
    corta = lambda s: [v for v in s if V.ms(2020) <= v[0] < V.ms(2026)]
    ouro = corta(dukas.ler("XAUUSD"))
    assert len(ouro) > 25000, f"ouro incompleto: {len(ouro)}"
    out = dict(feito=int(time.time() * 1000), ouro=prova(*juntas([correr(ouro, OURO, (), .0003)])), ouro_sem_custo=prova(*juntas([correr(ouro, ZERO)])))
    print("ouro", json.dumps(out["ouro"], ensure_ascii=False), flush=True)
    with ThreadPoolExecutor(16) as ex:
        dados = {m: (s, f) for m, s, f in ex.map(V.baixar, V.contratos_de("2021-01")) if len(s) > 24 * 60}
    b, bf = dados["BTCUSDT"]
    out["bitcoin"], out["bitcoin_sem_custo"] = prova(*juntas([correr(b, BTC, bf)])), prova(*juntas([correr(b, ZERO)]))
    out["moedas"] = len(dados)
    with ProcessPoolExecutor() as ex:
        for k, c in (("criptos", CRIPTO), ("criptos_sem_custo", ZERO)):
            out[k] = prova(*juntas(list(ex.map(um, [(s, c, f) for s, f in dados.values()]))))
    with open(os.path.join(AQUI, "docs", "duas_medias.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    principal()
