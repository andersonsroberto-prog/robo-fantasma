import os, random, sys
from datetime import date
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import ajuste as A
import orbita as O
import repique_limite as L

T0 = A.ms_de(date(2025, 1, 6), 0, 0, A.NY)                          # uma segunda
Z = L.CUSTOS["Sem custo"]


def desenho(niveis):
    """Candles parados em cada nível a partir de T0; niveis = {(dia, hora, minuto em NY): preço}. Muda em linha reta num candle só."""
    m, p, out = {A.ms_de(date(2025, 1, d), h, k, A.NY): x for (d, h, k), x in niveis.items()}, 100.0, []
    for i in range(96 * 3):
        t = T0 + i * A.M15
        q = m.get(t, p)
        out.append([t, p, max(p, q), min(p, q), q])
        p = q
    return out


def test_desenhos():
    # ajuste de segunda = 100; terça abre a 99 (8h de Londres = 3h em NY)
    base = {(7, 2, 0): 99.0}
    a, _ = A.operar(desenho({**base, (7, 5, 0): 100.2, (7, 6, 0): 100.8}), "ouro", Z)
    assert len(a) == 1 and a[0]["lado"] == 1 and a[0]["motivo"] == "alvo" and abs(a[0]["res"] - 5) < 1e-9 and abs(a[0]["oposto"] + 5) < 1e-9
    b, _ = A.operar(desenho({**base, (7, 5, 0): 100.2, (7, 6, 0): 99.2}), "ouro", Z)
    assert b[0]["motivo"] == "stop" and abs(b[0]["res"] + 5) < 1e-9
    c, dias = A.operar(desenho({**base, (7, 5, 0): 99.9}), "ouro", Z)
    assert c == [] and dias >= 1                                    # não tocou: não opera
    d, _ = A.operar(desenho({(7, 2, 0): 101.0, (7, 5, 0): 99.9}), "ouro", Z)
    assert d[0]["lado"] == -1 and d[0]["motivo"] == "fim do dia" and abs(d[0]["res"] - 1) < 1e-9 and d[0]["ate"] == A.ms_de(date(2025, 1, 7), 16, 45, A.NY)
    e, _ = A.operar(desenho({**base, (7, 5, 0): 100.2, (7, 6, 0): 100.8}), "ouro", L.CUSTOS["Pepperstone"])
    assert 4.5 < e[0]["res"] < 5 and abs(e[0]["res"] + e[0]["custo"] - 5) < 1e-9


def mundo(k, dias=500, vol=.01):
    """Preço ao acaso minuto a minuto, juntado em candles de 15."""
    r, p, out = random.Random(k), 2000.0, []
    for i in range(dias * 96):
        c = [p]
        for _ in range(15):
            p *= 1 + r.gauss(0, vol / 1440 ** .5)
            c.append(p)
        out.append([T0 + i * A.M15, c[0], max(c), min(c), c[-1]])
    return out


def test_sorte_pura():
    v, soma, n = [], 0, 0
    for k in range(40):
        ops, _ = A.operar(mundo(k), "ouro", Z)
        x = O.medir(ops, 0, 9e15)
        v.append(x["vence"]); soma += x["resultado"]; n += x["operacoes"]
    print("sorte pura: operações", n, "média por operação em % do alvo", round(100 * soma / n / 5, 2), "vence médio", round(sum(v) / len(v), 2), ">95%:", sum(y > .95 for y in v), "de", len(v))
    assert .36 < sum(v) / len(v) < .64 and abs(soma / n / 5) < .04


if __name__ == "__main__":
    for nome, f in list(globals().items()):
        if nome.startswith("test_"):
            f(); print("ok", nome)
