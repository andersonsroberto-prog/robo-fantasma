import copy, os, sys
sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")]
import pepper as P
import pepper_ouro as Q

H = Q.H1
T = 1798664400000                                    # hora em que o candle fechou
AGORA = T + 12 * 60000
DEC = dict(fechou=T, robo=dict(estado="ordem", preco=3528.70, ordem=dict(preco=3510.0, stop=3471.0, alvo=3588.0)))
MANDA = {Q.NOVA, Q.CANCELA, Q.FECHA}
OFICIAL = {P.APP: "ApplicationAuthReq", P.CONTA: "AccountAuthReq", P.SIMBOLOS: "SymbolsListReq", P.SIMBOLO: "SymbolByIdReq", P.TITULAR: "TraderReq", P.LISTA: "GetAccountListByAccessTokenReq",
           Q.NOVA: "NewOrderReq", Q.CANCELA: "CancelOrderReq", Q.FECHA: "ClosePositionReq", Q.ATIVOS: "AssetListReq", Q.ABERTAS: "ReconcileReq", Q.NEGOCIOS: "DealListReq", Q.CANDLES: "GetTrendbarsReq", Q.TIQUES: "GetTickDataReq", Q.EM_ABERTO: "GetPositionUnrealizedPnLReq"}
try:                                                 # com o pacote oficial por perto, confere cada mensagem contra a definição da cTrader
    sys.path.append("/tmp/ct/x")
    import types
    for n in ("ctrader_open_api", "ctrader_open_api.messages"):      # só as definições, sem carregar o resto do pacote
        m = types.ModuleType(n); m.__path__ = ["/tmp/ct/x/" + n.replace(".", "/")]; sys.modules[n] = m
    from ctrader_open_api.messages import OpenApiMessages_pb2 as M
    from google.protobuf import json_format
except Exception:
    M = None


