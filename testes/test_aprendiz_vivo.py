import os, sys
sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."), os.path.dirname(os.path.abspath(__file__))]
import numpy as np
import aprendiz as A
import aprendiz_vivo as V
from motor import DIA

T0 = 1798650000000
TESTE = dict(traders=dict(nosso=dict(vigor=[dict(q=3, exige=1, regra="x")], prova=None)))


def cacador(k, dias, efeito=.2, por_dia=3):
    """Entradas do Caçador como ele publica. `efeito`: quanto o candle forte muda a chance de acerto."""
    g, out = np.random.default_rng(k), []
    for i in range(int(dias * por_dia)):
        t = T0 + int(i / por_dia * DIA) // A.H1 * A.H1
        p = [1, 1, 1] + [int(v) for v in g.integers(0, 2, 7)]
        ganha, ate = g.random() < .34 + (efeito if p[6] else -efeito), t + A.H1 * int(g.integers(2, 60))
        lado, aberta = int(g.choice([-1, 1])), ate > T0 + dias * DIA
        out.append(dict(ativo=f"M{g.integers(30)}", nome="M", lado=lado, nota=sum(p), pontos=p, sinal=t, desde=t + A.H1, entrada=100.0, qtd=5.0, stop=100 - 2 * lado, alvo=100 + 4 * lado, res=19.4 if ganha else -10.6,
                        agito=int(g.integers(2)), largo=0, btc=int(g.integers(-1, 2)), aberta=aberta, ate=None if aberta else ate, motivo=None if aberta else "alvo" if ganha else "stop"))
    return dict(ops=out)


def test_comeco():
    c = cacador(1, 10)
    velha = {k: v for k, v in c["ops"][0].items() if k not in ("agito", "btc")}
    d = V.montar(dict(ops=[velha] + c["ops"][1:]), T0, T0 + 10 * DIA, {}, TESTE, [])
    assert d["fechadas"]["n"] + d["abertas"] == 29 and d["versao"] == "1.0" and not d["vigor"] and not d["esperando"] and not d["pistas"]
    x = d["desafiante"]
    assert x["herdada"] and x["regra"] == "só com candle de confirmação forte" and x["aceitas"]["n"] + x["recusadas"]["n"] == d["fechadas"]["n"] and d["revisao"] == T0 + 90 * DIA
    a, t = d["autopsias"][0], max((t for t in c["ops"][1:] if not t["aberta"]), key=lambda t: t["ate"])
    assert a["ate"] == t["ate"] and len(a["faltou"]) == 7 - sum(t["pontos"][3:]) and ("candle de confirmação fraco" in a["faltou"]) == (not t["pontos"][6]) and abs(a["r"] - t["res"] / 10) < 1e-9 and a["motivo"].startswith("bateu")
    assert V.montar(dict(ops=[]), T0, T0 + DIA, {}, None, [])["desafiante"] is None and V.montar(dict(ops=[]), T0, T0 + DIA, {}, dict(traders=dict(nosso=dict(vigor=[], prova=None))), [])["desafiante"] is None


def test_so_entra_com_aprovacao():
    c = cacador(2, 300)
    f = lambda ap, dias: V.montar(dict(ops=[t for t in c["ops"] if t["sinal"] < T0 + dias * DIA]), T0, T0 + dias * DIA, ap, TESTE, [])
    d = f({}, 95)
    assert d["versao"] == "1.0" and [x["regra"] for x in d["esperando"]] == ["só com candle de confirmação forte"] and not d["desafiante"] and not d["vigor"]
    k = d["esperando"][0]["codigo"]
    d = f({}, 290)                                                                     # sem resposta, nada muda e nada novo aparece
    assert d["versao"] == "1.0" and [x["codigo"] for x in d["esperando"]] == [k] and not d["desafiante"]
    sim = {k: dict(resposta="sim", t=T0 + 96 * DIA)}
    d = f(sim, 100)
    assert d["versao"] == "1.1" and d["vigor"][0]["desde"] == T0 + 96 * DIA and not d["esperando"] and d["diario"][-1]["tipo"] == "aprovada" and d["vigor"][0]["recusadas"]["n"] > 0
    assert f(sim, 95)["versao"] == "1.0"                                               # resposta não vale antes da hora
    d = f({k: dict(resposta="nao", t=T0 + 96 * DIA)}, 290)
    assert d["versao"] == "1.0" and not d["esperando"] and any(x["tipo"] == "recusada" for x in d["diario"]) and (not d["desafiante"] or d["desafiante"]["q"] != 3)


def test_descarta_o_que_nao_presta():
    c = cacador(3, 100, efeito=-.2)                                                    # ao vivo, o candle forte só atrapalha
    d = V.montar(c, T0, T0 + 95 * DIA, {}, TESTE, [])
    assert not d["esperando"] and not d["vigor"] and any(x["tipo"] == "descartada" for x in d["diario"])


def test_livro():
    ev = [dict(t=5, id="BTC01", tipo="entrou", lado=1), dict(t=9, id="BTC01", tipo="saiu", lado=1, motivo="stop", res=-10.0), dict(t=7, id="OURO", tipo="saiu", lado=1, motivo="alvo", res=20.0)]
    l = V.anotar([], dict(eventos=ev))
    assert [x["id"] for x in l] == ["OURO", "BTC01"] and V.anotar(l, dict(eventos=ev)) == l and V.anotar(l, None) == l and l[1]["motivo"] == "bateu no stop"


def test_efeito():
    """Os números conferidos em 31/12/2026: com o teto de 5 vagas, exigir candle forte mexe em 5 decisões de 2025 e soma 0,22 risco."""
    ano = 1735689600000
    ops = [dict(t, aberta=False, ate=t["ate"] + A.H1) for t in A.passado()]
    f = dict(q=3, exige=1)
    x = V.efeito([t for t in ops if ano <= t["desde"] < ano + 365 * DIA], f)
    assert (x["sem"]["n"], x["sem"]["soma"], x["com"]["n"], x["com"]["soma"]) == (59, 6.19, 56, 6.41) and x["mudou"] == 5 and x["saldo"] == .22
    assert x["evitou"] == dict(n=3, soma=3.29) and x["custou"] == dict(n=1, soma=1.96) and x["entrou"] == dict(n=1, soma=-1.11), x
    assert V.efeito([], f)["mudou"] == 0


def test_inconclusiva():
    d = V.montar(cacador(5, 95, por_dia=.2), T0, T0 + 95 * DIA, {}, TESTE, [])
    assert [x["tipo"] for x in d["diario"]] == ["inconclusiva"] and d["desafiante"]["efeito"]["sem"]["n"] >= 0


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f(), print("ok", n)
