"""O robô do ouro na conta DEMO da Pepperstone. Espelha o robô fantasma da estação: quem decide é `ouro.py`.

python pepper_ouro.py ensaio    mostra o que faria, sem mandar nada
python pepper_ouro.py rodar     manda para a demo

A cada hora:
  1. lê a decisão da estação (`docs/orbita.json`). Decisão com mais de 2 horas não vale.
  2. acerta o preço: a estação usa o contrato da OKX, a demo usa o XAUUSD da Pepperstone. A ordem vai à mesma
     distância do preço, medida no mesmo candle fechado. Sem candle da Pepperstone naquela hora, o mercado está
     fechado e não há ordem. Diferença acima de 1% entre os dois preços: não opera.
  3. troca a ordem de compra limite. Ela já nasce com stop e alvo na corretora e vence em 90 minutos: se o GitHub
     parar, a ordem some sozinha.
  4. com posição aberta, só vigia: confere stop e alvo, e fecha se passar de 7 dias.
Travas: uma posição por vez, 1% de risco, no máximo o valor da conta em ouro, para tudo se cair 20% do topo.
Só mexe no que tem a etiqueta do robô: o que o Anderson abrir na mão fica quieto.
"""
import json
import math
import os
import sys
import time

import pepper as P
from motor import DIA

AQUI = os.path.dirname(os.path.abspath(__file__))
H1, ETIQUETA = 3600 * 1000, "robo-ouro"
RISCO, PRAZO, VENCE, VELHA, DESVIO, TRAVA = .01, 7 * DIA, 90 * 60 * 1000, 2 * H1, .01, .20
NOVA, CANCELA, FECHA, ATIVOS, ABERTAS, NEGOCIOS, CANDLES = 2106, 2108, 2111, 2112, 2124, 2133, 2137
COMPRA, LIMITE, ATE_DATA, HORA = 1, 2, 1, 9


class Demo:
    """A conta demo, só com o que o robô precisa."""

    def __init__(self, linha, chaves, final=None):
        contas = [c for c in P.entrar(linha, chaves) if not final or str(c.get("traderLogin", "")).endswith(final)]
        if len(contas) != 1:
            raise RuntimeError(f"preciso de exatamente uma conta demo liberada, achei {len(contas)}")
        self.l, self.id = linha, int(contas[0]["ctidTraderAccountId"])
        self.pede(P.CONTA, accessToken=chaves[2])
        nomes = {x.get("symbolName", "").upper(): int(x["symbolId"]) for x in self.pede(P.SIMBOLOS)["symbol"] if x.get("enabled", True)}
        self.ouro, self.cambio = nomes["XAUUSD"], nomes["AUDUSD"]
        self.regra = self.pede(P.SIMBOLO, symbolId=[self.ouro])["symbol"][0]

    def pede(self, tipo, **d):
        return self.l.pede(tipo, ctidTraderAccountId=self.id, **d)

    def saldo(self):
        t = self.pede(P.TITULAR)["trader"]
        moeda = {int(a["assetId"]): a["name"] for a in self.pede(ATIVOS)["asset"]}[int(t["depositAssetId"])]
        return int(t["balance"]) / 10 ** int(t.get("moneyDigits", 2)), moeda

    def fechamento(self, simbolo, hora):
        """Fechamento do candle de 1 hora que abriu em `hora`, ou None se o mercado não abriu."""
        v = self.pede(CANDLES, symbolId=simbolo, period=HORA, fromTimestamp=hora, toTimestamp=hora + H1).get("trendbar", [])
        v = [x for x in v if int(x["utcTimestampInMinutes"]) * 60000 == hora]
        return (int(v[0]["low"]) + int(v[0].get("deltaClose", 0))) / 1e5 if v else None

    def minhas(self):
        r = self.pede(ABERTAS)
        eu = lambda x: x["tradeData"].get("label") == ETIQUETA and int(x["tradeData"]["symbolId"]) == self.ouro
        return [p for p in r.get("position", []) if eu(p)], [o for o in r.get("order", []) if eu(o) and not o.get("closingOrder") and o.get("orderType") in (LIMITE, "LIMIT")]

    def fechados(self, desde, agora):
        """Resultado das operações do robô já encerradas."""
        out, a = [], desde
        while a < agora:
            r = self.pede(NEGOCIOS, fromTimestamp=a, toTimestamp=min(a + 7 * DIA, agora), maxRows=500)
            for d in r.get("deal", []):
                f = d.get("closePositionDetail")
                if f and d.get("label") == ETIQUETA:
                    q = 10 ** int(f.get("moneyDigits", 2))
                    out.append(dict(ate=int(d["executionTimestamp"]), entrada=f["entryPrice"], saida=d.get("executionPrice"),
                                    res=round((int(f["grossProfit"]) + int(f["swap"]) + int(f["commission"]) - int(f.get("pnlConversionFee", 0))) / q, 2)))
            a += 7 * DIA
        return out