class Corretora:
    def __init__(self, saldo=15000, preco=3524.0, minimo=100, contas=None, moeda="AUD"):
        self.saldo, self.preco, self.minimo, self.moeda = saldo, preco, minimo, moeda
        self.contas = contas or [dict(ctidTraderAccountId=1, isLive=True, traderLogin=111), dict(ctidTraderAccountId=2, isLive=False, traderLogin=222)]
        self.pos, self.ord, self.negocios, self.log, self.n = [], [], [], [], 100
        self.executa_ao_cancelar = self.perde_stop = self.sem_tique = False
        self.aberto = 0

    def pede(self, t, **d):
        self.log.append((t, copy.deepcopy(d)))
        if M:
            json_format.ParseDict(d, getattr(M, "ProtoOA" + OFICIAL[t])()).SerializeToString()       # recusa campo errado ou faltando
        if t not in (P.APP, P.LISTA):
            assert d["ctidTraderAccountId"] == 2, "mexeu em conta que não é a demo"
        return getattr(self, f"t{t}", lambda d: {})(d)

    t2149 = lambda s, d: dict(ctidTraderAccount=s.contas)
    t2114 = lambda s, d: dict(symbol=[dict(symbolId=41, symbolName="XAUUSD", enabled=True), dict(symbolId=5, symbolName="AUDUSD", enabled=True)])
    t2116 = lambda s, d: dict(symbol=[dict(symbolId=41, digits=2, pipPosition=1, minVolume=s.minimo, stepVolume=s.minimo)])
    t2121 = lambda s, d: dict(trader=dict(balance=str(int(s.saldo * 100)), moneyDigits=2, depositAssetId=7))
    t2112 = lambda s, d: dict(asset=[dict(assetId=7, name=s.moeda), dict(assetId=8, name="USD")])
    t2124 = lambda s, d: dict(position=copy.deepcopy(s.pos), order=copy.deepcopy(s.ord))
    t2133 = lambda s, d: dict(deal=[x for x in s.negocios if d["fromTimestamp"] <= x["executionTimestamp"] < d["toTimestamp"]], hasMore=False)

    t2187 = lambda s, d: dict(positionUnrealizedPnL=[dict(positionId=9, grossUnrealizedPnL=str(s.aberto + 500), netUnrealizedPnL=str(s.aberto))] if s.aberto else [], moneyDigits=2)
    t2145 = lambda s, d: dict(tickData=[] if s.sem_tique else [dict(timestamp=d["toTimestamp"] - 900, tick=round((s.preco + (.26 if d["type"] == 2 else -.26)) * 1e5)), dict(timestamp=-400, tick=1)], hasMore=False)

    def t2137(self, d):
        p = {41: self.preco, 5: .647}[d["symbolId"]]
        velas = [dict(volume=9, low=round(p * 1e5) - 300, deltaOpen=10, deltaClose=300, deltaHigh=400, utcTimestampInMinutes=h // 60000) for h in (d["fromTimestamp"], d["toTimestamp"])]
        return dict(trendbar=velas) if p else {}

    def poe(self, d, onde="ord", **mais):
        self.n += 1
        x = dict(tradeData=dict(symbolId=d["symbolId"], volume=d["volume"], tradeSide=1, label=d.get("label", ""), openTimestamp=mais.pop("quando", AGORA)), stopLoss=d.get("stopLoss"), takeProfit=d.get("takeProfit"))
        x.update(dict(orderId=self.n, orderType=2, limitPrice=d.get("limitPrice")) if onde == "ord" else dict(positionId=self.n, price=d.get("limitPrice")))
        getattr(self, onde).append(x)
        return x

    def t2106(self, d):
        x = self.poe(d)
        if self.perde_stop:
            x["stopLoss"] = None
        return {}

    def t2108(self, d):
        o = next(o for o in self.ord if o["orderId"] == d["orderId"])
        self.ord.remove(o)
        if self.executa_ao_cancelar:
            self.pos.append(dict(positionId=9, price=o["limitPrice"], tradeData=o["tradeData"], stopLoss=o["stopLoss"], takeProfit=o["takeProfit"]))
        return {}

    def t2111(self, d):
        self.pos = [p for p in self.pos if p["positionId"] != d["positionId"]]
        return {}


def roda(c, dec=DEC, est=None, agora=AGORA, valer=True, final=None):
    c.log.clear()
    r = Q.rodada(Q.Demo(c, ["a", "b", "c"], final), dec, est or {}, agora, valer)
    return r, [x for x in c.log if x[0] in MANDA]


def test_ordem_certa():
    c = Corretora()
    r, m = roda(c, valer=False)
    assert not m and not c.ord and r["ordem"]["oncas"] == 2 and not r["valendo"]                # ensaio não manda nada
    r, m = roda(c)
    (t, d), = m
    assert t == Q.NOVA and d["volume"] == 200 and d["limitPrice"] == 3505.3 and d["stopLoss"] == 3466.3 and d["takeProfit"] == 3583.3 and d["label"] == "robo-ouro"
    assert d["expirationTimestamp"] == AGORA + 90 * 60000 and d["timeInForce"] == 1 and d["orderType"] == 2 and d["tradeSide"] == 1
    assert 2 * 39 / .647 <= 150 and 2 * d["limitPrice"] / .647 <= 15000 and r["motivo"].startswith("ordem de compra")
    print("   mensagens conferidas com a definição oficial" if M else "   sem o pacote oficial aqui")


def test_troca_so_a_propria():
    c = Corretora()
    na_mao = c.poe(dict(symbolId=41, volume=500)); c.poe(dict(symbolId=41, volume=500), "pos")
    roda(c)
    dec = copy.deepcopy(DEC); dec["fechou"] += H; dec["robo"]["ordem"].update(preco=3512.0, stop=3473.0)
    r, m = roda(c, dec, agora=AGORA + H)
    assert [t for t, _ in m] == [Q.CANCELA, Q.NOVA] and na_mao in c.ord and len(c.ord) == 2 and len(c.pos) == 1 and c.ord[1]["limitPrice"] == 3507.3
    dec["robo"].update(estado="fora", ordem=None)
    r, m = roda(c, dec, agora=AGORA + H)
    assert [t for t, _ in m] == [Q.CANCELA] and c.ord == [na_mao] and "fora" in r["motivo"]


def test_executou_enquanto_cancelava():
    c = Corretora(); roda(c); c.executa_ao_cancelar = True
    r, m = roda(c)
    assert [t for t, _ in m] == [Q.CANCELA] and r["posicao"]["entrada"] == 3505.3 and r["ordem"] is None
    r, m = roda(c)
    assert not m and r["posicao"]["stop"] == 3466.3                                           # com posição protegida, só vigia


def test_uma_ordem_por_decisao():
    c = Corretora()
    r, m = roda(c); assert len(m) == 1 and r["mandou"] == T
    r, m = roda(c, est=r, agora=AGORA + 600000)
    assert not m and len(c.ord) == 1 and r["ordem"]["preco"] == 3505.3 and "já foi mandada" in r["motivo"]
    c.ord.clear()                                                                             # entrou e saiu na mesma hora: não repete
    r, m = roda(c, est=r, agora=AGORA + 1200000)
    assert not m and r["ordem"] is None and r["mandou"] == T
    dec = copy.deepcopy(DEC); dec["fechou"] += H
    r, m = roda(c, dec, r, AGORA + H)
    assert [t for t, _ in m] == [Q.NOVA] and r["mandou"] == T + H
    r["parado"] = True
    r, m = roda(c, dec, r, AGORA + H + 600000)
    assert [t for t, _ in m] == [Q.CANCELA] and not c.ord and "20%" in r["motivo"]
    c = Corretora(); r, _ = roda(c); c.poe(dict(symbolId=41, volume=200, label="robo-ouro", stopLoss=1.0, takeProfit=2.0), "pos")
    r, m = roda(c, est=r)
    assert [t for t, _ in m] == [Q.CANCELA] and r["posicao"] and not c.ord                    # posição aberta e ordem sobrando: tira a ordem


def test_fecha_velha_e_desprotegida():
    for quando, stop, texto in ((AGORA - 7 * Q.DIA, 3466.0, "prazo"), (AGORA - H, None, "sem stop"), (AGORA - H, 0, "sem stop")):
        c = Corretora(); c.poe(dict(symbolId=41, volume=200, label="robo-ouro", stopLoss=stop, takeProfit=3600.0, limitPrice=3505.0), "pos", quando=quando)
        r, m = roda(c)
        assert m[0][0] == Q.FECHA and m[0][1]["volume"] == 200 and texto in r["feito"][0] and not c.pos


def test_queda_conta_a_posicao_aberta():
    """Saldo intacto, mas a posição aberta perde muito: a trava tem de disparar. E o ganho aberto sobe o topo."""
    c = Corretora(); c.aberto = -300001
    r, m = roda(c, est=dict(topo=15000))
    assert r["parado"] and not m and "20%" in r["motivo"] and r["saldo"] == 15000 and r["patrimonio"] == 11999.99 and r["aberto"] == -3000.01
    c.aberto = -290000
    assert not roda(c, est=dict(topo=15000))[0]["parado"]
    c.aberto = 100000
    assert roda(c)[0]["topo"] == 16000
    c = Corretora(); c.t2187 = lambda d: dict(positionUnrealizedPnL=[dict(positionId=9)])
    r, m = roda(c)
    assert not m and "não informou" in r["motivo"] and r["aberto"] is None                     # sem o número, não abre nada


def test_livro_de_execucao():
    c = Corretora(); r, m = roda(c)
    x, = r["livro"]
    assert x["estado"] == "esperando" and (x["okx"], x["previsto"], x["pepper"], x["limite"]) == (3528.7, 3510.0, 3524.0, 3505.3) and (x["compra"], x["venda"]) == (3524.26, 3523.74) and x["ordem_id"] == c.ord[0]["orderId"]
    c.negocios = [dict(executionTimestamp=AGORA + 1800000, label="robo-ouro", orderId=x["ordem_id"], executionPrice=3505.1), dict(executionTimestamp=AGORA + 1800000, label="", orderId=777, executionPrice=1.0)]
    c.ord.clear()
    r2, _ = roda(c, est=r, agora=AGORA + 3000000)
    y, = r2["livro"]
    assert y["estado"] == "entrou" and y["pago"] == 3505.1 and y["piorou"] == -.2 and r["livro"][0]["estado"] == "esperando"
    c = Corretora(); r, _ = roda(c); c.ord.clear()
    assert roda(c, est=r, agora=AGORA + 91 * 60000)[0]["livro"][0]["estado"] == "não entrou"
    c = Corretora(); c.sem_tique = True
    assert roda(c)[0]["livro"][0]["compra"] is None                                           # sem cotação, a ordem sai do mesmo jeito
    assert roda(Corretora(), valer=False)[0]["livro"] == []


def test_quando_nao_opera():
    casos = [(Corretora(preco=0), DEC, {}, "fechado"), (Corretora(preco=3600), DEC, {}, "longe"), (Corretora(saldo=1000), DEC, {}, "menor ordem"),
             (Corretora(saldo=11900), DEC, dict(topo=15000), "20%"), (Corretora(), DEC, dict(parado=True), "20%"), (Corretora(), dict(DEC, fechou=T - 3 * H), {}, "velha")]
    for c, dec, est, texto in casos:
        r, m = roda(c, dec, est)
        assert not m and texto in r["motivo"], (texto, r["motivo"])
    dec = copy.deepcopy(DEC); dec["robo"]["ordem"]["preco"] = 3530.0
    assert "abaixo" in roda(Corretora(), dec)[0]["motivo"]


def test_corretora_sem_confirmar():
    c = Corretora(); c.perde_stop = True
    try:
        roda(c); assert False
    except RuntimeError as e:
        assert "não confirmou" in str(e) and not c.ord


def test_contas():
    so_real = Corretora(contas=[dict(ctidTraderAccountId=1, isLive=True, traderLogin=111), dict(ctidTraderAccountId=3, traderLogin=333)])
    duas = Corretora(contas=[dict(ctidTraderAccountId=2, isLive=False, traderLogin=222), dict(ctidTraderAccountId=4, isLive=False, traderLogin=444)])
    for c in (so_real, duas):
        try:
            roda(c); assert False
        except RuntimeError as e:
            assert "exatamente uma" in str(e) and not any(t in MANDA | {P.CONTA} for t, _ in c.log)
    assert roda(duas, final="222")[0]["ordem"] and roda(Corretora(saldo=9705, moeda="USD"))[0]["ordem"]["oncas"] == 2
    try:
        roda(Corretora(moeda="BRL")); assert False
    except RuntimeError as e:
        assert "BRL" in str(e)


def test_resultados():
    c = Corretora()
    f = lambda **k: dict(entryPrice=3505.3, grossProfit="24100", swap="-150", commission="-432", balance="1", moneyDigits=2, **k)
    c.negocios = [dict(executionTimestamp=AGORA - 9 * Q.DIA, label="robo-ouro", executionPrice=3583.3, closePositionDetail=f(pnlConversionFee="100")),
                  dict(executionTimestamp=AGORA - Q.DIA, label="", closePositionDetail=f()), dict(executionTimestamp=AGORA - Q.DIA, label="robo-ouro")]
    r, _ = roda(c, est=dict(desde=AGORA - 12 * Q.DIA))
    assert [x["res"] for x in r["fechadas"]] == [234.18] and r["desde"] == AGORA - 12 * Q.DIA


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f(), print("ok", n)
