"""Testa a leitura de preços e a demo contra uma OKX de mentira. Não prova que a OKX de verdade aceita."""
import base64, hashlib, hmac, io, json, os, sys
sys.path[:0] = [os.path.dirname(__file__), os.path.dirname(os.path.dirname(__file__))]
import okx, rodada
okx.time.sleep = lambda s: None
from demo_okx import Demo, sincronizar, verificar
from motor import H4, rodar
from precos import serie, ondas


class Falsa:
    def __init__(self, n=900):
        self.s = {m: serie(n, 50 + k, deriva=ondas(k, .002)) for k, m in enumerate(okx.MOEDAS)}
        self.falha = None

    def ler(self, caminho, **p):
        m = p["instId"].split("-")[0]
        if m == self.falha:
            raise RuntimeError("fora do ar")
        if "funding" in caminho:
            t = [v[0] for v in self.s[m] if v[0] % (2 * H4) == 0 and v[0] < p.get("after", 9e15)]
            return [dict(fundingTime=str(x), fundingRate="0.0001", realizedRate="0.0001") for x in t[::-1][:100]]
        v = [x for x in self.s[m] if x[0] < p["after"]][::-1][:p["limit"]]
        return [[str(x[0])] + [repr(y) for y in x[1:]] + ["1", "1", "1", "0" if x is self.s[m][-1] else "1"] for x in v]


def test_candles_paginam_e_ignoram_o_aberto():
    f = Falsa()
    r = okx.candles("BTC", 0, 9_000_000_000_000, f.ler)
    assert r == f.s["BTC"][:-1] and okx.buracos(r) == 0


def test_ao_vivo_igual_ao_calculo_direto():
    f = Falsa()
    ini = f.s["BTC"][400][0]
    s, fin, av = rodada.coletar(ini, None, f.ler)
    assert not av and set(s) == set(okx.MOEDAS) and len(fin["BTC"]) > 100
    x = rodar(s, rodada.C, ini, fin)
    d = rodada.pacote(x, s, ini, "aovivo", av)
    json.dumps(d)
    # rodar mais tarde não pode mudar o que já foi mostrado
    corte = {m: v[:-60] for m, v in s.items()}
    y = rodar(corte, rodada.C, ini, fin)
    assert x["tendencia"].curva[:len(y["tendencia"].curva)] == y["tendencia"].curva


def test_moeda_fora_do_ar_interrompe():
    f = Falsa(); f.falha = "SOL"
    try:
        rodada.coletar(f.s["BTC"][400][0], None, f.ler)
        assert False
    except RuntimeError as e:
        assert "SOL" in str(e)


def test_assinatura_e_cabecalho_demo():
    vistos = []
    def abrir(req, timeout):
        vistos.append(req); return io.BytesIO(b'{"code":"0","data":[]}')
    Demo("k", "s", "p", abrir=abrir).pedir("POST", "/api/v5/trade/order", {"a": 1})
    h = {k.lower(): v for k, v in vistos[0].header_items()}
    esp = base64.b64encode(hmac.new(b"s", (h["ok-access-timestamp"] + "POST/api/v5/trade/order" + '{"a": 1}').encode(), hashlib.sha256).digest()).decode()
    assert h["ok-access-sign"] == esp and h["x-simulated-trading"] == "1"


class Corretora:
    def __init__(self, duplo=False):
        self.pos, self.stops, self.ped, self.duplo, self.n = {}, {}, [], duplo, 0

    def pedir(self, met, cam, c=None):
        self.ped.append((met, cam.split("?")[0], c))
        if "config" in cam: return [dict(posMode="long_short_mode" if self.duplo else "net_mode", acctLv="1")]
        if "positions" in cam: return [dict(instId=i, pos=str(q if not self.duplo else abs(q)), mgnMode="isolated", posSide=("long" if q > 0 else "short") if self.duplo else "net") for i, q in self.pos.items()]
        if "account/instruments" in cam: return [dict(instId="BTC-USDT-SWAP"), dict(instId="ETH-USDT-SWAP")]
        if "instruments" in cam: return [dict(ctVal="0.01", lotSz="0.1", minSz="0.1")]
        if "algo-pending" in cam: return [dict(algoId=k, slTriggerPx=v[1]) for k, v in self.stops.items() if v[0] == cam.split("instId=")[1]]
        if cam.endswith("order-algo"): self.n += 1; self.stops[f"a{self.n}"] = (c["instId"], c["slTriggerPx"])
        if cam.endswith("cancel-algos"): [self.stops.pop(x["algoId"]) for x in c]
        if cam.endswith("close-position"): self.pos.pop(c["instId"]); self.stops = {k: v for k, v in self.stops.items() if v[0] != c["instId"]}
        if cam.endswith("trade/order"):
            assert c["attachAlgoOrds"][0]["slTriggerPx"] and c["instId"] not in self.pos
            self.pos[c["instId"]] = float(c["sz"]) * (1 if c["side"] == "buy" else -1); self.n += 1
            self.stops[f"a{self.n}"] = (c["instId"], c["attachAlgoOrds"][0]["slTriggerPx"])
        return [{}]


def test_demo_abre_move_stop_e_fecha():
    for duplo in (False, True):
        k = Corretora(duplo)
        print("  ", sincronizar(k, {}, {"BTC": dict(lado=-1, qtd=.0123, stop=105.0)}))
        assert k.pos == {"BTC-USDT-SWAP": -1.2}
        alvo = {"BTC": dict(lado=-1, stop=101.0)}
        sincronizar(k, alvo, {"BTC": dict(lado=-1, qtd=.0123, stop=105.0)})
        assert k.pos == {"BTC-USDT-SWAP": -1.2} and [v[1] for v in k.stops.values()] == ["101"]
        n = len(k.ped); sincronizar(k, alvo, {})
        assert not any(p[0] == "POST" for p in k.ped[n:])
        print("  ", sincronizar(k, {}, {}))
        assert not k.pos


def test_verificar_explica_o_que_falta():
    v = verificar(Corretora())
    print("  ", v)
    assert "Futures" in v[1] and "2 de 10" in v[2]


def test_parar_fecha_tudo():
    k = Corretora(); k.pos = {"BTC-USDT-SWAP": 1.0, "ETH-USDT-SWAP": -2.0}
    sincronizar(k, {"BTC": dict(lado=1, stop=1.0)}, {"SOL": dict(lado=1, qtd=1, stop=1.0)}, parar=True)
    assert not k.pos


def test_robo_saiu_nao_reabre():
    k = Corretora()
    sincronizar(k, {"BTC": dict(lado=1, stop=1.0)}, {})
    assert not k.pos


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f(); print("ok ", n)
