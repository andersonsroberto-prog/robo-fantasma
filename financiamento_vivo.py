"""Robô do financiamento ao vivo, em conta fantasma. Nenhum dinheiro de verdade.

O Anderson aprovou em 31/12/2026. É a mesma regra de `financiamento.py`, usando a mesma classe `Posicao`: compra a moeda à vista, vende a mesma
quantia no contrato e recebe a taxa que os comprados pagam. De cada $100, $66,67 viram moeda e $33,33 ficam de garantia do contrato.
Três contas de US$ 1.000, com os cortes do teste: "sempre" (a que vale), "paga" e "varre" (só informam).
O que muda ao vivo:
  - a corretora é a OKX. O teste foi na Binance, que não responde ao GitHub. A taxa das duas não é igual
  - compra e venda saem no meio da cotação do instante em que o robô acordou, pagando a corretagem do teste e metade do spread visto em cada ponta
  - o contrato é conferido pela máxima de cada hora (no teste, de cada 8 horas)
  - "varre" escolhe entre as moedas que têm à vista e contrato na OKX e giram US$ 50 milhões por dia, na média de 7 dias
Decide de 8 em 8 horas, às 0h, 8h e 16h UTC (21h, 5h e 13h em Fortaleza), que é quando a taxa é paga. De hora em hora só confere.

Critério escrito antes de começar, para a revisão de 90 dias, só da conta "sempre":
  1. render mais que o título de 3 meses dos Estados Unidos no mesmo período, já com custos
  2. pior queda de no máximo 2% (no teste, sem liquidação, ela ficou em 0,1% em 2024 e 2025)
  3. nenhuma liquidação
Passar aqui não aprova a regra: 90 dias não mostram corretora quebrando nem contrato fechado à força. Mostra se a taxa de hoje ainda paga o trabalho.
"""
import json
import os
import time

import financiamento as F
import okx

H1, H8, DIA, AQUI = 3600000, F.H8, F.DIA, F.AQUI
CAPITAL, SEMANA, ESPERA, PREFILTRO = 1000.0, 7 * DIA, 2 * H1, 2e7
VALE, REVISAO = "sempre", 90 * DIA
FORA = {"USDC", "USDE", "USD1", "FDUSD", "DAI", "TUSD", "PYUSD", "XAUT", "PAXG", "XAU", "XAG"}
GRANDES = [s[:-4] for s in F.GRANDES]
ARQ = "financiamento_vivo.json"
CAMPOS = ("i", "k", "inicio", "recebido", "custos", "ajustes", "esc", "q", "e", "f", "s", "s0", "f0", "vista", "contrato", "ate", "pago_ate", "pagamentos")


class Mercado:
    """O que o robô precisa da OKX nesta rodada. Cada coisa é lida uma vez só."""

    def __init__(self, ler, agora):
        self.ler, self.agora, self._v, self._t = ler, agora, {}, {}
        par = lambda tipo, fim: {t["instId"][:-len(fim)]: t for t in ler("/api/v5/market/tickers", instType=tipo) if t["instId"].endswith(fim)}
        self.vista, self.contrato = par("SPOT", "-USDT"), par("SWAP", "-USDT-SWAP")

    def cotar(self, m):
        """(meio à vista, meio do contrato, metade do maior spread) ou None."""
        try:
            (a, b), (c, d) = ((float(t["askPx"]), float(t["bidPx"])) for t in (self.vista[m], self.contrato[m]))
        except (KeyError, ValueError):
            return None
        if min(a, b, c, d) <= 0:
            return None
        s, f = (a + b) / 2, (c + d) / 2
        return s, f, max((a - b) / 2 / s, (c - d) / 2 / f, 0.0)

    def velas(self, m, desde):
        """Candles de 1 hora do contrato, fechados, que terminaram depois de `desde`."""
        k = (m, desde - desde % H1)
        if k not in self._v:
            self._v[k] = [v for v in okx.candles(m, k[1], None, self.ler, "1H", 0) if v[0] + H1 <= self.agora]
        return [v for v in self._v[k] if v[0] + H1 > desde]

    def taxas(self, m, desde):
        """[(hora do pagamento, taxa)] depois de `desde`, do mais antigo para o mais novo."""
        if m not in self._t or self._t[m][0] > desde:
            t = okx.financiamento(m, desde, self.ler, H1)
            self._t[m] = (desde, sorted((k, x) for k, x in t.items() if k <= self.agora))
        return [(k, x) for k, x in self._t[m][1] if k > desde]

    def media(self, m, b):
        """Taxa ao ano, pela média dos 7 dias que terminam em `b`."""
        return sum(x for t, x in self.taxas(m, b - SEMANA) if t <= b) * 365 / 7

    def candidatas(self):
        g = lambda t: float(t["volCcy24h"] or 0) * float(t["last"] or 0)
        return [m for m in self.contrato if m in self.vista and m not in FORA and g(self.contrato[m]) >= PREFILTRO and (c := self.cotar(m)) and abs(c[1] / c[0] - 1) < .02]

    def giro(self, m):
        """Giro médio por dia, em dólar, nos últimos 7 dias. Zero se o contrato é novo demais."""
        v = okx.candles(m, self.agora - self.agora % DIA - 8 * DIA, None, self.ler, "1Dutc", 0, True)[-7:]
        return sum(x[5] * x[4] for x in v) / 7 if len(v) == 7 else 0.0


