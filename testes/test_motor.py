import os, sys, statistics as st
sys.path[:0] = [os.path.dirname(__file__), os.path.dirname(os.path.dirname(__file__))]
from motor import *
from precos import serie, ondas

C = Config(acasos=200)


def mercado(sem, n=2000, forca=0.0, moedas=6):
    return {f"M{k}": serie(n, sem * 100 + k, deriva=ondas(sem * 100 + k, forca) if forca else None) for k in range(moedas)}


def test_sem_tendencia_nao_inventa_lucro():
    """Em preço aleatório ninguém pode ganhar: se ganhasse, o motor estaria vendo o futuro."""
    for nome, c in (("sem custos", Config(acasos=1, taxa=0, escorregao=0, escorregao_stop=0)), ("com custos", Config(acasos=1))):
        t = [rodar(mercado(s), c) for s in range(60)]
        for k in ("tendencia", "acaso"):
            r = [x[k].curva[-1][1] - c.capital for x in t]
            erro = st.stdev(r) / len(r) ** .5
            print(f"  aleatório, {nome}, {k}: {st.mean(r):.0f} ± {erro:.0f}")
            assert abs(st.mean(r)) < 3 * erro if nome == "sem custos" else st.mean(r) < 0


def test_com_tendencia_ganha_do_acaso():
    t = [rodar(mercado(s, forca=0.0025), C) for s in range(15)]
    r = [x["tendencia"].curva[-1][1] - x["acaso"].curva[-1][1] for x in t]
    v = st.mean(x["sorte"]["vence"] for x in t)
    print(f"  com tendência: vantagem média {st.mean(r):.0f}, ganha de {v:.0%} dos sorteios")
    assert st.mean(r) > 0 and v > .8


def test_nao_ve_o_futuro():
    """Trocar os candles futuros não pode mudar nada do passado."""
    a = mercado(3)
    b = {m: s[:1500] + serie(500, 999, preco=s[1499][4], t0=0) for m, s in a.items()}
    for m in b:
        for i in range(1500, 2000):
            b[m][i][0] = a[m][i][0]
    x, y = rodar(a, C), rodar(b, C)
    assert x["tendencia"].curva[:1500] == y["tendencia"].curva[:1500]
    assert x["acaso"].curva[:1500] == y["acaso"].curva[:1500]


def test_mesma_entrada_mesmo_resultado():
    a = mercado(4)
    assert rodar(a, C)["acaso"].curva == rodar(a, C)["acaso"].curva


def test_sem_reforco_e_teto():
    from motor import Conta
    maior, lados = 0, 0
    orig = Conta.candle
    def espia(self, *k):
        nonlocal maior, lados
        orig(self, *k)
        v = self.curva[-1][1]
        maior = max(maior, sum(p["qtd"] * p["ult"] for p in self.pos.values()) / v)
        for l in (1, -1):
            lados = max(lados, sum(p["lado"] == l for p in self.pos.values()))
    Conta.candle = espia
    try:
        x = rodar(mercado(5, forca=0.003, moedas=10), C)
    finally:
        Conta.candle = orig
    print(f"  maior posição somada: {maior:.2f}x | mesmo lado: {lados}")
    assert lados <= 3 and maior < 1.15          # abre até 1x; pode passar um pouco se o preço andar a favor
    for c in (x["tendencia"], x["acaso"]):
        for m in {o["moeda"] for o in c.ops}:
            z = sorted((o["abriu"], o["fechou"]) for o in c.ops if o["moeda"] == m)
            assert all(z[i][1] <= z[i + 1][0] for i in range(len(z) - 1))


def test_stop_so_anda_a_favor():
    c = Conta("t", C)
    v = lambda t, a, x, n, f: {"X": [t * H4, a, x, n, f]}
    c.pend = {"X": (1, 5.0)}
    c.candle(0, v(0, 100, 101, 99, 101), {"X": {"atr": 2}}, {})
    s = c.pos["X"]["stop"]
    c.candle(H4, v(1, 101, 121, 101, 120), {"X": {"atr": 2}}, {})
    s2 = c.pos["X"]["stop"]
    c.candle(2 * H4, v(2, 120, 120, 116, 117), {"X": {"atr": 9}}, {})
    assert s2 > s and c.pos["X"]["stop"] == s2


