"""Parado, saída e volta até a metade: o primeiro desafio de padrão do Anderson. Escrito em 31/12/2026, antes de ver qualquer resultado.

Ele comparou os movimentos do Bitcoin de 22 a 31/12/2026 e marcou a semelhança mais forte: a alta sai de um trecho parado, e cada topo
devolve perto de metade da subida ou mais. A regra compra essa devolução. Gráfico de 4 horas; a venda é o espelho:
  1. parado: os 6 candles anteriores (1 dia) cabem numa faixa de até 2,5 oscilações (ATR de 14)
  2. saída: um candle verde fecha acima da faixa, com corpo de 60% ou mais e tamanho de pelo menos 1 oscilação
  3. a subida, do chão da faixa até o topo feito depois, chega a pelo menos 2 vezes a altura da faixa
  4. ordem limite de compra na metade dessa subida. Se o topo sobe, a ordem sobe junto, no fechamento de cada candle.
     Morre se o preço tocar o chão antes ou depois de 30 candles (5 dias)
  5. stop 0,1 oscilação abaixo do chão, alvo de 2 vezes o risco (piso do Anderson), no máximo 14 dias
Uma posição por moeda. A posição é seguida de hora em hora. Na dúvida, foi stop; na hora em que a ordem é pega, o alvo não conta.

Moedas: todas as que já tinham contrato na Binance em janeiro de 2021, inclusive as que morreram, para ninguém ser escolhido por ter dado certo.
Custos: 0,02% na ordem limite, 0,05% a mercado, escorregão de 0,15% no stop e 0,05% a mercado, e o financiamento que foi pago na época.

Régua, uma tentativa, estudo de 2021 a 2024 e conferência em 2025. 2026 continua guardado:
  1. lucro médio por operação nos dois períodos, já com custos
  2. certeza de 95% no estudo e 80% na conferência de que o lucro não é sorte, trocando o sinal de blocos de 28 dias
  3. pelo menos 100 operações no estudo e 20 na conferência
  Quem passa vira candidata: conta fantasma por 90 dias.
Só informação, sem aprovar: Bitcoin sozinho, compras, vendas, com e sem outro fundo na mesma região (a marca B dele), sem custo,
entrar já na saída em vez de esperar a metade, e a mesma aposta feita na mesma moeda em 12 outros momentos (5 a 60 candles depois).
Os dias que ele marcou, de 22 a 31/12/2026, entram à parte: a regra nasceu deles, então não servem de prova.
Dinheiro: o plano de 31/12, em `balanco.dinheiro`: 5.000, 3% do saldo por operação, reinvestindo, desliga em 3.000.
"""
import json
import os
import time

import numpy as np

import balanco as B
import cacador_novas as V
import erros as E
import priceaction as P
import repique as R

AQUI = os.path.dirname(os.path.abspath(__file__))
H1, H4 = R.H1, 4 * R.H1
CAIXA, ALTURA, CORPO, TAMANHO, PERNA, VALE, FOLGA, ALVO, PRAZO = 6, 2.5, .6, 1.0, 2.0, 30, .1, 2, 14 * 24
CUSTO, ZERO = V.NOVO, (0.0, 0.0, 0.0, 0.0)                  # limite, a mercado, escorregão no stop, escorregão a mercado


def saidas(v):
    """[(candle da saída, chão, altura da faixa, oscilação, tem outro fundo na mesma região)], só com o que já fechou."""
    out = []
    for i in range(14 + CAIXA, v.n):
        A, teto, chao = v.a[i - 1], v.h[i - CAIXA:i].max(), v.l[i - CAIXA:i].min()
        faixa = v.h[i] - v.l[i]
        if not A > 0 or teto - chao > ALTURA * A or v.c[i] <= teto or v.c[i] - v.o[i] < CORPO * faixa or faixa < TAMANHO * A:
            continue
        piso = min(chao, v.l[i])
        outro = any(i - 42 <= j < i - CAIXA and j + P.LADO <= i and abs(v.l[j] - piso) <= A for j in v.fundos)
        out.append((i, float(piso), float(teto - chao), float(A), outro))
    return out


