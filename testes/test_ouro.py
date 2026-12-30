"""O robô do ouro ao vivo tem de repetir a regra pesquisada, hora a hora, sem mudar o passado."""
import os
import sys

sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."), os.path.dirname(os.path.abspath(__file__))]
import ouro as U
import repique_limite as L
from motor import DIA
from test_repique import T0, acaso

INI = T0 + 45 * DIA
CH = ("desde", "ate", "entrada", "motivo", "res")


def test_ao_vivo_igual_a_pesquisa():
    n = 0
    for k in range(6):
        s = acaso(700 + k, 24 * 400)
        a = L.limite(s, INI, U.CUSTO, U.LARGURA, lados=(1,))
        b, pos, parado = U.separar(L.limite(U.fim_falso(s), INI, U.CUSTO, U.LARGURA, lados=(1,)), s)
        for x, y in zip(a, b):
            if x["ate"] < s[-1][0]:
                assert [x[c] for c in CH] == [y[c] for c in CH]
        assert parado or len(a) - len(b) in (-1, 0, 1)
        n += len(b)
    assert n > 60


def test_hora_a_hora_nao_muda_o_passado():
    entradas = 0
    for k in (700, 703):
        s, antes, ordem = acaso(k, 24 * 190), None, None
        for n in range(24 * 46, len(s)):
            d, ev = U.montar(s[:n], INI)
            r = d["robo"]
            assert r["estado"] == {True: "comprado"}.get(bool(r["pos"]), r["estado"]) and not (r["pos"] and r["ordem"])
            if antes:
                assert r["ops"] >= antes["ops"]
                if r["ops"] == antes["ops"]:
                    assert r["ultimas"] == antes["ultimas"] and r["fechado"] == antes["fechado"]
                abriu = [e for e in ev if e["tipo"] == "entrou" and e["t"] == s[n - 1][0] + U.H1]
                if abriu:                                     # só entra onde a ordem da hora anterior estava esperando
                    assert ordem and abs(ordem["preco"] / abriu[0]["preco"] - 1) < 1e-4
                    entradas += 1
                elif ordem:                                   # e se havia ordem e não entrou, o preço não passou dela
                    assert s[n - 1][3] >= ordem["preco"] * (1 - 1e-5) or s[n - 1][1] <= ordem["preco"] * (1 + 1e-5)
                if antes["pos"] and r["pos"]:
                    assert antes["pos"] == r["pos"]
            antes, ordem = r, r["ordem"]
    assert entradas > 15, entradas


def test_so_compra_com_tendencia():
    s = acaso(705, 24 * 300)
    for t in L.limite(s, INI, U.CUSTO, U.LARGURA, lados=(1,)):
        i = (t["desde"] - s[0][0]) // U.H1
        assert t["lado"] == 1 and U.tendencia(s[:i])[:2] == [1, 1]


def test_trava():
    ops = [dict(ate=i * U.H1, res=-10.0) for i in range(40)]
    f, pos, parado = U.separar(ops, [[90 * U.H1, 1, 1, 1, 1]])
    assert parado and len(f) == 20 and pos is None


if __name__ == "__main__":
    for nome, f in list(globals().items()):
        if nome.startswith("test_"):
            f()
            print("ok", nome)
