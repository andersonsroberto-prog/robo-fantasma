"""As estratégias do post: contas refeitas à mão, sem ver o futuro, e a sorte não pode passar."""
import os, sys
sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."), os.path.dirname(os.path.abspath(__file__))]
import numpy as np
import cacador_novas as V
import doze as Z

D, T0 = Z.DIA, V.PERIODOS[0][1]
P = V.PERIODOS


def preco(k, n=1826, vol=.02, rumo=0.0, antes=0):
    g = np.random.default_rng(k)
    x = 100 * np.exp(np.concatenate([[0], np.cumsum(g.normal(rumo, vol, n))]))
    return (np.arange(n) - antes) * D + T0, x[:-1], x[1:]


def test_indicadores():
    c = preco(1, 300)[2]
    r = Z.ifr(c, 2)
    g = p = None
    for i in range(1, 300):
        a, b = max(c[i] - c[i - 1], 0), max(c[i - 1] - c[i], 0)
        if i == 2:
            g, p = (a + max(c[1] - c[0], 0)) / 2, (b + max(c[0] - c[1], 0)) / 2
        elif i > 2:
            g, p = (g + a) / 2, (p + b) / 2
        if i >= 2:
            assert abs(r[i] - 100 * g / (g + p)) < 1e-9
    assert abs(Z.media(c, 20)[50] - c[31:51].mean()) < 1e-9 and abs(Z.desvio(c, 20)[50] - c[31:51].std()) < 1e-9
    assert Z.estado(np.array([0, 1, 1, 0, 0, 1]), np.array([0, 0, 0, 0, 1, 0])).tolist() == [0, 1, 1, 1, 0, 1]


def test_ativo_a_mao():
    t, o, c = preco(2, 900)
    for regra in ("ema", "bollinger", "ifr2"):
        q = Z.quer(c, regra)
        tot, pos, n = 0.0, 0, 0
        for i in range(1, 900):
            novo = q[i - 1]
            tot -= .001 * abs(novo - pos)
            n += novo > pos
            pos = novo
            tot += pos * ((o[i + 1] if i < 899 else c[i]) / o[i] - 1 - .0001)
        d, x, e, r, ops = Z.ativo(t, o, c, regra, .001, .0001, P)
        assert abs(x.sum() - tot) < 1e-9 and len(ops) == n > 3, regra
        assert abs(Z.fecha(x, e, d, P, ops)["tudo"]["soma"] - tot * 100) < .06


