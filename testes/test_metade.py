"""A regra da metade tem de ver o desenho, não ver o futuro, contar certo, não passar por sorte e achar uma vantagem plantada."""
import os, sys
sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."), os.path.dirname(os.path.abspath(__file__))]
import numpy as np
import cacador_novas as V
import metade as M
import priceaction as P
import repique as R
from test_repique import acaso

T0 = 1609459200000
Z = M.ZERO


def de4(c):
    """Candles de 4 horas viram 4 candles de 1 hora com a mesma abertura, máxima, mínima e fechamento."""
    s = []
    for i, (o, h, l, f) in enumerate(c):
        t = T0 + i * M.H4
        s += [[t, o, max(o, o), min(o, o), o], [t + R.H1, o, max(o, l), l, l], [t + 2 * R.H1, l, h, l, h], [t + 3 * R.H1, h, h, min(h, f), f]]
    return s


def desenho():
    c = [(100, 101, 99, 100.2 if i % 2 else 99.8) for i in range(70)]               # parado, oscilação 2, faixa 99 a 101
    c += [(100, 105, 100, 105), (105, 109, 104.5, 109), (109, 109.2, 106, 106)]      # sai, sobe a 109,2
    c += [(106, 106.2, 103, 103.5), (103.5, 108, 103.4, 108), (108, 114, 107.5, 114), (114, 116, 113, 115), (115, 122, 114, 121)]
    return c + [(121, 122, 120, 121)] * 100


def test_ve_o_desenho_e_conta_certo():
    ops = M.operar(de4(desenho()), custo=Z)
    t = ops[0]
    # chão 99, topo 109,2: metade em 104,1; oscilação 2: stop em 98,8; risco 5,3; alvo 114,7
    assert t["lado"] == 1 and abs(t["e"] - 104.1) < 1e-9 and abs(t["stop"] - 98.8) < .02 and abs(t["alvo"] - 114.7) < .04, t
    assert t["motivo"] == "alvo" and abs(t["r"] - 2) < 1e-9, t
    com = M.operar(de4(desenho()))[0]
    assert abs((2 - com["r"]) * 5.3 - (104.1 + 114.7) * .0002) < .002, com


def test_venda_e_o_espelho():
    a = M.operar(de4(desenho()), custo=Z)[0]
    b = M.operar([[t, 300 - o, 300 - l, 300 - h, 300 - c] for t, o, h, l, c in de4(desenho())], custo=Z)[0]
    assert b["lado"] == -1 and abs(a["e"] + b["e"] - 300) < 1e-9 and abs(a["r"] - b["r"]) < 1e-9 and a["t"] == b["t"]


def test_financiamento_troca_de_lado():
    s = de4(desenho())
    f = [(T0 + i * 8 * R.H1, .001) for i in range(400)]
    a, b = M.operar(s)[0], M.operar(s, f)[0]
    pagos = sum(a["t"] < x[0] <= a["ate"] for x in f)
    assert pagos > 0 and abs(a["r"] - b["r"] - pagos * .001 * 104.1 / (104.1 - a["stop"])) < 1e-9
    v = M.operar([[t, 300 - o, 300 - l, 300 - h, 300 - c] for t, o, h, l, c in s], f)[0]
    assert v["financ"] < 0


def test_nao_ve_o_futuro():
    for k in range(4):
        s = acaso(40 + k, 24 * 500, .008)
        inteiro = M.operar(s)
        for corte in (24 * 400 + 1, 24 * 333 + 2, 24 * 250 + 3):
            pedaco = [t for t in M.operar(s[:corte]) if t["motivo"] != "aberta"]
            igual = [t for t in inteiro if t["ate"] < s[corte - 1][0]]
            chave = lambda t: (t["t"], t["ate"], t["lado"], round(t["r"], 9))
            assert [chave(t) for t in igual] == [chave(t) for t in pedaco if t["ate"] < s[corte - 1][0]], corte


