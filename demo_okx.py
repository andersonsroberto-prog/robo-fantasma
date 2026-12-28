"""Copia as posições do robô Tendência para a conta DEMO da OKX.

Este arquivo só fala com a demo: o cabeçalho x-simulated-trading vai fixo em todo
pedido, e não existe opção para tirar. Uma chave de conta real é recusada pela OKX
quando chega com esse cabeçalho.
"""
import base64
import datetime
import hashlib
import hmac
import json
import os
import re
import urllib.error
import urllib.request

from okx import MOEDAS, contrato


BASES = ["https://us.okx.com", "https://openapi.okx.com", "https://eea.okx.com"]
EXPLICA = {
    "50101": "a chave é da conta real, não da demo. Crie a chave dentro de Demo trading.",
    "50103": "falta a API key.", "50104": "falta a Passphrase.",
    "50105": "a Passphrase está errada. Confira OKX_DEMO_PASSPHRASE.",
    "50110": "a chave só aceita certos endereços IP. Deixe o campo de IP em branco.",
    "50111": "a API key está errada. Confira OKX_DEMO_KEY.",
    "50113": "a Secret key está errada. Confira OKX_DEMO_SECRET.",
    "50119": "a OKX não encontrou essa API key. Confira OKX_DEMO_KEY.",
    "50120": "a chave não tem permissão de Trade."}


class Recusa(RuntimeError):
    def __init__(self, caminho, codigo, msg):
        self.codigo = codigo
        super().__init__(f"{caminho.split('?')[0]}: {codigo} {EXPLICA.get(codigo, msg)}")


class Demo:
    def __init__(self, chave, segredo, senha, base="https://us.okx.com", abrir=urllib.request.urlopen):
        self.chave, self.segredo, self.senha, self.base, self._abrir = chave, segredo, senha, base, abrir

    @classmethod
    def do_ambiente(cls):
        k = [os.environ.get(x, "").strip() for x in ("OKX_DEMO_KEY", "OKX_DEMO_SECRET", "OKX_DEMO_PASSPHRASE")]
        return cls(*k, base=os.environ.get("OKX_BASE", "").strip() or "https://us.okx.com") if all(k) else None

    def pedir(self, metodo, caminho, corpo=None):
        agora = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
        texto = json.dumps(corpo) if corpo is not None else ""
        ass = base64.b64encode(hmac.new(self.segredo.encode(), (agora + metodo + caminho + texto).encode(),
                                        hashlib.sha256).digest()).decode()
        req = urllib.request.Request(self.base + caminho, method=metodo, data=texto.encode() or None, headers={
            "OK-ACCESS-KEY": self.chave, "OK-ACCESS-SIGN": ass, "OK-ACCESS-TIMESTAMP": agora,
            "OK-ACCESS-PASSPHRASE": self.senha.encode().decode("latin-1"),   # envia acentos em UTF-8
            "Content-Type": "application/json",
            "User-Agent": "robo-fantasma/1.0", "x-simulated-trading": "1"})
        try:
            r = json.load(self._abrir(req, timeout=20))
        except urllib.error.HTTPError as e:              # a OKX explica a recusa no corpo da resposta
            try:
                r = json.loads(e.read())
                assert r["code"] != "0"
            except Exception:
                raise Recusa(caminho, f"HTTP {e.code}", "sem explicação da OKX") from None
        if r.get("code") != "0":
            det = "; ".join(x.get("sMsg", "") for x in r.get("data") or [] if isinstance(x, dict))
            raise Recusa(caminho, str(r.get("code")), f"{r.get('msg')} {det}".strip())

        return r["data"]

    def formato(self):
        """Confere só o formato, sem mostrar nada da chave."""
        ruins = []
        if not re.fullmatch(r"[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", self.chave):
            ruins.append("OKX_DEMO_KEY não parece uma API key (36 caracteres com traços)")
        if not re.fullmatch(r"[0-9a-fA-F]{32}", self.segredo):
            ruins.append("OKX_DEMO_SECRET não parece uma Secret key (32 letras e números, sem traços)")
        return ruins


def texto(x):
    return f"{x:.10f}".rstrip("0").rstrip(".")


def arredonda(x, passo):
    return int(x / passo + 1e-9) * passo


