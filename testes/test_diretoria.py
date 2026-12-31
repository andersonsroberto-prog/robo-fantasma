"""Os agentes de risco têm de somar certo e enxergar quando várias posições são a mesma aposta."""
import os
import random
import sys

sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")]
import diretoria as D
from motor import DIA

MO = ["BTC", "ETH", "SOL", "XRP", "LTC"]
T = 1798560000000


def diario(corr, semente=1, tendencia=0.0):
    r, out = random.Random(semente), {}
    com = [r.gauss(0, .03) for _ in range(75)]
    for m in MO:
        p, s = 100.0, []
        for k in range(75):
            o = p
            p *= 1 + tendencia + corr * com[k] + (1 - corr) * r.gauss(0, .03)
            s.append([T - (75 - k) * DIA, o, max(o, p) * 1.01, min(o, p) * .99, p])
        out[m] = s
    return out


def mundo(lados, stop=.1, preco=100.0, **extra):
    robos = [dict(id=f"{m}01", moeda=m, regra=0, estado="vendido", fechado=0, pos=None) for m in MO]
    for r, l in zip(robos, lados):
        if l:
            r["pos"] = dict(lado=l, entrada=preco, stop=preco * (1 - l * stop), alvo=None, qtd=1.0, desde=T - DIA)
    orb = dict(capital=1000.0, inicio=T - 2 * DIA, fechou=T, robos=robos, regras=[dict(nome="Vetor", aprovado=False)], moedas=[dict(moeda=m, preco=preco) for m in MO], eventos=[], momento=dict(robos=[], decide=T + DIA))
    dados = dict(capital=2500.0, atualizado=T, tendencia=dict(resultado=0.0, abertas=[], ultimas=[], parado=False))
    return dados, {**orb, **extra}


def regra(a, nome):
    return next(r for r in a["regras"] if r["nome"] == nome)


def test_mesma_aposta_disfarcada():
    d, o = mundo([-1] * 5)
    junto, solto = D.auditar(d, o, diario(1), T), D.auditar(d, o, diario(0), T)
    assert 0.99 < junto["apostas"] < 1.05 and not regra(junto, "Apostas de verdade")["ok"] and not regra(junto, "Todos do mesmo lado")["ok"]
    assert solto["apostas"] > 3 and regra(solto, "Apostas de verdade")["ok"]
    misto = D.auditar(*mundo([1, -1, 1, -1, 0]), diario(1), T)
    assert regra(misto, "Todos do mesmo lado")["ok"]


def test_stops_e_choque():
    d, o = mundo([-1, -1, 1, 0, 0], stop=.03)
    a = D.auditar(d, o, diario(.5), T)
    assert a["exposto"] == 300 and abs(a["stops"] - (9 + 300 * D.TAXA)) < .01
    assert a["cai5"] == 5 + 5 - 3 and a["sobe5"] == -3 - 3 + 5                 # quem perde para no stop de 3%
    o["moedas"][0]["preco"] = 104.0                                             # passou do stop de 103
    assert not regra(D.auditar(d, o, diario(.5), T), "Preço além do stop")["ok"]


def test_sem_posicao_nao_quebra():
    a = D.auditar(*mundo([0] * 5), diario(.5), T)
    assert a["exposto"] == 0 and a["alertas"] == 0 and a["apostas"] is None


def test_dados_velhos():
    d, o = mundo([0] * 5)
    assert not regra(D.auditar(d, o, diario(.5), T + 5 * D.H1), "Dados em dia")["ok"]


def test_contra_aponta_a_tendencia():
    d, o = mundo([-1, 0, 0, 0, 0])
    pesq = dict(regras=[dict(nome="Vetor", minutos=60, tempos={"60": dict(estudo=dict(vence=.51))})])
    c = D.contra(d, o, diario(.5, tendencia=.02), {"BTC": -.0003}, pesq)[0]
    t = " ".join(c["contra"])
    assert "subiu" in t and "financiamento" in t and "51%" in t, t
    c = D.contra(d, o, diario(.5, tendencia=-.01), {"BTC": .0003}, pesq)[0]
    assert "financiamento" not in " ".join(c["contra"]) and "vai contra" not in " ".join(c["contra"])