def test_conta_refeita_a_mao():
    s = acaso(9, 24 * 900, .008)
    ops, por = M.operar(s), {v[0]: i for i, v in enumerate(s)}
    assert len(ops) > 15
    for t in ops:
        x, d = t["lado"], abs(t["e"] - t["stop"])
        fim, sai, taxa = None, None, None
        i = por[t["t"]]
        assert x * ((s[i][3] if x > 0 else s[i][2]) - t["e"]) < 0
        for j in range(i, len(s)):
            pior, melhor = (s[j][3], s[j][2]) if x > 0 else (s[j][2], s[j][3])
            if j - i == M.PRAZO or j == len(s) - 1:
                sai, taxa = s[j][1] * (1 - x * .0005), .0005
            elif x * (pior - t["stop"]) <= 0:
                sai, taxa = (s[j][1] if j > i and x * (s[j][1] - t["stop"]) < 0 else t["stop"]) * (1 - x * .0015), .0005
            elif j > i and x * (melhor - t["alvo"]) >= 0:
                sai, taxa = t["alvo"], .0002
            if sai:
                break
        r = (x * (sai - t["e"]) - t["e"] * .0002 - sai * taxa) / d
        assert s[j][0] == t["ate"] and abs(r - t["r"]) < 1e-6, (t, r)


def test_sorte_da_zero_sem_custo():
    ops = [t for k in range(16) for t in M.operar(acaso(200 + k, 24 * 900, .008), custo=Z)]
    r = np.array([t["r"] for t in ops])
    d = np.array([t["r"] - t["par"] for t in ops if t["par"] is not None])
    print("   sem custo, pura sorte:", len(r), "operações, média", round(r.mean(), 3), "| contra a comparação", round(d.mean(), 3))
    assert abs(r.mean()) < 3.5 * r.std() / len(r) ** .5 and abs(d.mean()) < 3.5 * d.std() / len(d) ** .5


def empurrar(s, forca):
    """Planta a vantagem: depois de cada ordem pega, o preço anda `forca` por hora para o lado dela, por 5 dias."""
    s, de, a = [v[:] for v in s], 0, 0
    por = {v[0]: i for i, v in enumerate(s)}
    while a < len(s) - 24 * 60:
        t = next((t for t in M.operar(s[a:a + 24 * 150], custo=Z, comparar=False) if t["t"] > de), None)
        if not t:
            a += 24 * 60
            continue
        i = por[t["t"]] + 1
        x = np.array([v[1:5] for v in s[i:]])
        k = np.arange(len(x))
        p, q = np.exp(t["lado"] * forca * np.minimum(k, 120)), np.exp(t["lado"] * forca * np.minimum(k + 1, 120))
        x = np.stack([x[:, 0] * p, x[:, 1] * np.maximum(p, q), x[:, 2] * np.minimum(p, q), x[:, 3] * q], 1).tolist()
        s[i:] = [[v[0], *y] for v, y in zip(s[i:], x)]
        de, a = t["t"], max(a, por[t["t"]] - 24 * 60)
        a -= a % 4
    return s


def mundo(a):
    k, forca = a
    ops = []
    for j in range(6):
        s = acaso(1000 + 50 * k + j, 24 * 1825, .008)
        ops += M.dentro(M.operar(empurrar(s, forca) if forca else s, comparar=False))
    z = M.periodos(ops)
    return V.candidata(z), z["estudo"]["n"], z["estudo"]["media"], z["conferencia"]["media"]


def test_regua():
    """Régua inteira, com custos: 6 moedas em 5 anos por mundo. A sorte não passa; a vantagem plantada passa."""
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor() as ex:
        r = list(ex.map(mundo, [(k, 0) for k in range(12)] + [(100 + k, .0008) for k in range(3)]))
    sorte, bom = r[:12], r[12:]
    print("   sorte:", sum(x[0] for x in sorte), "de", len(sorte), "| plantada:", sum(x[0] for x in bom), "de", len(bom), bom)
    assert sum(x[0] for x in sorte) <= 1 and sum(x[0] for x in bom) >= 2


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f(), print("ok", n, flush=True)