def test_nao_ve_o_futuro():
    t, o, c = preco(3, 1000)
    k = 700
    for regra in ("ema", "bollinger", "ifr2"):
        assert np.array_equal(Z.quer(c, regra)[:k], Z.quer(np.concatenate([c[:k], c[k:] * 5]), regra)[:k])
    a, b = preco(4, 1000)[2], preco(5, 1000)[2]
    y = lambda m: Z.par(t // D, np.concatenate([a[:k], a[k:] * m]), b, .001, 0)[1][:k]
    assert np.array_equal(y(1), y(3)) and np.abs(y(1)).sum() > 0
    m = np.array([preco(10 + j, 1000)[2] for j in range(6)])
    w = lambda f: Z.rotacao(t // D, np.concatenate([m[:, :k], m[:, k:] * f], 1), [.001] * 6, [0] * 6)
    u = w(np.arange(1, 7)[:, None])
    assert np.array_equal(w(1)[0][:k], u[0][:k]) and np.array_equal(w(1)[2][:, :k], u[2][:, :k])


def test_rotacao():
    n = 600
    c = np.array([100 * np.exp(r * np.arange(n)) for r in (.001, .002, .003, .004, -.001)])
    x, y, w = Z.rotacao(np.arange(n) + T0 // D, c, [0] * 5, [0] * 5)
    assert w[:, -1].tolist() == [0, 1 / 3, 1 / 3, 1 / 3, 0] and abs(x[-1] - np.expm1([.002, .003, .004]).mean()) < 1e-12 and x[:252].sum() == 0


def test_abertura():
    def dia(k, f):
        return [[T0 + k * D + 14.5 * 3600000 + i * 180000, *f(i), 1] for i in range(130)]
    sobe = dia(0, lambda i: (100, 101, 99, 100) if i < 10 else (100, 102.5, 100, 102) if i == 10 else (102, 103, 101.5, 102.5) if i < 129 else (102.5, 104, 102, 104))
    cai = dia(1, lambda i: (100, 101, 99, 100) if i < 10 else (100, 102.5, 100, 102) if i == 10 else (102, 102, 98, 99))
    nada = dia(2, lambda i: (100, 101, 99, 100))
    a = np.array(sobe + cai + nada)
    r = Z.abertura(a, (a[:, 0] // D).astype(int), 0.0)
    assert len(r) == 2 and abs(r[0][1] - (104 / 102 - 1)) < 1e-12 and abs(r[1][1] - (99 / 102 - 1)) < 1e-12


def test_grade():
    def serie(px):
        return [[T0 + i * Z.H1, a, max(a, b), min(a, b), b] for i, (a, b) in enumerate(zip(px, px[1:]))]
    px = [100, 97, 100, 97, 100]
    d, x, e, ops = Z.grade(serie(px), [], taxa=0.0)
    assert len(ops) >= 4 and all(abs(o[1] - .01) < 1e-9 for o in ops) and abs(x.sum() - .05 * sum(o[1] for o in ops) - 0) < 2e-3
    d, x, e, ops = Z.grade(serie([100, 50]), [], taxa=0.0)
    assert not ops and -.55 < x.sum() < -.35 and e[-1] < .65                   # queda de 50%: 20 lotes presos no alto
    fins = []
    for k in range(30):
        p = 100 * np.exp(np.cumsum(np.random.default_rng(k).normal(-.000008, .004, 24 * 900)))
        d, x, e, ops = Z.grade(serie(p.tolist()), [], taxa=0.0)
        feito, aberto = .05 * sum(o[1] for o in ops), e[-1]
        presos = round((feito + aberto - x.sum()) / .05)                       # o que falta é o que foi pago pelos lotes ainda presos
        assert len(ops) > 1 and abs(ops[0][1] - .01) < 1e-9 and abs(feito + aberto - .05 * presos - x.sum()) < 1e-9 and 0 <= presos <= 20
        fins.append(x.sum())
    print("   grade, preço sorteado, sem taxa: média", round(float(np.mean(fins)) * 100, 1), "%, lucro em", sum(v > 0 for v in fins), "de 30, pior", round(min(fins) * 100), "%")
    assert abs(np.mean(fins)) < 4 * np.std(fins) / 30 ** .5
    a = Z.grade(serie(p.tolist()), [])[3]
    assert abs(a[0][1] - (1.01 * .9998 - 1 - .0002)) < 1e-9


def um_minuto(k, n, vol=.0006):
    g = np.random.default_rng(k)
    x = np.cumsum(g.normal(0, vol / 4, (n, 4)).ravel()).reshape(n, 4)
    o = np.concatenate([[0], x[:-1, 3]])
    return np.stack([T0 + np.arange(n) * 60000.0, *(100 * np.exp(v) for v in (o, np.maximum(o, x.max(1)), np.minimum(o, x.min(1)), x[:, 3]))], 1)


def test_formador():
    a = np.array([[T0, 100, 100, 100, 100], [T0 + 60000, 100, 100.2, 99.8, 100], [T0 + 120000, 100, 100, 99.8, 99.9]], dtype=float)
    d, x, n = Z.formador(a, taxa=0.0)
    certo = .05 * (100.05 / 100.05 - 1) + (.05 / 99.95 - .05 / 100.05) * 99.9 + (.05 / 99.95 * 99.9 - .05)
    assert n == 3 and abs(x.sum() - certo) < 1e-12
    r = [Z.formador(um_minuto(k, 60000), taxa=0.0)[1].sum() for k in range(10)]
    print("   formador, preço sorteado, sem taxa:", np.round(np.mean(r) * 100, 2), "% em 42 dias")


def test_arbitragem():
    b, e = um_minuto(1, 5000), um_minuto(2, 5000)
    x = np.column_stack([b[:, 0], e[:, 1:] / b[:, 1:]])
    assert Z.arbitragem(e, b, x)[0] == []
    x[1000, 4] *= 1.01
    ops, n, _ = Z.arbitragem(e, b, x)
    assert len(ops) == 1 and abs(ops[0][1] - (np.log(1.01) - .003)) < 1e-9 and abs(ops[0][2] + .003) < 1e-9 and n == 5000


def test_regua():
    """Pura sorte com a bolsa subindo: quem só compra não pode ganhar ponto pela alta. Uma volta à média plantada tem de passar."""
    def grupo(k, f=lambda c: c):
        out = []
        for j in range(8):
            t, o, c = preco(1000 * k + j, 1826, .012, .0005)
            out.append(Z.ativo(t, o, c, "ifr2", .0002, 0, P))
        return Z.carteira(out, P)
    s = [grupo(k) for k in range(30)]
    print("   sorte com alta:", sum(x["candidata"] for x in s), "candidatas de 30; lucro em", sum(x["tudo"]["soma"] > 0 for x in s))
    assert sum(x["candidata"] for x in s) <= 2 and sum(x["aprovada"] for x in s) == 0
    def volta(k):
        out = []
        for j in range(8):
            g, x, r = np.random.default_rng(9000 * k + j), 0.0, []
            for z in g.normal(.0005, .012, 1827):
                x = z - .15 * x
                r.append(x)
            c = 100 * np.exp(np.cumsum(r))
            out.append(Z.ativo(np.arange(1826) * D + T0, c[:-1], c[1:], "ifr2", .0002, 0, P))
        return Z.carteira(out, P)
    b = [volta(k) for k in range(1, 6)]
    print("   volta à média plantada:", sum(x["candidata"] for x in b), "de 5")
    assert sum(x["candidata"] for x in b) >= 4


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f(), print("ok", n, flush=True)
