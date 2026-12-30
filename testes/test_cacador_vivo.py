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


if __name__ == "__main__":
    for nome, f in list(globals().items()):
        if nome.startswith("test_"):
            f(); print("ok", nome)
