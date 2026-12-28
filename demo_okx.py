"""Copia as posições do robô Tendência para a conta DEMO da OKX.

Se a conta tiver perpétuos liberados, copia compras e vendas. Se tiver só Spot, copia
apenas as compras: vender a descoberto não existe em Spot, e fica na conta fantasma.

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
import time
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
    "50120": "a chave não tem permissão de Trade.",
    "50124": "esse mercado não está liberado para a chave."}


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


def no_passo(preco, inst):
    """Preço arredondado para o passo mínimo que a OKX aceita nesse par."""
    t = float(inst.get("tickSz") or 0)
    return texto(round(preco / t) * t if t else preco)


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
    perp = [] if modo == "1" else d.pedir("GET", "/api/v5/account/instruments?instType=SWAP")
    perp = {i["instId"] for i in perp} & {contrato(m) for m in MOEDAS}
    if perp:
        return "perpetuos", {}, [f"Chave aceita. Modo {nomes.get(modo, modo)}, com perpétuos de {len(perp)} das {len(MOEDAS)} moedas."]
    tem = {i["instId"]: i for i in d.pedir("GET", "/api/v5/account/instruments?instType=SPOT") if i.get("state", "live") == "live"}
    saldo = {x["ccy"]: float(x.get("availBal") or 0) for x in d.pedir("GET", "/api/v5/account/balance")[0]["details"]}
    pares = {}
    for m in MOEDAS:
        op = [q for q in ("USDT", "USDC", "USD") if f"{m}-{q}" in tem]
        if op:
            q = max(op, key=lambda q: saldo.get(q, 0))
            pares[m] = tem[f"{m}-{q}"]
    fora = [m for m in MOEDAS if m not in pares]
    dinheiro = ", ".join(f"{saldo[q]:,.0f} {q}".replace(",", ".") for q in ("USDT", "USDC", "USD") if saldo.get(q, 0) >= 1) or "nenhum dólar"
    return "spot", pares, [
        "Chave aceita. Conta em Spot: a demo copia só as compras, e as vendas ficam na conta fantasma.",
        f"Moedas liberadas: {len(pares)} de {len(MOEDAS)}." + (f" Fora: {', '.join(fora)}." if fora else "") + f" Saldo fictício: {dinheiro}."]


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
            stop = no_passo(quer[inst]["stop"], d.pedir("GET", f"/api/v5/public/instruments?instType=SWAP&instId={inst}")[0])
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
                attachAlgoOrds=[dict(slTriggerPx=no_passo(n["stop"], i), slOrdPx="-1")], **lado_pos(n["lado"])))
        tentar(f"abriu {inst}", entrar)
    return rel


# ---------- Spot ----------
# A conta demo já vem com moedas dentro, então o saldo não diz o que é do robô. O registro
# é a própria ordem de stop: enquanto existe um stop com o nome "robo...", a compra está aberta.

def abertas_spot(d):
    out = {}
    for a in d.pedir("GET", "/api/v5/trade/orders-algo-pending?ordType=conditional&instType=SPOT"):
        if (a.get("algoClOrdId") or "").startswith("robo"):
            out.setdefault(a["instId"].split("-")[0], []).append(a)
    return {m: sorted(v, key=lambda a: a["algoClOrdId"]) for m, v in out.items()}


def por_stop(d, m, par, qtd, stop):
    d.pedir("POST", "/api/v5/trade/order-algo", dict(
        instId=par["instId"], tdMode="cash", side="sell", ordType="conditional", sz=qtd, slTriggerPx=no_passo(stop, par), slOrdPx="-1",
        algoClOrdId=f"robo{m}{time.time_ns() // 10 ** 6}"))


def tirar_stop(d, lista):
    d.pedir("POST", "/api/v5/trade/cancel-algos", [dict(instId=a["instId"], algoId=a["algoId"]) for a in lista])


def vender_spot(d, inst, qtd):
    d.pedir("POST", "/api/v5/trade/order", dict(instId=inst, tdMode="cash", side="sell", ordType="market", sz=qtd))


def comprar_spot(d, m, par, qtd, stop):
    """Compra e coloca o stop. Se o stop falhar, desfaz a compra na hora."""
    inst, lote = par["instId"], float(par["lotSz"])
    tam = arredonda(qtd, lote)
    if tam < float(par["minSz"]):
        raise RuntimeError("compra menor que o mínimo da OKX")
    o = d.pedir("POST", "/api/v5/trade/order", dict(instId=inst, tdMode="cash", side="buy", ordType="market",
                                                    sz=texto(tam), tgtCcy="base_ccy"))[0]
    for _ in range(10):
        f = d.pedir("GET", f"/api/v5/trade/order?instId={inst}&ordId={o['ordId']}")[0]
        if f["state"] in ("filled", "canceled", "mmp_canceled"):
            break
        time.sleep(0.5)
    veio = float(f.get("accFillSz") or 0) + (float(f.get("fee") or 0) if f.get("feeCcy") == m else 0)   # a taxa sai da moeda
    veio = texto(arredonda(veio, lote))
    if float(veio) <= 0:
        raise RuntimeError("a compra não foi executada")
    try:
        por_stop(d, m, par, veio, stop)
    except Exception as e:
        vender_spot(d, inst, veio)
        raise RuntimeError(f"stop recusado, compra desfeita: {e}") from None
    return veio


def sincronizar_spot(d, pares, alvo, novas, parar=False):
    rel, abertas = [], abertas_spot(d)
    alvo = {} if parar else {m: x for m, x in alvo.items() if x["lado"] == 1}
    novas = {} if parar else novas

    def tentar(nome, f):
        try:
            f()
            rel.append(nome)
        except Exception as e:
            rel.append(f"ERRO {nome}: {e}")

    for m, lista in abertas.items():
        atual, velhos = lista[-1], lista[:-1]
        if m not in alvo:
            if m in novas and novas[m]["lado"] == 1:     # comprada nesta mesma janela de 4h: já está certa
                continue
            tentar(f"vendeu {m}", lambda: (tirar_stop(d, lista), vender_spot(d, atual["instId"], atual["sz"])))
            continue

        def mover():
            par = pares.get(m) or dict(instId=atual["instId"])
            if float(atual["slTriggerPx"]) != float(no_passo(alvo[m]["stop"], par)):
                por_stop(d, m, par, atual["sz"], alvo[m]["stop"])
                tirar_stop(d, lista)
                rel.append(f"moveu o stop de {m} para {no_passo(alvo[m]['stop'], par)}")
            elif velhos:
                tirar_stop(d, velhos)
        try:
            mover()
        except Exception as e:
            rel.append(f"ERRO stop {m}: {e}")

    for m, n in novas.items():
        if n["lado"] == -1:
            rel.append(f"{m}: venda, só na conta fantasma")
        elif m not in pares:
            rel.append(f"{m}: moeda não liberada na demo")
        elif m not in abertas:
            tentar(f"comprou {m}", lambda: comprar_spot(d, m, pares[m], n["qtd"], n["stop"]))
    return rel


def ensaio(d):
    """Compra uns US$ 20 fictícios de bitcoin, coloca, confere, move e tira o stop, e vende."""
    tipo, pares, rel = verificar(d)
    print("\n".join(rel))
    if tipo != "spot":
        return print("Ensaio disponível só para Spot.")
    inst = pares["BTC"]["instId"]
    preco = float(d.pedir("GET", f"/api/v5/market/ticker?instId={inst}")[0]["last"])
    tem = {x["ccy"]: float(x.get("availBal") or 0) for x in d.pedir("GET", "/api/v5/account/balance")[0]["details"]}
    moeda = inst.split("-")[1]
    if tem.get(moeda, 0) < 2600 and "BTC" not in abertas_spot(d):      # a demo vem com BTC, mas sem o dinheiro que os pares pedem
        q = texto(arredonda(min((3000 - tem.get(moeda, 0)) / preco, tem.get("BTC", 0)), float(pares["BTC"]["lotSz"])))
        vender_spot(d, inst, q)
        print(f"trocou {q} BTC fictício por {moeda}")
        time.sleep(2)
    if "BTC" in abertas_spot(d):
        return print("Já existe uma compra de BTC do robô: ensaio cancelado para não mexer nela.")
    print("comprou", comprar_spot(d, "BTC", pares["BTC"], 20 / preco, round(preco * .9, 1)), inst, "a cerca de", preco)
    for nome, stop in (("stop colocado", None), ("stop movido", round(preco * .95, 1))):
        if stop:
            print(sincronizar_spot(d, pares, {**{m: dict(lado=1, stop=float(v[-1]["slTriggerPx"])) for m, v in abertas_spot(d).items()},
                                              "BTC": dict(lado=1, stop=stop)}, {}))
        time.sleep(1)
        a = abertas_spot(d)["BTC"]
        assert len(a) == 1, f"esperava 1 stop, achei {len(a)}"
        print(nome, "em", a[0]["slTriggerPx"])
    a = abertas_spot(d)["BTC"]
    tirar_stop(d, a)
    vender_spot(d, inst, a[0]["sz"])
    time.sleep(1)
    assert "BTC" not in abertas_spot(d)
    print("vendeu tudo. ENSAIO COMPLETO")


if __name__ == "__main__":
    ensaio(Demo.do_ambiente())