def tamanho(saldo, por_ponto, preco, dist, regra):
    """Volume em centésimos de onça. `por_ponto`: quanto vale 1 dólar na moeda da conta. Zero se nem a menor ordem cabe no risco."""
    oncas = min(saldo * RISCO / (dist * por_ponto), saldo / (preco * por_ponto))
    passo = int(regra["stepVolume"])
    v = math.floor(oncas * 100 / passo + 1e-9) * passo
    return v if v >= int(regra["minVolume"]) else 0


def plano(decisao, preco, saldo, por_ponto, regra, agora):
    """(ordem para mandar ou None, motivo)"""
    robo = decisao["robo"]
    if agora - decisao["fechou"] > VELHA:
        return None, "a decisão da estação está velha"
    if robo["estado"] != "ordem" or not robo.get("ordem"):
        return None, f"a estação não tem ordem ({robo['estado']})"
    if preco is None:
        return None, "mercado do ouro fechado na Pepperstone"
    acerto = preco - robo["preco"]
    if abs(acerto) > DESVIO * preco:
        return None, "os preços da OKX e da Pepperstone estão longe demais"
    o, d = robo["ordem"], int(regra["digits"])
    limite, dist = round(o["preco"] + acerto, d), o["preco"] - o["stop"]
    if not (dist > 0 and limite < preco):
        return None, "a ordem não está abaixo do preço"
    v = tamanho(saldo, por_ponto, limite, dist, regra)
    if not v:
        return None, "a menor ordem da corretora passa de 1% de risco"
    return dict(volume=v, limitPrice=limite, stopLoss=round(limite - dist, d), takeProfit=round(limite + 2 * dist, d)), "ordem de compra no recuo"


def protegida(x, casas=1e-6):
    return (x.get("stopLoss") or 0) > casas and (x.get("takeProfit") or 0) > casas


