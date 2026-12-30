"""Ponte com a conta DEMO da Pepperstone, pela cTrader Open API. Só biblioteca padrão, para nenhum código de fora ver as chaves.

python pepper.py porta    confere se a cTrader responde daqui (não usa chave nenhuma)
python pepper.py ver      lista as contas demo liberadas, o saldo e o ouro. Só lê, não manda ordem.

As chaves ficam nos Secrets do GitHub: CTRADER_ID, CTRADER_SECRET, CTRADER_TOKEN. O endereço é sempre o da demo, que
não aceita conta real, e conta marcada como real é recusada mesmo que apareça na lista.
"""
import base64
import json
import os
import socket
import ssl
import struct
import sys

DEMO, PORTA = "demo.ctraderapi.com", 5036
APP, CONTA, VERSAO, SIMBOLOS, SIMBOLO, TITULAR, ERRO, LISTA = 2100, 2102, 2104, 2114, 2116, 2121, 2142, 2149
ERROS = (50, ERRO, 2132)                                                   # 2132: ordem recusada
CHAVES = ("CTRADER_ID", "CTRADER_SECRET", "CTRADER_TOKEN")


class Linha:
    """Conversa em JSON por WebSocket: pede uma coisa e espera a resposta dela."""

    def __init__(self, host=DEMO, porta=PORTA, tls=True, espera=20):
        s = socket.create_connection((host, porta), espera)
        self.s = ssl.create_default_context().wrap_socket(s, server_hostname=host) if tls else s
        self.resto, self.n = b"", 0
        chave = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall(f"GET / HTTP/1.1\r\nHost: {host}:{porta}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {chave}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode())
        while b"\r\n\r\n" not in self.resto:
            self._mais()
        topo, self.resto = self.resto.split(b"\r\n\r\n", 1)
        if b" 101 " not in topo.split(b"\r\n")[0] + b" ":
            raise RuntimeError("a cTrader recusou a conexão: " + topo.split(b"\r\n")[0].decode("latin1"))

    def _mais(self):
        b = self.s.recv(65536)
        if not b:
            raise RuntimeError("a cTrader fechou a conexão")
        self.resto += b

    def _tira(self, n):
        while len(self.resto) < n:
            self._mais()
        b, self.resto = self.resto[:n], self.resto[n:]
        return b

    def _manda(self, tipo, dado):
        m, n = os.urandom(4), len(dado)
        tam = struct.pack("!B", 128 | n) if n < 126 else struct.pack("!BH", 254, n) if n < 65536 else struct.pack("!BQ", 255, n)
        self.s.sendall(bytes([128 | tipo]) + tam + m + bytes(b ^ m[i % 4] for i, b in enumerate(dado)))

    def _le(self):
        texto = b""
        while True:
            a, b = self._tira(2)
            n = b & 127
            n = struct.unpack("!H", self._tira(2))[0] if n == 126 else struct.unpack("!Q", self._tira(8))[0] if n == 127 else n
            dado, tipo = self._tira(n), a & 15
            if tipo == 8:
                raise RuntimeError("a cTrader encerrou a conversa")
            if tipo == 9:
                self._manda(10, dado)
            elif tipo < 3:
                texto += dado
                if a & 128:
                    return json.loads(texto)

    def pede(self, tipo, **dados):
        self.n += 1
        eu = f"r{self.n}"
        self._manda(1, json.dumps(dict(clientMsgId=eu, payloadType=tipo, payload=dados)).encode())
        while True:
            r = self._le()
            if r.get("clientMsgId") == eu:
                p = r.get("payload", {})
                if r["payloadType"] in ERROS:
                    raise RuntimeError(f"{p.get('errorCode')}: {p.get('description', '')}")
                return p


def so_demo(contas):
    """Recusa conta real e qualquer conta sem a marca explícita de demo."""
    return [c for c in contas if c.get("isLive") is False]


def entrar(l, chaves):
    """Entra e devolve só as contas demo liberadas."""
    l.pede(APP, clientId=chaves[0], clientSecret=chaves[1])
    todas = l.pede(LISTA, accessToken=chaves[2]).get("ctidTraderAccount", [])
    demo = so_demo(todas)
    print(len(todas), "contas liberadas,", len(demo), "demo")
    return demo


def ler_chaves():
    chaves = [os.environ.get(k, "").strip() for k in CHAVES]
    falta = [k for k, v in zip(CHAVES, chaves) if not v]
    if falta:
        sys.exit("faltam nos Secrets: " + ", ".join(falta))
    return chaves


def ver(l, chaves):
    demo = entrar(l, chaves)
    out = []
    for c in demo:
        conta = int(c["ctidTraderAccountId"])
        l.pede(CONTA, ctidTraderAccountId=conta, accessToken=chaves[2])
        t = l.pede(TITULAR, ctidTraderAccountId=conta)["trader"]
        s = [x for x in l.pede(SIMBOLOS, ctidTraderAccountId=conta)["symbol"] if x.get("enabled", True)]
        ouro = [x for x in s if x.get("symbolName", "").upper().startswith("XAUUSD")]
        d = l.pede(SIMBOLO, ctidTraderAccountId=conta, symbolId=[int(ouro[0]["symbolId"])])["symbol"][0] if ouro else {}
        out.append(dict(final=str(c.get("traderLogin", ""))[-3:], corretora=c.get("brokerTitleShort"), saldo=int(t["balance"]) / 10 ** int(t.get("moneyDigits", 2)),
                        ativos=len(s), ouro=bool(ouro), minimo_ouro=int(d["minVolume"]) / 100 if d else None))
    return out


def principal(o):
    l = Linha()
    if o == "porta":
        print("a cTrader respondeu, versão", l.pede(VERSAO).get("version"))
    elif o == "ver":
        for c in ver(l, ler_chaves()):
            print(json.dumps(c, ensure_ascii=False))
    else:
        sys.exit("use: porta ou ver")


if __name__ == "__main__":
    principal(sys.argv[1] if len(sys.argv) > 1 else "")
