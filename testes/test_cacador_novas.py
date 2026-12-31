"""Confere o Caçador com financiamento real em mercados inventados, antes de qualquer preço das moedas novas."""
import os, sys
sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."), os.path.dirname(os.path.abspath(__file__))]
import numpy as np
import cacador as C
import cacador_novas as X
import pesquisa_nova as N
import repique_limite as L

H1 = 3600000


def serie(k, dias=1800, puxa=0.0, t0=X.ms(2020, 12)):
    """Preço de 1 hora ao acaso. puxa: a tendência de semanas é de verdade e continua."""
    g, n = np.random.default_rng(k), dias * 24
    r = g.standard_t(5, n) / (5 / 3) ** .5 * .008
    if puxa:
        passo = 24 * 30
        r += np.repeat(g.choice([-1, 1], n // passo + 1), passo)[:n] * puxa
    c = 100 * np.exp(np.cumsum(r - r.var() / 2))
    o = np.concatenate([[100], c[:-1]])
    s = abs(g.normal(0, .003, (2, n)))
    v = g.uniform(50, 150, n)
    return [[t0 + i * H1, o[i], max(o[i], c[i]) * (1 + s[0][i]), min(o[i], c[i]) * (1 - s[1][i]), c[i], v[i]] for i in range(n)]


def pagos(s, taxa):
    return [(v[0], taxa) for v in s if v[0] % (8 * H1) == 0]


def test_soma_das_taxas():
    t = X.Taxas([(8 * H1 + 5, .01), (16 * H1, .02), (24 * H1, -.04)])
    assert abs(t.entre(8 * H1, 16 * H1) - .02) < 1e-12                                  # quem entra na hora do pagamento não paga aquele
    assert abs(t.entre(0, 24 * H1) + .01) < 1e-12 and t.entre(25 * H1, 99 * H1) == 0


def test_um_lado_paga_ao_outro():
    s = serie(1, 500)
    zero, tx = X.entradas(s, pagos(s, 0.0), X.NOVO), X.entradas(s, pagos(s, .0001), X.NOVO)
    assert len(zero) == len(tx) > 20 and {t["lado"] for t in tx} == {1, -1}
    for a, b in zip(zero, tx):
        n = sum(a["desde"] < q <= a["ate"] for q, _ in pagos(s, 1))
        assert abs((a["res"] - b["res"]) - a["lado"] * n * .0001 * a["qtd"] * a["entrada"]) < 1e-9
    assert N.FINANC_DIA == .0003                                              # o valor antigo volta para quem ainda usa


def test_mesma_regra():
    """Só a conta do dinheiro muda: as entradas, a nota, o preço do stop e a hora são as mesmas do Caçador."""
    s = serie(2, 500)
    a, b = C.entradas(s, X.ANTIGO), X.entradas(s, pagos(s, .0001), X.ANTIGO)
    chave = lambda t: (t["sinal"], t["lado"], t["nota"], t["entrada"], t["ate"], t["motivo"])
    assert [chave(t) for t in a] == [chave(t) for t in b]
    assert [t["res"] for t in X.entradas(s, [], X.ANTIGO, False)] == [t["res"] for t in a]


def test_sorte_nao_passa_e_vantagem_aparece():
    def v(k, puxa, quantas=16):
        base = {f"M{q}": (s := serie(1000 * k + q, puxa=puxa), pagos(s, .0001)) for q in range(quantas)}
        z = X.periodos(X.carteira(X.juntar(base, X.NOVO)))
        return X.candidata(z), z["estudo"]["n"], z["estudo"]["media"]
    sorte, planta = [v(k, 0) for k in range(1, 13)], [v(k, .0006, 24) for k in range(50, 54)]
    print("pura sorte:", sum(x[0] for x in sorte), "de", len(sorte), sorte[:3], "| vantagem plantada:", sum(x[0] for x in planta), "de", len(planta), planta)
    assert sum(x[0] for x in sorte) <= 1 and sum(x[0] for x in planta) >= 3


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
            print("ok", n, flush=True)