def rodada(demo, decisao, estado, agora, valer):
    """Uma passada. Devolve o novo estado, que vai para a página."""
    feito, manda = [], lambda texto, *a, **k: (feito.append(texto), demo.pede(*a, **k) if valer else None)
    saldo, moeda = demo.saldo()
    hora = decisao["fechou"] - H1
    if moeda == "AUD":
        cambio = demo.fechamento(demo.cambio, hora)
        por_ponto = 1 / cambio if cambio else None
    elif moeda == "USD":
        por_ponto = 1.0
    else:
        raise RuntimeError(f"conta em {moeda}: só sei calcular em AUD ou USD")
    topo = max(saldo, estado.get("topo", 0))
    parado = estado.get("parado", False) or saldo <= topo * (1 - TRAVA)
    posicoes, ordens = demo.minhas()
    for p in posicoes:
        if not protegida(p):
            manda("fechou uma posição sem stop ou sem alvo", FECHA, positionId=int(p["positionId"]), volume=int(p["tradeData"]["volume"]))
        elif agora - int(p["tradeData"]["openTimestamp"]) >= PRAZO:
            manda("fechou por prazo de 7 dias", FECHA, positionId=int(p["positionId"]), volume=int(p["tradeData"]["volume"]))
    # o GitHub chama várias vezes por hora: cada decisão da estação vale uma ordem só, mesmo que ela já tenha entrado e saído
    repetida = estado.get("mandou") == decisao["fechou"] and not parado
    for o in ordens if posicoes or not repetida else []:
        manda("tirou a ordem anterior", CANCELA, orderId=int(o["orderId"]))
    if valer and not (repetida and not posicoes) and (posicoes or ordens):
        posicoes, ordens = demo.minhas()                       # a ordem pode ter sido executada enquanto era cancelada
        if ordens:
            raise RuntimeError("a ordem antiga não saiu")
    preco, ordem, mandou = None, None, estado.get("mandou")
    if posicoes:
        motivo = "já existe uma posição aberta"
    elif parado:
        motivo = "parado: a conta caiu 20% do topo"
    elif repetida:
        motivo = "a ordem desta hora já foi mandada"
    else:
        preco = demo.fechamento(demo.ouro, hora) if por_ponto else None
        ordem, motivo = plano(decisao, preco, saldo, por_ponto, demo.regra, agora)
        if ordem:
            manda("mandou a ordem de compra", NOVA, symbolId=demo.ouro, orderType=LIMITE, tradeSide=COMPRA, timeInForce=ATE_DATA, expirationTimestamp=agora + VENCE,
                  label=ETIQUETA, clientOrderId=f"ouro-{decisao['fechou']}", **ordem)
            if valer:
                posicoes, ordens = demo.minhas()
                if len(posicoes) + len(ordens) != 1 or not protegida((posicoes + ordens)[0]):
                    for o in ordens:
                        demo.pede(CANCELA, orderId=int(o["orderId"]))
                    raise RuntimeError("a corretora não confirmou a ordem com stop e alvo")
                mandou = decisao["fechou"]
    desde = estado.get("desde", agora)
    pos = [dict(entrada=p.get("price"), oncas=int(p["tradeData"]["volume"]) / 100, stop=p.get("stopLoss"), alvo=p.get("takeProfit"), desde=int(p["tradeData"]["openTimestamp"])) for p in posicoes]
    if repetida and ordens and not ordem:
        o = ordens[0]
        ordem = dict(limitPrice=o.get("limitPrice"), stopLoss=o.get("stopLoss"), takeProfit=o.get("takeProfit"), volume=int(o["tradeData"]["volume"]))
    return dict(desde=desde, mandou=mandou, visto=agora, valendo=valer, moeda=moeda, saldo=round(saldo, 2), topo=round(topo, 2), parado=parado, motivo=motivo, feito=feito, preco=preco,
                ordem=ordem and dict(preco=ordem["limitPrice"], stop=ordem["stopLoss"], alvo=ordem["takeProfit"], oncas=ordem["volume"] / 100), posicao=pos[0] if pos else None,
                fechadas=demo.fechados(desde, agora) if agora > desde else [])


def principal(modo):
    if modo not in ("ensaio", "rodar"):
        sys.exit("use: ensaio ou rodar")
    chaves, arq = P.ler_chaves(), os.path.join(AQUI, "docs", "pepper.json")
    decisao = json.load(open(os.path.join(AQUI, "docs", "orbita.json"), encoding="utf-8")).get("ouro")
    if not decisao:
        sys.exit("a estação não publicou a decisão do ouro")
    estado = json.load(open(arq, encoding="utf-8")) if os.path.exists(arq) else {}
    novo = rodada(Demo(P.Linha(), chaves, os.environ.get("PEPPER_CONTA", "").strip()), decisao, estado, int(time.time() * 1000), modo == "rodar")
    print(json.dumps(novo, ensure_ascii=False, indent=1))
    if modo == "rodar":
        json.dump(novo, open(arq, "w", encoding="utf-8"), ensure_ascii=False)


if __name__ == "__main__":
    principal(sys.argv[1] if len(sys.argv) > 1 else "")
