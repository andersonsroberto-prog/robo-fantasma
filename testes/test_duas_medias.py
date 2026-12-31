"""As duas médias têm de decidir só com o que fechou, contar certo, não passar por sorte e achar uma tendência plantada."""
import os, sys
sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."), os.path.dirname(os.path.abspath(__file__))]
import numpy as np
import duas_medias as D

T0 = D.D0 * D.DIA


def mercado(k, n=24 * 1826, forca=0.0, passo=1):
    """Sorteio de hora em hora. Com `forca`, o rumo muda devagar (meia-vida de uns 10 dias)."""
    g = np.random.default_rng(k)
    r, rumo, x = g.normal(0, .006, n), 0.0, 0.0
    if forca:
        z = g.normal(0, 1, n)
        for i in range(n):
            rumo = .997 * rumo + z[i] * (1 - .997 ** 2) ** .5
            r[i] += forca * rumo
    p = 100 * np.exp(np.concatenate([[0], np.cumsum(r)]))
    return [[T0 + i * D.H1, p[i], max(p[i], p[i + 1]), min(p[i], p[i + 1]), p[i + 1]] for i in range(n)]


def test_conta_devagar():
    s = mercado(1, 24 * 500)
    f = [(T0 + i * 8 * D.H1, .0001 * (i % 5 - 1)) for i in range(1500)]
    dias, ops, _ = D.correr(s, .001, f)
    for comb in (("1 hora", "filtro", 20, 100), ("4 horas", "cruzamento", 10, 50), ("1 dia", "filtro", 5, 50)):
        q, h = D.GRADE.index(comb), D.GRAFICOS[comb[0]]
        c = [(s[i][0], s[i][1], s[i + h - 1][4]) for i in range(0, len(s), h)]
        lado, total, res, atual = 0, 0.0, [], 0.0
        for i in range(len(c)):
            novo = 0
            if i >= comb[3]:
                y = [v[2] for v in c[:i]]
                r, l, p = sum(y[-comb[2]:]) / comb[2], sum(y[-comb[3]:]) / comb[3], y[-1]
                novo = (1 if p > r and p > l else -1 if p < r and p < l else 0) if comb[1] == "filtro" else (1 if r > l else -1)
            if novo != lado:
                if lado:
                    res.append(atual - .002)
                total -= .001 * abs(novo - lado)
                atual, lado = 0.0, novo
            sai = c[i + 1][1] if i + 1 < len(c) else c[i][2]
            fim = c[i + 1][0] if i + 1 < len(c) else c[i][0]
            g = lado * (sai / c[i][1] - 1) - lado * sum(v for t, v in f if c[i][0] < t <= fim)
            total, atual = total + g, atual + g
        if lado:
            res.append(atual - .002)
        assert abs(dias[q].sum() - total) < 1e-9 and len(res) == len(ops[q][1]) and np.allclose(res, ops[q][1]), comb


def test_nao_ve_o_futuro():
    s = mercado(2, 24 * 900)
    corte = 24 * 700
    a, b = D.correr(s, .001)[0], D.correr(s[:corte] + [[v[0], *(np.array(v[1:]) * 3)] for v in s[corte:]], .001)[0]
    assert np.array_equal(a[:, :699], b[:, :699])                              # trocar o futuro não muda o passado
    dias, ops, _ = D.correr(mercado(3), .001)
    p = D.prova(dias, ops)
    dias[:, D.ANOS[3]:] = np.random.default_rng(1).normal(0, .01, dias[:, D.ANOS[3]:].shape)
    assert [x["escolha"] for x in D.prova(dias, ops)["passos"][:3]] == [x["escolha"] for x in p["passos"][:3]]


def test_regua():
    def z(k, forca, custo):
        return D.prova(*D.juntas([D.correr(mercado(100 * k + j, forca=forca), custo) for j in range(3)]))
    livre, sorte, bom = [z(k, 0, 0.0) for k in range(20)], [z(k, 0, D.CRIPTO) for k in range(20)], [z(50 + k, .0009, D.CRIPTO) for k in range(5)]
    n = lambda v: sum(x["passou"] for x in v)
    print("   passam: sorte sem custo", n(livre), "de 20, sorte com custo", n(sorte), "de 20, tendência plantada", n(bom), "de 5")
    print("   pura sorte, por ano: escolhida olhando tudo", round(float(np.mean([x["enganosa"]["por_ano"] for x in livre])), 1), "%, no ano seguinte", round(float(np.mean([x["tudo"]["por_ano"] for x in livre])), 1), "%")
    assert len(D.GRADE) == 138 and n(livre) <= 3 and n(sorte) == 0 and n(bom) >= 4


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f(), print("ok", n, flush=True)
