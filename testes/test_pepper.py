import json, os, socket, struct, sys, threading
sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")]
import pepper as P

CONTAS = [dict(ctidTraderAccountId=11, isLive=True, traderLogin=900111), dict(ctidTraderAccountId=22, isLive=False, traderLogin=900222, brokerTitleShort="Pepperstone"), dict(ctidTraderAccountId=33, traderLogin=900333)]


def servidor(vistos):
    """Uma cTrader de mentira: responde em pedaços, com aviso no meio, e anota o que recebeu."""
    s = socket.socket(); s.bind(("127.0.0.1", 0)); s.listen(1)

    def quadro(d, tipo=1, fim=True):
        n = len(d)
        return bytes([(128 if fim else 0) | tipo]) + (bytes([n]) if n < 126 else struct.pack("!BH", 126, n)) + d

    def roda():
        c, _ = s.accept()
        f = c.makefile("rb")
        while f.readline().strip():
            pass
        c.sendall(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n\r\n")
        while True:
            h = f.read(2)
            if len(h) < 2:
                return
            n = h[1] & 127
            n = struct.unpack("!H", f.read(2))[0] if n == 126 else n
            m, d = f.read(4), f.read(n)
            d = bytes(b ^ m[i % 4] for i, b in enumerate(d))
            if h[0] & 15 == 10:
                vistos.append("pong"); continue
            r = json.loads(d); p = r["payload"]; vistos.append((r["payloadType"], p))
            t = r["payloadType"]
            resp = {P.VERSAO: dict(version="91"), P.APP: {}, P.LISTA: dict(ctidTraderAccount=CONTAS), P.CONTA: {}, P.TITULAR: dict(trader=dict(balance="5000000", moneyDigits=2)),
                    P.SIMBOLOS: dict(symbol=[dict(symbolId=1, symbolName="EURUSD", enabled=True), dict(symbolId=41, symbolName="XAUUSD", enabled=True)] + [dict(symbolId=i, symbolName="X" * 9, enabled=False) for i in range(99)]),
                    P.SIMBOLO: dict(symbol=[dict(symbolId=41, minVolume=100)])}[t]
            erro = t == P.APP and p["clientId"] != "certo"
            corpo = json.dumps(dict(clientMsgId=r["clientMsgId"], payloadType=P.ERRO if erro else t + 1, payload=dict(errorCode="CH_CLIENT_AUTH_FAILURE") if erro else resp)).encode()
            c.sendall(quadro(b"oi", 9) + quadro(json.dumps(dict(payloadType=51, payload={})).encode()) + quadro(corpo[:7], 1, False) + quadro(corpo[7:], 0))
    threading.Thread(target=roda, daemon=True).start()
    return s.getsockname()[1]


def test_conversa_e_so_demo():
    v = []
    l = P.Linha("127.0.0.1", servidor(v), False)
    assert l.pede(P.VERSAO)["version"] == "91"
    r = P.ver(l, ["certo", "x", "y"])
    assert r == [dict(final="222", corretora="Pepperstone", saldo=50000.0, ativos=2, ouro=True, minimo_ouro=1.0)]
    assert {p["ctidTraderAccountId"] for t, p in v[1:] if t == P.CONTA} == {22} if "pong" not in v else {x[1]["ctidTraderAccountId"] for x in v if x != "pong" and x[0] == P.CONTA} == {22}
    assert "pong" in v and P.so_demo(CONTAS) == [CONTAS[1]] and P.DEMO.startswith("demo.")


def test_chave_errada():
    l = P.Linha("127.0.0.1", servidor([]), False)
    try:
        P.ver(l, ["errado", "x", "y"]); assert False
    except RuntimeError as e:
        assert "AUTH_FAILURE" in str(e)


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f(), print("ok", n)
