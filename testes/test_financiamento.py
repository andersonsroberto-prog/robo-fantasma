import os, sys
sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")]
import numpy as np
import financiamento as F


def mundo(k=0, n=3 * 365 * 3, moedas=("BTCUSDT", "ETHUSDT"), vol=.0, taxa=.0001, base=.0, pulo=None):
    g, m = np.random.default_rng(k), len(moedas)
    x = np.cumsum(g.normal(0, vol, (m, n + 1)) - vol ** 2 / 2, 1) if vol else np.zeros((m, n + 1))
    s = 100 * np.exp(x)
    b = 1 + (g.normal(0, base, (m, n + 1)) if base else 0)
    f = s * b
    M = dict(so=s[:, :-1].copy(), sc=s[:, 1:].copy(), fo=f[:, :-1].copy(), fc=f[:, 1:].copy(), giro=np.full((m, n), 1e9), taxa=np.full((m, n), float(taxa)) if np.isscalar(taxa) else taxa.copy())
    M["fh"] = np.maximum(M["fo"], M["fc"]) * (1 + abs(g.normal(0, vol, (m, n))) * .3)
    if pulo:
        M["fh"][0, pulo[0]] = M["fo"][0, pulo[0]] * pulo[1]
    return list(moedas), M, np.ones((m, n), dtype=bool)


def sem_custo(f, *a):
    v = F.TX_VISTA, F.TX_CONTRATO, F.Posicao.custo
    F.Posicao.custo = lambda self, q, s, x: 0.0
    try:
        return f(*a)
    finally:
        F.TX_VISTA, F.TX_CONTRATO, F.Posicao.custo = v


def test_preco_nao_importa():
    """Sem taxa e sem custo, com o contrato colado no à vista, o capital não sai do lugar, por mais que o preço ande."""
    c, ops, _ = sem_custo(F.simular, *mundo(1, vol=.02, taxa=0.0), "sempre", 0, 3000)
    assert all(o["motivo"] == "fim" for o in ops) and abs(c - 1).max() < 1e-9
    assert sum(o["ajustes"] for o in ops) > 3


def test_conta_na_mao():
    """Preço parado, 0,01% a cada 8 horas: rende 2/3 da taxa sobre o capital, menos a entrada e a saída."""
    n, M, ok = mundo(0, n=300)
    c, ops, usado = F.simular(n, M, ok, "sempre", 0, 300)
    q = 1 / 1.5
    custo = q * (.0010 + .0001 + .00055 + .0001)
    assert abs(c[-1] - (1 + 300 * .0001 * q - 2 * custo)) < 2e-5 and usado == 1 and len(ops) == 2


def test_liquidacao():
    n, M, ok = mundo(0, n=100, taxa=0.0, pulo=(50, 1.60))                                  # garantia de 50%: um pavio de 60% mata
    c, ops, _ = F.simular(n, M, ok, "sempre", 0, 100)
    ruim = [o for o in ops if o["motivo"] == "liquidada"]
    assert len(ruim) == 1 and ruim[0]["moeda"] == "BTC" and -.36 < ruim[0]["r"] < -.33
    n, M, ok = mundo(0, n=100, taxa=0.0, pulo=(50, 1.40))
    assert not [o for o in F.simular(n, M, ok, "sempre", 0, 100)[1] if o["motivo"] == "liquidada"]


def test_nao_ve_o_futuro():
    g = np.random.default_rng(5)
    t = np.repeat(g.normal(.0002, .0003, (6, 100)), 30, 1)
    nomes, M, ok = mundo(3, n=3000, moedas=("BTCUSDT", "ETHUSDT", "AUSDT", "BUSDT", "CUSDT", "DUSDT"), vol=.01, taxa=t, base=.0005)
    for r in F.REGRAS:
        a = F.simular(nomes, M, ok, r, 0, 2000)[0]
        N = {k: v.copy() for k, v in M.items()}
        for k in N:
            N[k][:, 1501:] = N[k][:, 1501:] * 1.7 if k != "taxa" else -.001
        b = F.simular(nomes, N, ok, r, 0, 2000)[0]
        assert np.allclose(a[:1500], b[:1500]) and not np.allclose(a[1600:], b[1600:]), r