# ---- posição: a classe do teste, mais o que a página precisa mostrar
def guardar(p):
    return {c: getattr(p, c) for c in CAMPOS}


def voltar(d):
    p = object.__new__(F.Posicao)
    p.__dict__.update(d)
    return p


def abrir(m, valor, cota, agora):
    s, f, esc = cota
    p = object.__new__(F.Posicao)
    p.i, p.k, p.inicio, p.recebido, p.custos, p.ajustes, p.esc = m, agora, valor, 0.0, 0.0, 0, esc
    p.q = valor / (1 + 1 / F.ALAV) / s
    c = p.custo(p.q, s, f)
    p.e, p.custos, p.f = valor - p.q * s - c, c, f
    p.s = p.s0 = s
    p.f0, p.vista, p.contrato, p.ate, p.pago_ate, p.pagamentos = f, 0.0, 0.0, agora - agora % H1, agora, 0
    return p


def pagar(p, taxas, ate, preco, livro, conta):
    for t, x in taxas:
        if p.pago_ate < t <= ate:
            v = x * p.q * preco
            p.e += v
            p.recebido += v
            p.pago_ate, p.pagamentos = t, p.pagamentos + 1
            livro.append(dict(t=t, conta=conta, moeda=p.i, taxa=x, valor=round(v, 4)))


def andar(p, mercado, cota, livro, conta):
    """Traz a posição até agora: cada hora fechada, cada pagamento e a cotação do instante. False se o contrato foi liquidado."""
    taxas = mercado.taxas(p.i, p.pago_ate)
    pagar(p, taxas, p.ate, p.f, livro, conta)                                     # pagamento que a corretora publicou atrasado

    def passo(alta, f):
        antes, e = p.f, p.e
        if not p.trecho(alta, None, f, 0.0):
            p.contrato -= e
            return False
        p.contrato -= p.q * (f - antes)
        return True
    for v in mercado.velas(p.i, p.ate):
        if not passo(v[2], v[4]):
            return False
        p.ate = v[0] + H1
        pagar(p, taxas, p.ate, v[4], livro, conta)
    if cota:
        p.vista += p.q * (cota[0] - p.s)
        p.s, p.esc = cota[0], cota[2]
        return passo(cota[1], cota[1])
    return True


# ---- a conta
def total(c):
    return c["caixa"] + sum(p.valor(p.s) for p in c["pos"])


def fechar(c, p, agora, motivo):
    custo = p.custo(p.q, p.s, p.f) if motivo != "liquidada" else p.q * p.s * (F.TX_VISTA + p.esc)
    p.custos += custo
    v = p.valor(p.s) - custo
    c["caixa"] += v
    c["pos"].remove(p)
    c["ops"].append(dict(moeda=p.i, desde=p.k, ate=agora, r=round(v / p.inicio - 1, 6), res=round(v - p.inicio, 2), recebido=round(p.recebido, 2), custos=round(p.custos, 2), ajustes=p.ajustes, motivo=motivo))


