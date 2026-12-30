import os, random, sys
sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."), os.path.dirname(os.path.abspath(__file__))]
import numpy as np
import cacador as C
import cenarios as S
import kronos_cenarios as K
import repique_limite as L
from motor import DIA
from test_cacador import com_volume
from test_repique import T0, acaso


def test_desfecho():
    p = lambda *f: [[a, max(a, b), min(a, b), b] for a, b in zip((100,) + f, f)] + [[f[-1]] * 4] * (5 - len(f))
    cam = [p(101, 104.5), p(98.5, 97.5, 106), p(101, 101), p(100, 99)]      # alvo, stop antes do alvo, sai a 101, sai a 99
    assert S.desfecho(cam, 100, 1, 2) == (.25, .25, (2 - 1 + .5 - .5) / 4)
    assert S.desfecho(cam, 100, -1, 2)[:2] == (0, .5)                      # vendido: os que subiram a 104,5 e a 106 bateram no stop
    assert S.desfecho([[[100, 105, 97, 100]]], 100, 1, 2)[:2] == (0, 1)      # os dois no mesmo candle: stop


def test_contexto_so_o_que_fechou():
    s = com_volume(acaso(3, 24 * 90))
    i = 24 * 85 + 5
    v, a, b = S.contexto(s, i)
    assert len(v) == 470 and len(b) == 42 and v[-1][3] == s[i][4] and v[-1][0] == s[i - 3][1] and b[0] == S.V.selo(s[i][0] + S.H1)
    assert S.contexto(s, 24 * 70) is None and S.contexto(s[:1000] + s[1001:], i - 1) is None


def linhas_de_sorte(k):
    out, g = [], np.random.default_rng(k)
    for j in range(6):
        s = com_volume(acaso(9000 + 10 * k + j, 24 * 640), k)
        onde = {v[0]: i for i, v in enumerate(s)}
        for t in C.entradas(s, L.CUSTOS["Sem custo"], 0, L.CUSTOS["Cripto, Bybit"]):
            e = S.contexto(s, onde[t["sinal"]])
            if e:
                r = S.desfecho(S.replay(e[0], 300, g), s[onde[t["sinal"]]][4], t["lado"], t["risco"] / t["qtd"])
                out.append(dict(sinal=t["sinal"], nota=t["nota"], r=t["res"] / t["risco"], motivo=t["motivo"], kronos=(.3, .6, g.random()), replay=r))
    return out


def test_sorte_pura():
    pr = [("estudo", T0, T0 + 430 * DIA), ("conferencia", T0 + 430 * DIA, T0 + 640 * DIA)]
    cs, dito, real, passou = [], [], [], 0
    for k in range(24):
        r = K.avaliar(linhas_de_sorte(k), pr)
        for q in K.ANALISTAS:
            cs.append(r[q]["estudo"]["certeza"])
            passou += r[q]["aprovado"]
        dito.append(r["replay"]["estudo"]["chance_dita"]), real.append(r["replay"]["estudo"]["chance_real"])
    print("sorte pura: certeza média", round(sum(cs) / len(cs), 2), ">95%:", sum(c >= .95 for c in cs), "de", len(cs), "aprovados", passou, "| replay diz", round(sum(dito) / 24, 3), "e acontece", round(sum(real) / 24, 3))
    assert .35 < sum(cs) / len(cs) < .65 and passou <= 2 and abs(sum(dito) - sum(real)) / 24 < .05


def test_ao_vivo():
    import cenarios_vivo as V
    x = lambda n, e: dict(ativo=n + "-USDT-SWAP", nome=n, estagio=e)
    d = dict(ops=[dict(ativo="ZZ-USDT-SWAP", aberta=True), dict(ativo="YY-USDT-SWAP", aberta=False)],
             ativos=[x(f"T{k}", "tendencia") for k in range(20)] + [x("XAU", "fora"), x("ZZ", "fora"), x("YY", "fora"), x("CC", "confirmou")])
    n = [y["nome"] for y in V.escolher(d)]
    assert n[:3] == ["CC", "ZZ", "XAU"] and len(n) == V.MAXIMO and "YY" not in n
    r = dict(ativo="A", sinal=5, lado=1, nota=9, kronos=(.4, .5, .1), replay=(.3, .6, 0), confirmou=True, caminhos=[])
    l = V.registrar([], [r, dict(r, ativo="B", confirmou=False)])
    assert len(l) == 1 and "caminhos" not in l[0] and V.registrar(l, [dict(r, nota=3)]) == l          # o primeiro registro não muda


if __name__ == "__main__":
    for nome, f in list(globals().items()):
        if nome.startswith("test_"):
            f(); print("ok", nome)