def test_perda_no_stop_e_meio_por_cento():
    c = Conta("t", C)
    c.pend = {"X": (1, 5.0)}
    c.candle(0, {"X": [0, 100, 100, 90, 92]}, {"X": {"atr": 2}}, {})
    print(f"  perda no stop: {c.ops[0]['resultado']:.2f}")
    assert abs(c.ops[0]["resultado"] + 12.5) < .1


def test_salto_sai_no_preco_ruim():
    c = Conta("t", C)
    c.pend = {"X": (-1, 5.0)}
    c.candle(0, {"X": [0, 100, 101, 99, 100]}, {"X": {"atr": 2}}, {})
    c.candle(H4, {"X": [H4, 130, 135, 129, 131]}, {"X": {"atr": 2}}, {})
    assert c.ops[0]["saida"] >= 130


def test_disparada_de_180_por_cento():
    s = serie(400, 8, vol=.01)
    p = s[299][4]
    for i in range(300, 330):                    # +180% em 5 dias, sem repique
        a, p = p, p * 1.0349
        s[i][1:] = [a, p * 1.002, a * .998, p]
    for i in range(330, 400):
        s[i][1:] = [p, p * 1.004, p * .996, p]
    x = rodar({"X": s}, C)
    pior = min((o["resultado"] for c in (x["tendencia"], x["acaso"]) for o in c.ops), default=0)
    vendeu = [o for o in x["tendencia"].ops if o["lado"] == -1 and s[300][0] <= o["abriu"] <= s[330][0]]
    print(f"  disparada: pior operação {pior:.2f}")
    assert not vendeu and pior > -2 * C.capital * C.risco


def test_trava_do_dia_e_total():
    c = Conta("t", C)
    c.pend = {"X": (1, 1000.0)}
    c.c = Config(risco=.9)
    c.candle(0, {"X": [0, 100, 100, 97, 97]}, {"X": {"atr": 500}}, {})
    c.c = C
    c.pos["X"]["qtd"] = 25
    c.candle(H4, {"X": [H4, 97, 97, 96, 96]}, {"X": {"atr": 500}}, {})
    assert c.travado_dia and not c.parado
    c.pend = {"Y": (1, 5.0)}
    c.candle(2 * H4, {"X": [2 * H4, 96, 96, 95, 96], "Y": [2 * H4, 10, 10, 10, 10]}, {}, {})
    assert "Y" not in c.pos and c.recusas["trava do dia"] == 1
    c.candle(DIA, {"X": [DIA, 96, 96, 70, 70]}, {}, {})
    assert c.parado
    c.pend = {"Y": (1, 5.0)}
    c.candle(2 * DIA, {"X": [2 * DIA, 70, 70, 70, 70], "Y": [2 * DIA, 10, 10, 10, 10]}, {}, {})
    assert "Y" not in c.pos and c.recusas["trava total"] == 1


def test_contas_fecham():
    x = rodar(mercado(6, forca=.002), C)
    for c in (x["tendencia"], x["acaso"]):
        soma = C.capital + sum(o["resultado"] for o in c.ops) - sum(p["taxas"] + p["financ"] for p in c.pos.values())
        assert abs(soma - c.caixa) < 1e-6


def test_radar_bate_com_o_sinal():
    """Fechar um fio acima do nível de compra (ou abaixo do de venda) tem de dar o sinal que o radar anunciou."""
    from rodada import radar, C as R
    s = {m: v[:900] for m, v in mercado(3).items()}
    for r in radar(s):
        v = s[r["moeda"]]
        for alvo, lado in ((r["compra"], 1), (r["venda"], -1)):
            f = alvo * (1 + lado * .02)
            novo = [v[-1][0] + 4 * 3600000, v[-1][4], max(f, v[-1][4]), min(f, v[-1][4]), f]
            ind = indicadores(v + [novo], R)[-1]
            assert sinal(novo, {**ind, "var24": 0}, R) == lado


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f(); print("ok ", n)