def decidir(nome, c, mercado, b, medias):
    """A mesma ordem do teste: ajusta a garantia, sai de quem parou de pagar, entra em quem mais paga."""
    r, agora = F.REGRAS[nome], mercado.agora
    for p in c["pos"]:
        if mercado.cotar(p.i):
            q, custos = p.q, p.custos
            p.ajustar(p.s)
            if p.q != q:
                c["ajustes"].append(dict(t=agora, moeda=p.i, de=round(q * p.s, 2), para=round(p.q * p.s, 2), custo=round(p.custos - custos, 4)))
    if r["sai"] is not None:
        for p in [p for p in c["pos"] if mercado.cotar(p.i) and medias(p.i) < r["sai"]]:
            fechar(c, p, agora, "parou de pagar")
    tem = {p.i for p in c["pos"]}
    livres = [m for m in (mercado.candidatas() if r["todas"] else GRANDES) if m not in tem and mercado.cotar(m)]
    if r["entra"] is not None:
        livres = [m for m in livres if medias(m) >= r["entra"]]
    if r["todas"]:
        livres = [m for m in livres if mercado.giro(m) >= F.GIRO]
    for m in sorted(livres, key=lambda m: -medias(m))[:r["vagas"] - len(c["pos"])]:
        t = total(c)
        v = min(c["caixa"], t / r["vagas"])
        if v >= .01 * t:
            c["caixa"] -= v
            c["pos"].append(abrir(m, v, mercado.cotar(m), agora))


def ate_liquidar(p):
    """Quanto o preço ainda pode subir antes de a garantia acabar."""
    return (p.e / p.q + p.f) / (1 + F.MANTEM) / p.f - 1


def mostrar(p):
    a = lambda x, n=4: round(x, n)
    return dict(moeda=p.i, desde=p.k, inicio=a(p.inicio, 2), valor=a(p.valor(p.s)), qtd=p.q, vista=a(p.vista), contrato=a(p.contrato), recebido=a(p.recebido), custos=a(p.custos), pagamentos=p.pagamentos,
                ajustes=p.ajustes, preco=p.s, preco0=p.s0, garantia=a(p.e / (p.q * p.f)), folga=a(ate_liquidar(p)))


def taxa_fixa(antes, agora):
    """Título de 3 meses dos Estados Unidos, em fração ao ano. Se o Yahoo não responder, vale a última."""
    import mercados
    try:
        return round(mercados.yahoo("^IRX", agora - 15 * DIA, agora)[-1][4] / 100, 5)
    except Exception as e:
        print("financiamento: sem a renda fixa", str(e)[:80], flush=True)
        return antes


def seguro(ler):
    """Fundo que cobre quem quebra na OKX. Quando ele cai rápido, a corretora fecha à força contratos de quem está ganhando, como os deste robô."""
    out = {}
    for m in GRANDES:
        try:
            d = sorted((int(x["ts"]), float(x["balance"])) for g in ler("/api/v5/public/insurance-fund", instType="SWAP", instFamily=m + "-USDT") for x in g["details"])
            out[m] = dict(saldo=round(d[-1][1]), antes=round(next((v for t, v in reversed(d) if t <= d[-1][0] - SEMANA), d[0][1])), t=d[-1][0])
        except Exception as e:
            print("financiamento: sem o fundo de", m, str(e)[:80], flush=True)
    return out


