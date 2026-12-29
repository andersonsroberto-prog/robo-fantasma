"""O esquadrão ao vivo tem de repetir a regra pesquisada, sem mudar o passado a cada rodada."""
import os
import sys

sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."), os.path.dirname(os.path.abspath(__file__))]
import momento as M
import pesquisa_nova as N
from motor import DIA
from test_nova import T0, mundo

INI = T0 + 80 * DIA + 5 * 3600 * 1000


def corta(b, n):
    return {m: s[:n] for m, s in b.items()}


def test_ao_vivo_igual_a_pesquisa():
    b = mundo(4, 6 * 400)
    ds = {m: N.diario(s) for m, s in b.items()}
    al = N.momento(28)(ds)
    n = 0
    for m in b:
        a, v = N.segurar(ds[m], b[m], al[m], INI), N.segurar(ds[m], b[m], al[m], INI, vivo=True)["ops"]
        for x, y in zip(a, v):
            assert (x["desde"], x["saida"], x["res"]) == (y["desde"], y["saida"], y["res"])
        assert len(a) - len(v) in (0, 1)
        n += len(v)
    assert n > 60


def test_rodadas_seguidas_nao_mudam_o_passado():
    b = mundo(6, 6 * 260)
    antes = None
    for n in range(6 * 81, 6 * 260, 5):
        r, ev = M.montar(corta(b, n), INI, T0 + n * N.H4)
        fechadas = {x["id"]: (x["ops"], x["ultimas"]) for x in r["robos"]}
        if antes:
            for k, (q, u) in antes.items():
                assert fechadas[k][0] >= q
                if q and fechadas[k][0] == q:
                    assert fechadas[k][1] == u
        antes = fechadas
        assert all(x["pos"] is None or x["pend"] is None or x["estado"] == "saindo" for x in r["robos"])


def test_entra_no_primeiro_dia_depois_do_inicio():
    b = mundo(8, 6 * 200)
    r, _ = M.montar(corta(b, 6 * 81 - 2), INI, INI + DIA)              # o dia do início ainda não fechou
    assert not any(x["pos"] or x["ops"] or x["pend"] for x in r["robos"])
    r, _ = M.montar(corta(b, 6 * 81), INI, INI + DIA)                  # fechou: todos decidem
    assert all(x["pend"] for x in r["robos"] if x["lado_semana"])
    r, ev = M.montar(corta(b, 6 * 81 + 1), INI, INI + DIA)
    assert all(e["t"] == T0 + 81 * DIA for e in ev if e["tipo"] == "entrou") and len(ev) >= 6


def test_proxima_decisao():
    import time
    for t in (T0, T0 + 3 * DIA + 7, 1798560000000):
        p = M.proxima_decisao(t)
        assert time.gmtime(p / 1000).tm_wday == 0 and p % DIA == 0 and 0 < p - t <= 7 * DIA


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
            print("ok", n)
