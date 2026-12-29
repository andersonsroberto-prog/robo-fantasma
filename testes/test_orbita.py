"""Testes dos 60 robôs da Órbita, com preços inventados."""
import os
import random
import sys

sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."), os.path.dirname(os.path.abspath(__file__))]
import orbita as O
from precos import ondas, serie

H1 = O.H1


def velas(n, semente, vol=0.012, deriva=None):
    r = random.Random(semente)
    s = serie(n, semente, vol, deriva)
    t0 = s[0][0]
    return [[t0 + i * H1, *v[1:], 100 * r.lognormvariate(0, .5)] for i, v in enumerate(s)]


def todas(v, c=O.C, **k):
    sin = O.sinais(v)
    return [O.operar(v, sin, r, H1, v[0][0], None, c, travar=False, rotulo="X", **k) for r in range(12)]


def test_sem_custo_o_acaso_nao_ganha():
    c = O.Config(taxa=0, escorregao=0, escorregao_stop=0, custo_max=9)
    x = [t["res"] for s in range(14) for r in todas(velas(2500, s), c) for t in r["ops"]]
    m = sum(x) / len(x)
    dp = (sum((a - m) ** 2 for a in x) / len(x)) ** .5
    print(f"   {len(x)} operações, média US$ {m:.3f}, desvio {dp:.2f}")
    assert len(x) > 10000 and abs(m) < .35


def test_com_custo_o_acaso_perde():
    x = [t["res"] for s in range(8) for r in todas(velas(2000, s)) for t in r["ops"]]
    print(f"   média US$ {sum(x) / len(x):.3f}")
    assert sum(x) < 0


def test_so_olha_para_tras():
    v = velas(400, 3)
    a, b = O.sinais(v), O.sinais(v[:300])
    assert a[:300] == b


def test_continuar_nao_muda_o_passado():
    v = velas(700, 5)
    for x, y in zip(todas(v), todas(v[:500])):
        k = len(y["ops"])
        assert x["ops"][:max(0, k - 1)] == y["ops"][:max(0, k - 1)]


def test_stop_vem_antes_do_alvo_e_gap_piora():
    v = [[0, 100, 100, 100, 100, 1], [H1, 100, 110, 90, 100, 1], [2 * H1, 80, 81, 79, 80, 1]]
    t = O.simular(v, 1, 1, 5, 1, None)
    assert t["motivo"] == "stop" and t["res"] < 0
    v[1] = [H1, 100, 101, 99, 100, 1]
    t = O.simular(v, 1, 1, 5, 1, None)
    assert t["motivo"] == "stop" and t["saida"] < 80.01


def test_risco_por_operacao():
    for r in todas(velas(3000, 9)):
        for t in r["ops"]:
            assert t["qtd"] * t["entrada"] <= O.C.capital * 1.001
            assert t["qtd"] * abs(t["entrada"] - t["stop"]) <= O.C.capital * O.C.risco * 1.001
            assert abs(t["entrada"] - t["stop"]) >= 2 * O.C.taxa * t["entrada"] / O.C.custo_max * .98


def test_candle_grande_com_stop_por_hora():
    v = velas(6000, 17)
    g = O.agrupar(v, 240)
    s = O.sinais(g)
    n = 0
    for r in range(12):
        x = O.operar(g, s, r, 4 * H1, v[0][0], v, travar=False, rotulo="X")
        for a, b in zip(x["ops"], x["ops"][1:]):
            assert a["ate"] <= b["desde"] and a["desde"] % (4 * H1) == v[0][0] % (4 * H1)
        n += len(x["ops"])
        y = O.operar(O.agrupar(v[:5001], 240), s, r, 4 * H1, v[0][0], v[:5001], travar=False, rotulo="X")
        assert x["ops"][:max(0, len(y["ops"]) - 1)] == y["ops"][:-1]
    assert n > 300


def test_curva_termina_no_resultado():
    v = velas(900, 11)
    xs = todas(v)
    ini, fim = v[0][0], v[-1][0]
    cv = O.curva([("X", x["ops"] + ([x["pos"]] if x["pos"] else [])) for x in xs], {"X": {a[0]: a[4] for a in v}}, ini, fim)
    p = v[-1][4]
    esp = sum(t["res"] for x in xs for t in x["ops"]) + sum(x["pos"]["qtd"] * (x["pos"]["lado"] * (p - x["pos"]["entrada"]) - O.C.taxa * (p + x["pos"]["entrada"])) for x in xs if x["pos"])
    assert abs(cv[-1] - esp) < .02, (cv[-1], esp)


def test_medida_da_sorte():
    """Em preço sem tendência ninguém merece aprovação; o percentil não pode ser sempre alto."""
    vs = []
    for s in range(12):
        ops = [[] for _ in range(12)]
        for m in range(3):
            for r, x in enumerate(todas(velas(3000, 100 * s + m))):
                ops[r] += x["ops"]
        vs += [O.medir(o, 0, 9e15)["vence"] for o in ops]
    vs = [v for v in vs if v is not None]
    alto = sum(v >= .95 for v in vs) / len(vs)
    print(f"   média {sum(vs) / len(vs):.2f}, acima de 95%: {alto:.1%} de {len(vs)}")
    assert .35 < sum(vs) / len(vs) < .65 and alto < .13


def test_acha_tendencia_quando_existe():
    ops = [[] for _ in range(12)]
    for m in range(4):
        for r, x in enumerate(todas(velas(4000, 40 + m, .01, ondas(40 + m, .0022, 120)))):
            ops[r] += x["ops"]
    v = {O.REGRAS[r][0]: O.medir(o, 0, 9e15) for r, o in enumerate(ops)}
    print("  ", {k: x["vence"] for k, x in v.items()})
    assert v["Horizonte"]["resultado"] > 0 and v["Horizonte"]["vence"] > .95


def test_oficina():
    c = O.Config(taxa=.004, custo_max=99)
    v = velas(4000, 21)
    s = O.sinais(v)
    x = [O.operar(v, s, r, H1, v[0][0], None, c) for r in range(12)]
    assert any(a["estado"] == "oficina" for a in x)
    assert all(sum(t["res"] for t in a["ops"]) > -.5 * c.capital for a in x)


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
            print("ok", n)
