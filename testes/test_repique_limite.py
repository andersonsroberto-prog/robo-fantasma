"""A ordem limite só vale se o preço passar por ela, e o teste não pode favorecer nenhum lado."""
import os
import sys

sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."), os.path.dirname(os.path.abspath(__file__))]
import orbita as O
import repique as R
import repique_limite as L
from motor import DIA
from test_repique import T0, acaso

ZERO = L.CUSTOS["Sem custo"]


def v(k, a, h, l, f):
    return [T0 + k * R.H1, a, h, l, f]


def test_posicao_na_hora_da_ordem():
    b = [v(0, 98, 103, 70, 99), v(1, 99, 100, 95, 96), v(2, 96, 97, 79, 80), v(3, 80, 81, 79, 80)]
    p = L.posicao(b, 0, -1, -1, 100, 10, ZERO)                         # a mínima de 70 pode ter vindo antes da ordem: não vale
    assert p["motivo"] == "alvo" and p["ate"] == T0 + 2 * R.H1 and abs(p["res"] - 20) < 1e-9
    b[0][2] = 111                                                       # passou da ordem e foi até o stop: vale
    assert L.posicao(b, 0, -1, -1, 100, 10, ZERO)["res"] == -10
    assert L.posicao([v(0, 98, 121, 97, 99)] + b[1:], 0, -1, 1, 100, 10, ZERO)["motivo"] == "alvo"


def test_custos():
    b = [v(0, 98, 101, 97, 99), v(1, 99, 100, 79, 80), v(2, 80, 81, 79, 80)]
    q = L.posicao(b, 0, -1, -1, 100, 10, (.001, .01, 0, 0))
    assert abs(q["custo"] - (q["qtd"] * (100 * .001 + 80 * .001) + q["qtd"] * 100 * L.N.FINANC_DIA / 24)) < 1e-9     # entrada e alvo são ordens limite


def test_sorte_e_justa():
    vs, soma, n, passou = [], 0.0, 0, 0
    pr = (T0, T0 + 500 * DIA), (T0 + 500 * DIA, T0 + 700 * DIA)
    for k in range(int(os.environ.get("MUNDOS", 10))):
        base = [acaso(k * 10 + j + 1, 24 * 700) for j in range(5)]
        ops = [t for s in base for t in L.limite(s, T0, ZERO)]
        soma, n = soma + sum(t["res"] / t["risco"] for t in ops), n + len(ops)
        c = [t for s in base for t in L.limite(s, T0, L.CUSTOS["Cripto, Bybit"])]
        x = dict(zip(("estudo", "conferencia"), (O.medir(c, a, b) for a, b in pr)))
        vs.append(x["estudo"]["vence"])
        passou += O.aprovado(x)
    print(f"   sem custo, média de {soma / n:+.3f} riscos em {n} operações; vence {sum(vs) / len(vs):.2f}, acima de 95%: {sum(a > .95 for a in vs) / len(vs):.2f}, aprovadas {passou}")
    assert abs(soma / n) < 5 / n ** .5 and .2 < sum(vs) / len(vs) < .8 and passou <= 1


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_") and f.__module__ == "__main__":
            f()
            print("ok", n)
