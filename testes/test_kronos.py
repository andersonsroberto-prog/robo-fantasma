"""A régua do Kronos tem de aprovar quem adivinha o futuro e reprovar quem chuta."""
import os
import random
import sys

sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."), os.path.dirname(os.path.abspath(__file__))]
import kronos_teste as K
import pesquisa_nova as N
from motor import DIA
from test_nova import T0, mundo

PR = [("estudo", T0 + 30 * DIA, T0 + 300 * DIA), ("conferencia", T0 + 300 * DIA, T0 + 500 * DIA)]


def previsoes(b, saber, r):
    out = {}
    for m, s in b.items():
        fech, linhas = {v[0] + N.H4: v[4] for v in s}, []
        for d in range(T0 + 25 * DIA, T0 + 495 * DIA, DIA):
            p, f = fech[d], fech[d + 3 * DIA]
            c = (.75 if f > p else .25) if r.random() < saber else r.choice((.3, .45, .55, .7))
            linhas.append([d, p, c, -.05, -.02, 0, .02, .05, .5, -.05, -.02, 0, .02, .05, f / p - 1])
        out[m] = {"3 dias": linhas}
    return out


def test_quem_sabe_passa():
    b = mundo(3, 6 * 510)
    r = K.avaliar(b, previsoes(b, .9, random.Random(1)), PR)
    assert all(x["aprovado"] for x in r["regras"]), r["regras"]
    assert r["visoes"]["3 dias"]["estudo"]["direcao"] > .85


def test_quem_chuta_nao_passa():
    passou = venceu = n = 0
    for k in range(12):
        b = mundo(100 + k, 6 * 510)
        r = K.avaliar(b, previsoes(b, 0, random.Random(k)), PR)
        passou += sum(x["aprovado"] for x in r["regras"])
        for x in r["regras"]:
            venceu += x["estudo"]["vence"] or 0
            n += 1
        assert .45 < r["visoes"]["3 dias"]["estudo"]["direcao"] < .55
    print("   vence em média", round(venceu / n, 2), "aprovadas", passou, "de", n)
    assert passou <= 2 and .3 < venceu / n < .7                                # em 200 mundos de sorte pura: média 0,50 e 0,5% de aprovação


def test_previsao_so_usa_candles_fechados():
    import kronos_prever as V
    H = V.H1
    s = [[T0 + k * H, 1, 2, .5, 1 + k, 3] for k in range(24 * 40)]
    for h, n in ((1, 100), (4, 50), (24, 20)):
        j = V.juntar(s, h)
        d = dict(v=j, onde={x[0]: i for i, x in enumerate(j)})
        quando = T0 + 30 * DIA
        velas, sel, fut = V.entrada(d, h * H, n, 5, quando)
        assert len(velas) == n and velas[-1][3] == 1 + 30 * 24 - 1            # último fechamento é o da hora que acabou de fechar
        assert fut[0] == V.selo(quando) and sel[-1] == V.selo(quando - h * H)
        assert V.entrada(d, h * H, 24 * 40, 5, quando) is None


def test_placar_confere_so_o_que_venceu():
    import kronos_vivo as L
    x = lambda q, p: dict(moeda="BTC", prazo="24 horas", quando=q, horas=1, passos=24, preco=100.0, p=p, baixo=-.02, alto=.02, real=None)
    l = [x(T0, .7), x(T0 + DIA, .3), x(T0 + 2 * DIA, .7)]
    precos = {"BTC": {T0 + 23 * L.H1: 101.0, T0 + 47 * L.H1: 105.0}}
    L.conferir(l, precos, T0 + 2 * DIA + L.H1)
    assert [a["real"] for a in l] == [.01, .05, None]
    assert L.resumo_placar(l) == {"24 horas": dict(n=2, certo=1, faixa=1)}


def test_certeza_segura_pelo_prazo():
    import kronos_certeza as C
    d = [[T0 + k * DIA] for k in range(10)]
    por = {T0 + (k + 1) * DIA: [0, 0, p] for k, p in enumerate([.5, .96, .5, .5, .5, .6, .03, .97, .5, .5])}
    assert C.alvo(d, por, 3) == [0, 1, 1, 1, 0, 0, -1, 1, 1, 1]
    assert C.alvo(d, por, 1) == [0, 1, 0, 0, 0, 0, -1, 1, 0, 0]
    b = mundo(3, 6 * 510)
    prev = previsoes(b, 1, random.Random(1))
    for m in prev:
        for x in prev[m]["3 dias"]:
            x[K.P] = .99 if x[K.P] > .5 else .01
    r = C.avaliar(b, prev, PR)
    assert r["regras"][0]["aprovado"] and r["acertos"]["3 dias"]["todas"]["0.95"]["certo"] == 1


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
            print("ok", n)