def test_entra_e_sai():
    t = np.zeros((2, 400))
    t[0, 100:200] = .0004                                                                 # 44% ao ano por 33 dias, depois zero
    n, M, ok = mundo(0, n=400, taxa=t)
    c, ops, _ = F.simular(n, M, ok, "paga", 0, 400)
    assert [o["moeda"] for o in ops] == ["BTC"] and ops[0]["motivo"] == "parou de pagar"
    assert 100 + 4 <= ops[0]["de"] <= 100 + 6 and 200 + 18 <= ops[0]["ate"] <= 200 + 21 and ops[0]["r"] > 0


def test_moeda_que_morre():
    nomes, M, ok = mundo(0, n=300, moedas=("BTCUSDT", "ETHUSDT", "LUNAUSDT"), taxa=np.array([[.0]*300, [.0]*300, [.0005]*300]))
    p = np.concatenate([np.ones(150), np.exp(-np.arange(50) * .2), np.zeros(100)]) * 100     # perde 99,99% em 17 dias e some
    for k in ("so", "fo"):
        M[k][2] = p
    for k in ("sc", "fc"):
        M[k][2] = np.concatenate([p[1:], [0]])
    M["fh"][2] = p
    ok[2, 199:] = False
    c, ops, _ = F.simular(nomes, M, ok, "varre", 0, 300)
    assert len(ops) == 1 and ops[0]["motivo"] == "fim" and ops[0]["r"] > 0 and abs(c[-1] - c[205]) < 1e-9


def test_leitura():
    de = F.ms(2025, 1)
    d = dict(BTCUSDT=dict(vista=[[str(de * 1000), "10", "12", "9", "11"], [str((de + F.H8) * 1000), "11", "12", "9", "12"]], contrato=[[str(de), "10", "13", "9", "11", "0", "0", "777"], [str(de + F.H8), "11", "12", "9", "12", "0", "0", "5"]],
                          taxa=[[str(de + 3), "8", "0.5"], [str(de + F.H8 // 2 + 4), "4", "0.01"], [str(de + F.H8 + 2), "8", "0.02"]]))
    n, M, ok = F.montar(d, de, de + 3 * F.H8)
    assert ok[0].tolist() == [True, True, False] and abs(M["taxa"][0, 0] - .03) < 1e-12 and M["taxa"][0, 1] == 0 and M["giro"][0, 0] == 777 and M["so"][0, 1] == 11


def test_regua():
    """Taxa que na média só empata com a renda fixa não pode passar; taxa que paga bem tem que passar."""
    fixa, dias = np.full(4000, .04 / 365), 5 * 365

    def veredito(k, ao_ano):
        g = np.random.default_rng(k)
        regime = np.repeat(g.normal(0, .9, (2, dias // 45 + 2)), 45 * 3, 1)[:, :dias * 3]      # a taxa vai em ondas de 45 dias
        t = (ao_ano * (1 + regime)) / 365 / 3
        n, M, ok = mundo(k, n=dias * 3, vol=.012, taxa=t, base=.0003)
        z = []
        for a, b in ((0, 3 * 365 * 3), (3 * 365 * 3, dias * 3)):
            c, o, u = F.simular(n, M, ok, "sempre", a, b)
            z.append(F.medir(c, o, u, fixa)[0])
        return F.passa(z[0], .95) and F.passa(z[1], .80)
    empata, paga = sum(veredito(k, .062) for k in range(60)), sum(veredito(500 + k, .16) for k in range(20))
    print("   passou empatando com a renda fixa:", empata, "de 60 | pagando 16% ao ano:", paga, "de 20")
    assert empata <= 6 and paga >= 17


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f(), print("ok", n, flush=True)
