import json, os, sys, tempfile
sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."), os.path.dirname(os.path.abspath(__file__))]
import cacador as C
import cacador_vivo as V
import okx
import orbita as O
from motor import DIA
from test_cacador import com_volume
from test_repique import T0, acaso

H1 = C.H1


def test_escolha():
    ag = 200 * DIA
    t = [dict(instId=f"M{i}-USDT-SWAP", volCcy24h=str(1000 - i), last="1") for i in range(60)] + [dict(instId="USDC-USDT-SWAP", volCcy24h="1e9", last="1"), dict(instId="XAU-USDT-SWAP", volCcy24h="1", last="1")]
    ins = [dict(instId=x["instId"], settleCcy="USDT", ctType="linear", state="live", listTime=str(ag - (10 if x["instId"].startswith("M3-") else 150) * DIA)) for x in t]
    r = V.escolher(lambda c, **k: t if "tickers" in c else ins, ag)
    assert r[0] == "XAU-USDT-SWAP" and len(r) == 41 and "USDC-USDT-SWAP" not in r and "M3-USDT-SWAP" not in r and r[1] == "M0-USDT-SWAP"


def test_hora_a_hora():
    """Rodando de hora em hora, chega às mesmas operações de quem olha tudo no fim, e o que fechou não muda."""
    n = 24 * 110
    mundo = {f"A{k}-USDT-SWAP": com_volume(acaso(40 + k, n), k) for k in range(12)}
    pasta, velho = tempfile.mkdtemp(), (O.AQUI, okx.candles)
    os.mkdir(pasta + "/docs")
    O.AQUI = pasta
    okx.candles = lambda a, desde, ate, ler, bar, pausa, volume: [v[:] for v in mundo[a] if desde <= v[0] and v[0] + H1 <= agora[0]]
    agora = [T0 + 24 * 60 * H1 + 5 * 60000]
    json.dump(dict(inicio=agora[0] - agora[0] % H1, ativos=list(mundo)), open(pasta + "/" + V.ARQ, "w"))
    import io, contextlib
    fechadas, confirmou = {}, 0
    try:
        for h in range(0, 24 * 45, 5):
            agora[0] = T0 + (24 * 60 + h) * H1 + 5 * 60000
            with contextlib.redirect_stdout(io.StringIO()):
                d = V.rodada(ler=1, agora=agora[0])
            confirmou += sum(x["estagio"] == "confirmou" for x in d["ativos"])
            for t in d["ops"]:
                k = (t["ativo"], t["sinal"])
                if k in fechadas:
                    assert fechadas[k] == t
                if not t["aberta"]:
                    fechadas[k] = t
            for c in d["contas"].values():
                assert len(c["abertas"]) <= V.JUNTAS
    finally:
        O.AQUI, okx.candles = velho
    fim = agora[0] - agora[0] % H1
    certo = {(a, t["sinal"]): round(t["res"], 2) for a, s in mundo.items() for t in C.entradas(s, V.custo_de("A")) if T0 + 24 * 60 * H1 <= t["sinal"] and t["ate"] < fim - H1}
    comuns = [k for k in certo if k in fechadas]
    print("fechadas", len(fechadas), "de", len(certo), "| confirmações vistas", confirmou)
    assert len(certo) > 10 and len(comuns) >= .97 * len(certo) and all(abs(certo[k] - fechadas[k]["res"]) < .02 for k in comuns)