def rodada(ler=None, agora=None, fixa=taxa_fixa):
    if ler is None:
        from pesquisa import ler_com_limite as ler
    agora, saida = agora or int(time.time() * 1000), os.path.join(AQUI, "docs", ARQ)
    try:
        with open(saida, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = dict(inicio=agora, atualizado=agora, decidiu=0, fixa=dict(fator=1.0, taxa=None), livro=[], termometro=[], seguro={},
                 estado={n: dict(caixa=CAPITAL, pos=[], ops=[], ajustes=[], topo=CAPITAL, queda=0.0, curva=[]) for n in F.REGRAS})
    mercado = Mercado(ler, agora)
    contas = {n: dict(c, pos=[voltar(p) for p in c["pos"]]) for n, c in d["estado"].items()}
    livro = d["livro"]
    # a renda fixa anda junto, dia a dia
    if d["fixa"]["taxa"] is None:
        d["fixa"]["taxa"] = fixa(None, agora)
    if d["fixa"]["taxa"] is not None:
        d["fixa"]["fator"] *= 1 + d["fixa"]["taxa"] * (agora - d["atualizado"]) / (365 * DIA)
    for n, c in contas.items():
        for p in list(c["pos"]):
            if not andar(p, mercado, mercado.cotar(p.i), livro, n):
                fechar(c, p, agora, "liquidada")
    b = agora - agora % H8
    chegou = any(t == b for t, _ in mercado.taxas("BTC", b - SEMANA))                 # a taxa das 0h, 8h ou 16h já foi publicada
    if b > d["decidiu"] and (chegou or agora - b >= ESPERA):
        guarda = {}

        def medias(m):
            if m not in guarda:
                guarda[m] = mercado.media(m, b)
            return guarda[m]
        for n, c in contas.items():
            try:
                decidir(n, c, mercado, b, medias)
            except Exception as e:                                                    # uma conta com problema não para as outras
                print("financiamento:", n, str(e)[:150], flush=True)
            c["curva"].append([b if c["curva"] else agora, round(total(c), 4), round(CAPITAL * d["fixa"]["fator"], 4)])
        for m in GRANDES:
            medias(m)
        d["termometro"] = [dict(moeda=m, media=round(x, 4)) for m, x in sorted(guarda.items(), key=lambda z: -z[1])][:12] + [dict(moeda=m, media=round(guarda[m], 4)) for m in GRANDES if m not in sorted(guarda, key=lambda z: -guarda[z])[:12]]
        d["fixa"]["taxa"], d["seguro"], d["decidiu"] = fixa(d["fixa"]["taxa"], agora), seguro(ler) or d["seguro"], b
    proxima = {}
    for m in GRANDES:
        try:
            x = ler("/api/v5/public/funding-rate", instId=okx.contrato(m))[0]
            proxima[m] = dict(t=int(x["fundingTime"]), taxa=float(x["fundingRate"]))
        except Exception as e:
            print("financiamento: sem a próxima taxa de", m, str(e)[:80], flush=True)
    mostra = {}
    for n, c in contas.items():
        t = total(c)
        c["topo"] = max(c["topo"], t)
        c["queda"] = max(c["queda"], 1 - t / c["topo"])
        mostra[n] = dict(nome=F.REGRAS[n]["nome"], total=round(t, 4), caixa=round(c["caixa"], 2), recebido=round(sum(p.recebido for p in c["pos"]) + sum(o["recebido"] for o in c["ops"]), 4),
                         custos=round(sum(p.custos for p in c["pos"]) + sum(o["custos"] for o in c["ops"]), 4), queda=round(c["queda"], 5), pos=[mostrar(p) for p in c["pos"]], fechadas=len(c["ops"]),
                         liquidadas=sum(o["motivo"] == "liquidada" for o in c["ops"]), ultimas=c["ops"][-8:][::-1])
    estado = {n: dict(c, pos=[guardar(p) for p in c["pos"]], ajustes=c["ajustes"][-20:]) for n, c in contas.items()}
    d.update(atualizado=agora, vale=VALE, revisao=d["inicio"] + REVISAO, capital=CAPITAL, contas=mostra, estado=estado, livro=livro[-90:], proxima=proxima, renda_fixa=round(CAPITAL * d["fixa"]["fator"], 4), decide=b + H8)
    with open(saida, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    print("Financiamento:", {n: (c["total"], [p["moeda"] for p in c["pos"]]) for n, c in mostra.items()}, "| renda fixa", d["renda_fixa"], "| taxa ao ano", d["termometro"][:5], "| decidiu" if d["decidiu"] == b else "| esperando a taxa", flush=True)
    return d


if __name__ == "__main__":
    rodada()