def pegar(p, v, onde, x):
    """(hora em que a ordem da metade é pega, preço, topo) ou None."""
    i, piso, altura, A, _ = x
    topo = v.h[i]
    for j in range(i, min(i + VALE, v.n)):
        topo = max(topo, v.h[j])
        if j > i and v.l[j] <= piso:
            return None
        if topo - piso < PERNA * altura:
            continue
        ordem = (topo + piso) / 2
        for k in range(int(onde[j]), p.n):
            if p.t[k] >= v.t[j] + 2 * H4:
                break
            if p.o[k] <= piso - FOLGA * A:
                return None
            if p.l[k] < ordem:                                    # tem de passar da ordem, não só encostar
                return k, float(min(ordem, p.o[k])), float(topo)
    return None


def levar(p, k, e, dist, custo, limite=True):
    """(resultado em riscos sem o financiamento, hora da saída, motivo). `limite`: pega no meio da hora k."""
    tl, tm, es, em = custo
    if not limite:
        e += abs(e) * em
    stop, alvo, fim = e - dist, e + ALVO * dist, min(k + PRAZO, p.n - 1)
    s, b = p.l[k:fim] <= stop, p.h[k:fim] >= alvo
    if limite and len(b):
        b[0] = False
    ks, kb = int(s.argmax()) if s.any() else PRAZO, int(b.argmax()) if b.any() else PRAZO
    if ks <= kb and ks < PRAZO:
        j, motivo, taxa = k + ks, "stop", tm
        sai = min(p.o[j], stop) if ks else stop
        sai -= abs(sai) * es
    elif kb < PRAZO:
        j, sai, taxa, motivo = k + kb, alvo, tl, "alvo"
    else:
        j, sai, taxa, motivo = fim, p.o[fim] - abs(p.o[fim]) * em, tm, "prazo" if k + PRAZO < p.n else "aberta"
    return float((sai - e - abs(e) * (tl if limite else tm) - abs(sai) * taxa) / dist), j, motivo


def operar(s, f=(), custo=CUSTO, esperar=True, comparar=True):
    """As operações de uma moeda, uma de cada vez. `f`: [(hora, taxa de financiamento)]. `esperar`: na metade ou já na saída."""
    tx, c, pistas = V.Taxas(list(f)), R.juntar(s, 4), []
    if len(c) < 60:
        return []
    for lado in (1, -1):
        p, v = P.Serie(s, lado), P.Leitura(c, lado)
        onde = np.searchsorted(p.t, v.t + H4)
        for x in saidas(v):
            i, piso, _, A, outro = x
            if esperar:
                y = pegar(p, v, onde, x)
            else:
                k = int(onde[i])
                y = (k, float(p.o[k]), float(v.h[i])) if k < p.n and p.t[k] == v.t[i] + H4 else None
            if y and y[1] - (piso - FOLGA * A) > 0:
                pistas.append((y[0], lado, y[1], y[1] - (piso - FOLGA * A), outro, int(v.t[i] + H4), y[2], p, v, onde))
    ops, livre = [], 0
    for k, lado, e, dist, outro, sinal, topo, p, v, onde in sorted(pistas, key=lambda q: q[:2]):
        if k < livre:
            continue
        r, j, motivo = levar(p, k, e, dist, custo, esperar)
        livre = j + 1
        fin = lambda a, b, q, d: lado * tx.entre(int(p.t[a]), int(p.t[b])) * abs(q) / d if any(custo) else 0
        z, par = int(np.searchsorted(v.t, p.t[k], side="right")) - 1, []
        for m in P.ESPACOS if comparar else ():                      # a mesma aposta, na mesma moeda, em outro momento
            if z + m < v.n and (w := int(onde[z + m])) + PRAZO < p.n and v.a[z] > 0 and v.a[z + m] > 0:
                d = dist / v.a[z] * v.a[z + m]
                rr, jj, _ = levar(p, w, float(p.o[w]), d, custo, esperar)
                par.append(rr - fin(w, jj, p.o[w], d))
        ops.append(dict(lado=lado, sinal=sinal, t=int(p.t[k]), ate=int(p.t[j]), e=abs(e), stop=abs(e - dist), alvo=abs(e + ALVO * dist), topo=abs(topo), d=dist / abs(e),
                        r=r - fin(k, j, e, dist), financ=fin(k, j, e, dist), motivo=motivo, outro=bool(outro), par=float(np.mean(par)) if len(par) == len(P.ESPACOS) else None))
    return ops