def test_flagrante():
    """De hora em hora, com 20 minutos de atraso: todo sinal é visto na hora, e a conta bate com a operação refeita à mão no preço que existia."""
    import contextlib, io
    import atraso as A
    from test_atraso import mundo
    w = {f"B{k}-USDT-SWAP": mundo(70 + k, 24 * 110) for k in range(4)}
    pasta, velho = tempfile.mkdtemp(), (O.AQUI, okx.candles)
    os.mkdir(pasta + "/docs")
    O.AQUI, agora, dorme = pasta, [0], range(300, 306)
    okx.candles = lambda a, desde, ate, ler, bar, pausa, volume: [v[:] for v in w[a][0] if desde <= v[0] and v[0] + H1 <= agora[0]]

    def ler(caminho, instId, **p):
        um, h = w[instId][1], agora[0] - agora[0] % H1
        if caminho.endswith("ticker"):
            c = next(m[1] for m in um[h] if m[0] == agora[0])
            return [dict(askPx=str(c), bidPx=str(c))]
        h = p["after"] - H1
        return [[str(v) for v in m] for m in reversed(um[h])] if p["after"] <= agora[0] else []
    ini = 24 * 60
    json.dump(dict(inicio=ini * H1, ativos=list(w)), open(pasta + "/" + V.ARQ, "w"))
    try:
        for h in range(ini + 1, 24 * 110 - 1):
            if h - ini in dorme:                                                                  # o GitHub pulou estas horas
                continue
            agora[0] = h * H1 + 20 * 60000
            with contextlib.redirect_stdout(io.StringIO()):
                d = V.rodada(ler=ler, agora=agora[0])
    finally:
        O.AQUI, okx.candles = velho
    f, n, custo = {(x["ativo"], x["sinal"]): x for x in d["flagras"]}, 0, V.custo_de("B")
    for t in d["ops"]:
        i = t["desde"] // H1
        if i - ini in dorme:
            assert (t["ativo"], t["sinal"]) not in f
            continue
        x, (s, um) = f[(t["ativo"], t["sinal"])], w[t["ativo"]]
        assert x["visto"] == t["desde"] + 20 * 60000 and x["nota"] == t["nota"] and x["lado"] == t["lado"]
        if x["aberta"]:
            continue
        # o flagrante parte do minuto seguinte ao da cotação; no teste do passado, o minuto da cotação também conta
        depois = [m for m in um[t["desde"]] if m[0] > x["visto"]]
        depois[0] = [x["visto"] + 60000, x["pago"], max(x["pago"], depois[0][2]), min(x["pago"], depois[0][3]), depois[0][4]]
        r = A.refazer(s, i, depois, dict(t, risco=x["risco"] * t["qtd"], qtd=t["qtd"]), 21, (custo[0], custo[1], custo[2], 0), False)
        if r["motivo"] != "prazo":
            assert x["motivo"] == r["motivo"] and abs(x["res"] - r["res"]) < .02, (x, r)
            n += 1
    e = [c["execucao"] for c in d["contas"].values()]
    print("  ", n, "flagrantes conferidos;", e)
    assert n > 8 and sum(x["prontas"] for x in e) > 5 and {x["atraso"] for x in e} <= {20, None}


def test_replay_e_recusa():
    o = lambda a, h, res=-10.0, aberta=False, nota=9: dict(ativo=a, sinal=(h - 1) * H1, desde=h * H1, ate=None if aberta else (h + 9) * H1, aberta=aberta, nota=nota, res=res, oposto=0.0)
    ops = [o(x, 5) for x in "ABCDE"] + [o("F", 6, 20.0), o("G", 7, aberta=True)]
    fl = [dict(ativo="A", sinal=4 * H1, desde=5 * H1, visto=5 * H1 + 600000, res=-11.0, aberta=False), dict(ativo="B", sinal=4 * H1, desde=5 * H1, visto=6 * H1 + 1, res=None, aberta=True)]
    c = V.conta(ops, lambda n: n >= 9, fl)
    assert c["ops"] == 5 and c["recusadas"] == dict(n=2, fechadas=1, ganhas=1, res=20.0)
    assert c["execucao"] == dict(vistas=1, replay=4, prontas=1, regra=-10.0, real=-11.0, atraso=10)


if __name__ == "__main__":
    for nome, f in list(globals().items()):
        if nome.startswith("test_"):
            f(); print("ok", nome)
