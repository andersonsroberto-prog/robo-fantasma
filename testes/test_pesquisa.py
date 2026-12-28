import os, sys, time
sys.path[:0] = [os.path.dirname(__file__), os.path.dirname(os.path.dirname(__file__))]
import pesquisa
from motor import DIA, Config, rodar
from precos import serie
M15 = pesquisa.M15


def base(sem, n):
    s = serie(n, sem, vol=.003)
    for i, v in enumerate(s):
        v[0] = s[0][0] + i * M15
    return s


def test_agrupar():
    s = base(1, 96 * 3 + 5)
    d = pesquisa.agrupar(s, 1440)
    assert len(d) == 3 and d[0] == [s[0][0], s[0][1], max(v[2] for v in s[:96]), min(v[3] for v in s[:96]), s[95][4]]
    del s[100]
    assert len(pesquisa.agrupar(s, 1440)) == 2                # dia com falha é descartado
    assert pesquisa.agrupar(s, 15) == s


def test_todos_os_tempos_rodam_e_nao_inventam_lucro():
    t0 = time.time()
    b = {f"M{k}": base(10 + k, 96 * 420) for k in range(4)}
    ini = b["M0"][0][0] + 210 * DIA
    for nome, minutos in pesquisa.TEMPOS:
        r = pesquisa.avaliar({m: pesquisa.agrupar(s, minutos) for m, s in b.items()}, minutos, ini, ini + 200 * DIA)
        t = r["tendencia"]
        print("  ", nome, t["resultado"], t["operacoes"], "recusou", r["recusou_taxa"], r["sorte"]["vence"])
        assert t["resultado"] < 400
    print(f"   {time.time() - t0:.0f} s")


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f(); print("ok ", n)
