import json, os, sys, tempfile
sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."), os.path.dirname(os.path.abspath(__file__))]
import priceaction as P
import priceaction_vivo as V
import repique as R
from test_repique import acaso


def test_mesmas_figuras_do_teste():
    c = R.juntar(acaso(21, 24 * 80, .008), 4)
    vistos = 0
    for corte in range(300, len(c), 7):
        d = c[:corte]
        x = V.ler_ativo("BTC-USDT-SWAP", d)
        certos = {(n, l, d[f[0]][0] + V.H4) for l in (1, -1) for n, fs in P.figuras(P.Leitura(d, l)).items() if n in P.NOMES for f in fs if f[0] >= corte - V.OLHA}
        for f in x["figuras"]:
            assert (f["figura"], f["lado"], f["quando"]) in certos
            risco = f["lado"] * (f["entrada"] - f["stop"])
            assert risco > 0 and abs(f["lado"] * (f["alvo"] - f["entrada"]) / risco - 2) < .01
            assert (f["andou"] is None) == (f["estado"] == "espera")
            vistos += 1
    assert vistos > 60


def test_rodada():
    agora = 1798675200000 + 37 * 60000                                                     # 37 minutos depois de fechar um candle de 4 horas
    fechou = agora - agora % V.H4
    base = R.juntar(acaso(4, 24 * 90, .008), 4)
    puxa = fechou - V.H4 - base[-1][0]
    serie, pedidos = [[v[0] + puxa] + v[1:] for v in base], []

    def ler(caminho, **par):
        pedidos.append(par["instId"])
        if par["instId"] == "RUIM-USDT-SWAP":
            raise RuntimeError("fora do ar")
        x = [v for v in serie if v[0] < par["after"]][-100:]
        vivo = [[fechou, 1, 2, .5, 1]] if par["after"] > fechou else []
        return [[str(v[0])] + [str(y) for y in v[1:5]] + ["0", "0", "0", "0" if v[0] == fechou else "1"] for v in reversed(x + vivo)]
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(d + "/docs")
        json.dump(dict(ativos=["A-USDT-SWAP", "B-USDT-SWAP", "RUIM-USDT-SWAP"]), open(d + "/" + V.ARQ, "w"))
        velho, P.AQUI = P.AQUI, d
        try:
            r = V.rodada(ler, agora)
            assert [x["nome"] for x in r["ativos"]] == ["A", "B"] and r["fechou"] == fechou and r["ativos"][0]["candles"][-1][0] == fechou - V.H4
            n = len(pedidos)
            assert V.rodada(ler, agora + 60000)["atualizado"] == agora and len(pedidos) == n          # sem candle novo, não lê de novo
        finally:
            P.AQUI = velho


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f(), print("ok", n)