def medir(ops, a, b):
    x = [t for t in ops if a <= t["t"] < b]
    if not x:
        return dict(n=0, media=0.0, certeza=0.0)
    r, d = [t["r"] for t in x], [(t["r"] - t["par"], t["t"]) for t in x if t["par"] is not None]
    return dict(n=len(x), acerto=round(float(np.mean([v > 0 for v in r])), 4), alvos=round(float(np.mean([t["motivo"] == "alvo" for t in x])), 4), media=round(float(np.mean(r)), 4), soma=round(float(sum(r)), 2),
                certeza=round(E.certeza(r, [t["t"] for t in x], 28), 4), vantagem=round(float(np.mean([q[0] for q in d])), 4) if d else None,
                certeza_vantagem=round(E.certeza([q[0] for q in d], [q[1] for q in d], 28), 4) if d else None,
                anos={str(y): [len(q), round(float(np.mean(q)), 4)] for y in range(2021, 2026) if (q := [t["r"] for t in x if time.gmtime(t["t"] / 1000).tm_year == y])})


def periodos(ops):
    return {n: medir(ops, a, b) for n, a, b in V.PERIODOS + [("tudo", V.PERIODOS[0][1], V.PERIODOS[-1][2])]}


def dentro(ops):
    """Só o que aconteceu entre 2021 e 2025. Se a moeda morreu ou os preços acabaram com a posição aberta, vale o último preço."""
    return [t for t in ops if V.PERIODOS[0][1] <= t["t"] and t["ate"] < V.PERIODOS[-1][2]]


def de_uma(a):
    m, s, f = a
    return [[dict(t, ativo=m) for t in dentro(operar(s, f, c, w))] for c, w in ((CUSTO, True), (ZERO, True), (CUSTO, False))]


def analisar(dados):
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor() as ex:
        partes = list(ex.map(de_uma, [(m, s, f) for m, (s, f) in dados.items()]))
    ops, zero, ja = ([t for q in partes for t in q[n]] for n in range(3))
    z = periodos(ops)
    info = {"só Bitcoin": [t for t in ops if t["ativo"] == "BTCUSDT"], "compras": [t for t in ops if t["lado"] > 0], "vendas": [t for t in ops if t["lado"] < 0], "com outro fundo na região": [t for t in ops if t["outro"]],
            "sem outro fundo na região": [t for t in ops if not t["outro"]], "sem custo": zero, "entrar já na saída": ja}
    fila = sorted((dict(t=t["t"], fim=t["ate"], r=t["r"], d=t["d"], acao=t["ativo"]) for t in ops), key=lambda o: (o["t"], o["acao"]))
    return dict(resultado=z, candidata=V.candidata(z), informa={k: periodos(v) for k, v in info.items()}, dinheiro={n: B.dinheiro(fila, a, b) for n, a, b in V.PERIODOS + [("tudo", V.PERIODOS[0][1], V.PERIODOS[-1][2])]})


def marcados():
    """O Bitcoin dos dias que o Anderson marcou, na OKX. Só ilustração."""
    import okx
    from pesquisa import ler_com_limite
    from rodada import ms
    s = okx.candles("BTC-USDT-SWAP", ms("2026-12-10"), int(time.time() * 1000) // H1 * H1, ler_com_limite, "1H", 0)
    return [t for t in operar(s) if t["t"] >= ms("2026-12-22")]


def principal():
    from concurrent.futures import ThreadPoolExecutor
    nomes = V.contratos_de("2021-01")
    assert len(nomes) > 60 and "BTCUSDT" in nomes, "a lista de janeiro de 2021 não veio como se esperava"
    with ThreadPoolExecutor(16) as ex:
        dados = {m: (s, f) for m, s, f in ex.map(V.baixar, nomes) if len(s) > 24 * 60}
    print(len(dados), "moedas", flush=True)
    x = dict(feito=int(time.time() * 1000), moedas=len(dados), **analisar(dados))
    try:
        x["marcados"] = marcados()
    except Exception as e:                                        # a ilustração não pode derrubar o teste
        x["marcados"] = f"não deu para ler: {e}"
    with open(os.path.join(AQUI, "docs", "metade.json"), "w", encoding="utf-8") as f:
        json.dump(x, f, ensure_ascii=False)
    print(json.dumps(x, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    principal()