def verificar(d):
    """Diz se a chave funciona, em que modo a conta está e quais moedas do robô ela pode operar."""
    for base in [d.base] + [b for b in BASES if b != d.base]:
        try:
            antes, d.base = d.base, base
            modo = str(d.pedir("GET", "/api/v5/account/config")[0].get("acctLv"))
            break
        except Recusa as e:
            d.base = antes
            if e.codigo != "50119" or base == BASES[-1]:   # 50119 também aparece quando o endereço é de outra região
                raise RuntimeError(str(e).split(": ", 1)[1] + "".join(f" {x}." for x in d.formato())) from None
    nomes = {"1": "Spot", "2": "Futures", "3": "Multi-currency margin", "4": "Portfolio margin"}
    rel = [f"Chave aceita. Modo da conta demo: {nomes.get(modo, modo)}."]
    if modo == "1":
        rel.append("Falta mudar o modo da conta demo para Futures: em Spot não dá para operar perpétuos.")
    try:
        tem = {i["instId"] for i in d.pedir("GET", "/api/v5/account/instruments?instType=SWAP")}
        fora = [m for m in MOEDAS if contrato(m) not in tem]
        rel.append(f"Perpétuos liberados: {len(MOEDAS) - len(fora)} de {len(MOEDAS)} moedas do robô."
                   + (f" Sem acesso a {', '.join(fora)}." if fora else ""))
    except Exception as e:
        rel.append(f"ERRO ao listar os perpétuos: {e}")
    return rel


def sincronizar(d, alvo, novas, parar=False):
    """alvo: posições do robô {moeda: {lado, stop}}. novas: a abrir agora {moeda: {lado, qtd, stop}}."""
    rel = []
    duplo = d.pedir("GET", "/api/v5/account/config")[0].get("posMode") == "long_short_mode"
    lado_pos = lambda lado: {"posSide": "long" if lado == 1 else "short"} if duplo else {}
    abertas = {}
    for p in d.pedir("GET", "/api/v5/account/positions?instType=SWAP"):
        q = float(p["pos"] or 0)
        if q:
            lado = {"long": 1, "short": -1}.get(p.get("posSide"), 1 if q > 0 else -1)
            abertas[p["instId"]] = dict(lado=lado, modo=p["mgnMode"])
    if parar:
        alvo, novas = {}, {}
    quer = {contrato(m): x for m, x in alvo.items()}

    def tentar(nome, f):
        try:
            f()
            rel.append(nome)
        except Exception as e:                       # uma moeda com erro não pode travar as outras
            rel.append(f"ERRO {nome}: {e}")

    for inst, p in list(abertas.items()):            # o robô já saiu, ou está do outro lado: fecha
        if inst not in quer or quer[inst]["lado"] != p["lado"]:
            tentar(f"fechou {inst}", lambda: d.pedir("POST", "/api/v5/trade/close-position",
                   dict(instId=inst, mgnMode=p["modo"], **lado_pos(p["lado"]))))
            del abertas[inst]

    for inst, p in abertas.items():                  # leva o stop móvel para a corretora
        def mover(inst=inst, p=p):
            velhos = d.pedir("GET", f"/api/v5/trade/orders-algo-pending?ordType=conditional&instId={inst}")
            stop = texto(quer[inst]["stop"])
            if any(abs(float(a.get("slTriggerPx") or 0) / float(stop) - 1) < 1e-4 for a in velhos):
                return
            d.pedir("POST", "/api/v5/trade/order-algo", dict(      # primeiro o novo, depois cancela o antigo
                instId=inst, tdMode=p["modo"], side="sell" if p["lado"] == 1 else "buy", ordType="conditional",
                closeFraction="1", reduceOnly=True, slTriggerPx=stop, slOrdPx="-1", **lado_pos(p["lado"])))
            if velhos:
                d.pedir("POST", "/api/v5/trade/cancel-algos", [dict(instId=inst, algoId=a["algoId"]) for a in velhos])
        tentar(f"stop {inst}", mover)

    for m, n in novas.items():
        inst = contrato(m)
        if inst in abertas:
            continue                                 # nunca reforça

        def entrar():
            i = d.pedir("GET", f"/api/v5/public/instruments?instType=SWAP&instId={inst}")[0]
            tam = arredonda(n["qtd"] / float(i["ctVal"]), float(i["lotSz"]))
            if tam < float(i["minSz"]):
                raise RuntimeError("posição menor que o mínimo do contrato")
            d.pedir("POST", "/api/v5/account/set-leverage", dict(instId=inst, lever="1", mgnMode="isolated", **lado_pos(n["lado"])))
            d.pedir("POST", "/api/v5/trade/order", dict(
                instId=inst, tdMode="isolated", side="buy" if n["lado"] == 1 else "sell", ordType="market", sz=texto(tam),
                attachAlgoOrds=[dict(slTriggerPx=texto(n["stop"]), slOrdPx="-1")], **lado_pos(n["lado"])))
        tentar(f"abriu {inst}", entrar)
    return rel
