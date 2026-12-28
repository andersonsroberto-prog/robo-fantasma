"""Testa a leitura de preços e a demo contra uma OKX de mentira. Não prova que a OKX de verdade aceita."""
import base64, hashlib, hmac, io, json, os, sys
sys.path[:0] = [os.path.dirname(__file__), os.path.dirname(os.path.dirname(__file__))]
import okx, rodada
okx.time.sleep = lambda s: None
import demo_okx
from demo_okx import Demo, ensaio, sincronizar, sincronizar_spot, verificar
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


def test_competidor_tem_as_mesmas_regras():
    """4 horas como competidor tem de dar o mesmo que o robô principal."""
    f = Falsa(); ini = f.s["BTC"][400][0]
    velho, rodada.lista_competidores = rodada.lista_competidores, lambda: [dict(minutos=240, inicio=ini)]
    try:
        c = rodada.competir(f.ler)[0]
    finally:
        rodada.lista_competidores = velho
    s, fin, _ = rodada.coletar(ini, None, f.ler)
    x = rodar(s, rodada.C, ini, fin)
    assert c["resultado"] == rodada.resumo(x["tendencia"])["resultado"] and c["sorte"] == x["sorte"]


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


def test_recusa_explicada_sem_mostrar_a_chave():
    import urllib.error
    def abrir(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 401, "x", {}, io.BytesIO(b'{"code":"50105","msg":"bad","data":[]}'))
    try:
        verificar(Demo("CHAVE-X", "SEGREDO-X", "SENHA-X", abrir=abrir)); assert False
    except RuntimeError as e:
        print("  ", e)
        assert "Passphrase está errada" in str(e) and "OKX_DEMO_SECRET" in str(e) and "-X" not in str(e)


def test_procura_outra_regiao():
    import urllib.error
    def abrir(req, timeout):
        if "us.okx" in req.full_url:
            raise urllib.error.HTTPError(req.full_url, 401, "x", {}, io.BytesIO(b'{"code":"50119","msg":"no"}'))
        return io.BytesIO(b'{"code":"0","data":[{"acctLv":"2"}]}' if "config" in req.full_url else b'{"code":"0","data":[]}')
    d = Demo("k", "s", "p", abrir=abrir)
    try:
        verificar(d)
    except Exception:
        pass
    assert d.base == "https://openapi.okx.com"


class Corretora:
    base = "x"

    def __init__(self, duplo=False):
        self.pos, self.stops, self.ped, self.duplo, self.n = {}, {}, [], duplo, 0

    def pedir(self, met, cam, c=None):
        self.ped.append((met, cam.split("?")[0], c))
        if "config" in cam: return [dict(posMode="long_short_mode" if self.duplo else "net_mode", acctLv="1")]
        if "positions" in cam: return [dict(instId=i, pos=str(q if not self.duplo else abs(q)), mgnMode="isolated", posSide=("long" if q > 0 else "short") if self.duplo else "net") for i, q in self.pos.items()]
        if "account/instruments" in cam: return [dict(instId="BTC-USDT-SWAP"), dict(instId="ETH-USDT-SWAP")]
        if "instruments" in cam: return [dict(ctVal="0.01", lotSz="0.1", minSz="0.1", tickSz="0.1")]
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


