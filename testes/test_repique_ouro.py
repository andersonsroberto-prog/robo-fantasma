"""O sorteio de comparação tem de ser justo: na sorte pura, a regra vence perto de metade."""
import os
import sys

sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.path.dirname(os.path.abspath(__file__))]
import repique_limite as L
import repique_ouro as Q
from test_repique import acaso


def test_sorteio_justo():
    Q.SORTEIOS = 100
    v = [Q.comparar(acaso(5000 + k, 24 * 900), 1, L.CUSTOS["Sem custo"], k, 2.0)["sorteio"]["mesma tendência"]["vence"] for k in range(24)]
    assert .33 < sum(v) / len(v) < .67, sum(v) / len(v)


if __name__ == "__main__":
    test_sorteio_justo()
    print("ok test_sorteio_justo")
