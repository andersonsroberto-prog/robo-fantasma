"""Confere o teste das ações depois do balanço em mercados inventados, antes de qualquer preço real."""
import os, sys
sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")]
import datetime
import numpy as np
import balanco as B

DIAS = [d for d in range(B.DE // B.DIA, B.ATE // B.DIA) if (d + 3) % 7 < 5]


def acao(o, h, l, c, horas=()):
    return B.Acao("X", [[DIAS[i] * B.DIA, o[i], h[i], l[i], c[i]] for i in range(len(o))], list(horas))


def parada(n=200, faixa=1.0):
    return [np.full(n, 100.0), np.full(n, 100 + faixa / 2), np.full(n, 100 - faixa / 2), np.full(n, 100.0)]


def mundo(k, quantas=150, puxa=0.0, sobe=0.0, comum=.01, propria=.016):
    """Ações com um pedaço comum, 4 balanços por ano em temporada e um salto no dia. puxa: quanto do salto continua nos 20 pregões seguintes."""
    g, n = np.random.default_rng(k), len(DIAS)
    m = g.standard_t(5, n) / (5 / 3) ** .5 * comum + sobe / 252
    acoes = []
    for q in range(quantas):
        r, horas, j = m * g.uniform(.6, 1.4) + g.standard_t(5, n) / (5 / 3) ** .5 * propria, [], int(g.integers(5, 40))
        while j < n - 2:
            salto = g.normal(0, .06)
            r[j] += salto
            r[j + 1:j + 21] += puxa * salto / 20
            h = datetime.datetime.fromtimestamp(DIAS[j] * 86400, datetime.timezone.utc) + datetime.timedelta(hours=12)     # 7h ou 8h em Nova York
            horas.append(h.strftime("%Y-%m-%dT%H:%M:%S.000Z"))
            j += int(g.integers(60, 67))
        c = 100 * np.exp(np.cumsum(r))
        ant = np.concatenate([[100], c[:-1]])
        o = ant * np.exp(.4 * r)
        s = abs(g.normal(0, propria * .5, (2, n)))
        a = B.Acao(f"A{q}", [[DIAS[i] * B.DIA, o[i], max(o[i], c[i]) * (1 + s[0][i]), min(o[i], c[i]) * (1 - s[1][i]), c[i]] for i in range(n)], horas)
        acoes.append(a)
    c = 100 * np.exp(np.cumsum(m))
    return acoes, B.Acao("SPY", [[DIAS[i] * B.DIA] + [c[i]] * 4 for i in range(n)], [])


def test_hora_da_sec():
    d = lambda s: datetime.datetime.fromtimestamp(B.dia_da_reacao(s) / 1000, datetime.timezone.utc).strftime("%Y-%m-%d")
    assert d("2024-02-01T21:30:00.000Z") == "2024-02-02"                      # 16h30 de inverno: reage no dia seguinte
    assert d("2024-08-01T20:30:00.000Z") == "2024-08-02"                      # 16h30 de verão
    assert d("2024-02-01T20:30:00.000Z") == "2024-02-01"                      # 15h30 de inverno: mesmo dia
    assert d("2024-02-01T12:00:00.000Z") == "2024-02-01" and d("2024-02-02T01:00:00.000Z") == "2024-02-02"


def test_conta_na_mao():
    o, h, l, c = parada()
    h[105] = 110                                                              # ATR de 1, stop a 2, alvo a 4
    a = acao(o, h, l, c)
    x = B.operar(a, 100, 1)
    dias = DIAS[105] - DIAS[101]
    assert x["motivo"] == "alvo" and abs(x["r"] - (4 - .00105 * 100 - .00105 * 104 - .0003 * dias * 100) / 2) < 1e-9
    x = B.operar(a, 100, -1)
    assert x["motivo"] == "stop" and abs(x["r"] + (2 + .00105 * 100 + .00205 * 102) / 2) < 1e-9
    assert B.operar(a, 110, 1)["motivo"] == "prazo" and B.operar(a, 110, 1)["fim"] == a.t[111 + 20]
    assert B.operar(a, 195, 1)["motivo"] == "acabou"


def test_abriu_alem_do_stop_e_stop_antes():
    o, h, l, c = parada()
    o[105], h[105], l[105], c[105] = 90, 91, 89, 90
    assert B.operar(acao(o, h, l, c), 100, 1)["r"] < -5
    o, h, l, c = parada()
    h[105], l[105] = 120, 80
    assert B.operar(acao(o, h, l, c), 100, 1)["motivo"] == "stop" and B.operar(acao(o, h, l, c), 100, -1)["motivo"] == "stop"


def test_nao_ve_o_futuro():
    """Trocar tudo depois do dia da reação não muda quem é escolhido nem o lado."""
    A, spy = mundo(3, 40)
    f, _ = B.separar(B.surpresas(A, spy))
    corte = f[len(f) // 2][0]
    antes = [(x[0], x[2].codigo, round(x[1], 9)) for x in f if x[0] <= corte]
    for a in A + [spy]:
        z = a.t > corte
        for q in (a.o, a.h, a.l, a.c):
            q[z] *= 3
        a.ret = np.concatenate([[0], np.diff(np.log(a.c))])
    f, _ = B.separar(B.surpresas(A, spy))
    assert antes == [(x[0], x[2].codigo, round(x[1], 9)) for x in f if x[0] <= corte]


def test_quarto_mais_forte():
    A, spy = mundo(4, 80)
    f, w = B.separar(B.surpresas(A, spy))
    assert .2 < len(f) / (len(f) + len(w)) < .3


def test_dinheiro():
    a, b = B.PERIODOS[0][1:]
    f = lambda i, r, d=.05, n="X", dura=1: dict(t=a + i * B.DIA, fim=a + (i + dura) * B.DIA, r=r, d=d, acao=n, forca=1)
    x = B.dinheiro([f(i * 3, 1) for i in range(10)], a, b)
    assert abs(x["saldo"] - 5000 * 1.03 ** 10) < .02                          # o lucro entra no capital
    x = B.dinheiro([f(i * 3, -1) for i in range(60)], a, b)
    assert x["desligou"] and 2900 < x["saldo"] <= 3000                        # desliga perto de 3.000 e não abre mais nada
    x = B.dinheiro([f(0, 1, .01, str(i), 5) for i in range(9)], a, b)
    assert x["operacoes"] == 1 and abs(x["saldo"] - 5100) < .01               # stop de 1%: 3% de risco pediria 3 vezes o saldo, e o limite é 2
    assert B.dinheiro([f(0, 1, .5, str(i), 5) for i in range(9)], a, b)["operacoes"] == 5


def test_sorte_nao_passa_e_vantagem_aparece():
    v = lambda k, **q: B.julgar(B.rodar(B.separar(B.surpresas(*mundo(k, **q)))[0]))["candidata"]
    sorte = [v(k) for k in range(20)]
    alta = [v(100 + k, sobe=.15) for k in range(20)]                          # bolsa subindo 15% ao ano, sem vantagem nenhuma no balanço
    planta = [v(200 + k, puxa=.6) for k in range(10)]
    print("pura sorte:", sum(sorte), "de 20 | só bolsa em alta:", sum(alta), "de 20 | vantagem plantada:", sum(planta), "de 10")
    assert sum(sorte) + sum(alta) <= 3 and sum(planta) >= 8


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
            print("ok", n, flush=True)