class CorretoraSpot:
    """Spot de mentira. A conta já começa com 1 BTC que não é do robô."""
    base = "x"

    def __init__(self, stop_falha=False):
        self.saldo = {"BTC": 1.0, "USDT": 5000.0}
        self.algos, self.ord, self.n, self.stop_falha = {}, {}, 0, stop_falha

    def pedir(self, met, cam, c=None):
        self.n += 1
        c = c or {}
        if "account/config" in cam: return [dict(acctLv="1", posMode="net_mode")]
        if "account/balance" in cam: return [dict(details=[dict(ccy=k, availBal=str(v)) for k, v in self.saldo.items()])]
        if "account/instruments" in cam: return [dict(instId=f"{m}-USDT", lotSz="0.00001", minSz="0.00001", tickSz="0.1", state="live") for m in ("BTC", "ETH", "LTC")]
        if "ticker" in cam: return [dict(last="50000")]
        if "algo-pending" in cam: return list(self.algos.values())
        if cam.endswith("order-algo"):
            if self.stop_falha: raise RuntimeError("stop recusado")
            assert c["side"] == "sell" and c["algoClOrdId"].isalnum() and len(c["algoClOrdId"]) <= 32
            self.algos[str(self.n)] = dict(c, algoId=str(self.n)); return [{}]
        if cam.endswith("cancel-algos"):
            for x in c: del self.algos[x["algoId"]]
            return [{}]
        if cam.endswith("trade/order"):
            m, q = c["instId"].split("-")[0], float(c["sz"])
            assert c["tdMode"] == "cash" and (c["side"] == "sell" or c["tgtCcy"] == "base_ccy")
            self.saldo[m] = self.saldo.get(m, 0) + (q * .993 if c["side"] == "buy" else -q)
            self.ord[str(self.n)] = dict(state="filled", accFillSz=c["sz"], fee=str(-q * .007), feeCcy=m)
            return [dict(ordId=str(self.n))]
        if "trade/order?" in cam: return [self.ord[cam.split("ordId=")[1]]]
        raise AssertionError(cam)


def test_spot_compra_move_e_vende_so_o_que_e_do_robo():
    k = CorretoraSpot()
    tipo, pares, rel = verificar(k)
    print("  ", rel)
    assert tipo == "spot" and set(pares) == {"BTC", "ETH", "LTC"}
    novas = {"BTC": dict(lado=1, qtd=.005, stop=45000.0), "LTC": dict(lado=-1, qtd=1, stop=90.0), "SOL": dict(lado=1, qtd=1, stop=9.0)}
    print("  ", sincronizar_spot(k, pares, {}, novas))
    assert abs(k.saldo["BTC"] - 1.004965) < 1e-5 and len(k.algos) == 1 and "LTC" not in k.saldo
    sincronizar_spot(k, pares, {}, novas)                                  # segunda rodada da mesma janela: não repete
    assert abs(k.saldo["BTC"] - 1.004965) < 1e-5 and len(k.algos) == 1
    print("  ", sincronizar_spot(k, pares, {"BTC": dict(lado=1, stop=47000.0321)}, {}))
    assert [a["slTriggerPx"] for a in k.algos.values()] == ["47000"]
    n = len(k.ord); sincronizar_spot(k, pares, {"BTC": dict(lado=1, stop=47000.0)}, {}); assert len(k.ord) == n
    print("  ", sincronizar_spot(k, pares, {}, {}))
    assert abs(k.saldo["BTC"] - 1.0) < 2e-5 and not k.algos


def test_spot_sem_stop_desfaz():
    k = CorretoraSpot(stop_falha=True)
    rel = sincronizar_spot(k, verificar(k)[1], {}, {"BTC": dict(lado=1, qtd=.005, stop=45000.0)})
    print("  ", rel)
    assert "compra desfeita" in rel[0] and abs(k.saldo["BTC"] - 1.0) < 2e-5


def test_spot_parar_vende_tudo():
    k = CorretoraSpot(); p = verificar(k)[1]
    sincronizar_spot(k, p, {}, {"ETH": dict(lado=1, qtd=.5, stop=900.0)})
    sincronizar_spot(k, p, {"ETH": dict(lado=1, stop=900.0)}, {}, parar=True)
    assert not k.algos and k.saldo["ETH"] < 2e-5


def test_ensaio():
    k = CorretoraSpot(); ensaio(k)
    assert not k.algos and abs(k.saldo["BTC"] - 1.0) < 2e-5
    k = CorretoraSpot(); k.saldo = {"BTC": 1.0, "USDC": 5000.0}; ensaio(k)      # sem USDT: troca um pouco de BTC
    assert not k.algos and abs(k.saldo["BTC"] - 0.94) < 2e-5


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