def test_uma_manha_por_dia():
    d, o = mundo([-1] * 5, eventos=[dict(t=T - DIA, id="BTC01", tipo="entrou", lado=-1), dict(t=T + 3 * D.H1, id="ETH01", tipo="saiu", lado=-1, motivo="stop", res=-9.0)])
    r = D.auditar(d, o, diario(1), T)
    sete = D.manha(T)
    assert (sete + D.FUSO) % DIA == 7 * D.H1 and sete <= T < sete + DIA
    v = dict(manhas=D.relatorio(d, o, r, [], None, T))
    assert len(v["manhas"]) == 1 and v["manhas"][0]["abriu"] == 1 and v["manhas"][0]["fechadas"] == 0
    assert D.relatorio(d, o, r, [], v, sete + DIA - 1) == v["manhas"]           # a mesma manhã não é reescrita
    n = D.relatorio(d, o, r, [], v, sete + DIA + 60000)
    assert len(n) == 2 and n[1]["fechadas"] == 1 and n[1]["abriu"] == 0 and n[0] == v["manhas"][0]


def test_numeros_em_portugues():
    assert D.dinheiro(-1234.5) == "−US$ 1.234,50" and D.dinheiro(3, True) == "+US$ 3,00" and D.pct(-.1234) == "−12,3%"


def test_ouro_entra_na_conta():
    d, o = mundo([-1, 0, 0, 0, 0])
    antes = D.auditar(d, o, diario(.5), T)
    pos = dict(lado=1, entrada=3500.0, stop=3465.0, alvo=3570.0, qtd=.2, desde=T - 3 * D.H1)
    o["ouro"] = dict(fechou=T, robo=dict(id="OURO", moeda="XAU", regra=None, estado="comprado", fechado=-5.0, preco=3510.0, pos=pos))
    o["eventos"] = [dict(t=T - 2 * D.H1, id="OURO", tipo="entrou", lado=1, preco=3500.0)]
    a = D.auditar(d, o, diario(.5), T)
    assert a["posicoes"] == 2 and abs(a["exposto"] - antes["exposto"] - 702) < .01 and a["capital"] == antes["capital"] + 1000
    r = D.resultados(d, o)
    assert abs(r["Ouro"] - (-5 + 2 - .2 * 7010 * D.TAXA_OURO)) < .01 and r["Órbita"] == D.resultados(*mundo([-1, 0, 0, 0, 0]))["Órbita"]
    assert [x["robo"] for x in D.movimentos(d, o, T - DIA, T)[0]] == ["Ouro"]
    o["ouro"]["fechou"] = T - 5 * D.H1
    assert not regra(D.auditar(d, o, diario(.5), T), "Dados em dia")["ok"]
    o["ouro"] = None
    assert "Ouro" not in D.resultados(d, o) and D.auditar(d, o, diario(.5), T)["posicoes"] == 1


def test_financiamento():
    d, o = mundo([-1, 0, 0, 0, 0])
    antes, r0 = D.auditar(d, o, diario(.5), T), D.resultados(d, o)
    o["financiamento"] = dict(vale="sempre", capital=1000.0, contas=dict(sempre=dict(total=1003.456, pos=[dict(folga=.46), dict(folga=.12)]), paga=dict(total=5, pos=[])))
    r, x = D.auditar(d, o, diario(.5), T), D.resultados(d, o)
    g = next(k for k in r["regras"] if k["nome"] == "Garantia do financiamento")
    assert x["Financiamento"] == 3.46 and {k: v for k, v in x.items() if k in r0} == r0 and r["exposto"] == antes["exposto"]
    assert not g["ok"] and "12%" in g["texto"] and r["alertas"] == antes["alertas"] + 1


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
            print("ok", n)
