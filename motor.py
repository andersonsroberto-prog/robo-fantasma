"""Motor da conta fantasma. Não envia ordem nenhuma: recebe candles e calcula o resultado.

Tudo é recalculado do zero a cada rodada, a partir dos mesmos candles e da mesma
data de início. Por isso não existe arquivo de estado para corromper, e o teste no
passado e a execução ao vivo usam exatamente o mesmo código.

Ordem dentro de cada candle de 4 horas:
  1. entra, na abertura, o que foi decidido no fechamento do candle anterior
  2. confere se o stop foi atingido
  3. move o stop (só a favor)
  4. decide as entradas do próximo candle
"""
import hashlib
import math
from dataclasses import dataclass

H4 = 4 * 3600 * 1000
DIA = 24 * 3600 * 1000


@dataclass(frozen=True)
class Config:
    capital: float = 2500.0          # dólares fictícios de cada robô
    risco: float = 0.005             # 0,5% do capital por operação
    teto_posicao: float = 1.0        # soma das posições: no máximo 1x o capital
    max_mesmo_lado: int = 3          # compras (ou vendas) abertas ao mesmo tempo
    trava_dia: float = 0.02          # perdeu 2% no dia: sem novas entradas até o dia seguinte
    trava_total: float = 0.20        # caiu 20% do topo: para de vez
    taxa: float = 0.0005             # 0,05% por ordem a mercado
    escorregao: float = 0.0002       # na entrada: diferença estimada entre o preço visto e o executado
    escorregao_stop: float = 0.0010  # na saída por stop, que costuma executar pior
    canal: int = 55                  # rompimento dos últimos 55 candles (cerca de 9 dias)
    media: int = 200                 # filtro de tendência (cerca de 33 dias)
    atr: int = 20
    stop_atr: float = 2.5            # distância do stop inicial
    segue_atr: float = 3.0           # distância do stop que acompanha o preço
    alta_bloqueia_venda: float = 0.30  # subiu mais de 30% em 24h: não vende
    custo_max: float = 0.10          # taxa de ida e volta: no máximo 10% da distância do stop
    acasos: int = 1000               # sorteios usados para medir a sorte
    por_dia: int = 6                 # candles por dia: 6 no de 4 horas


def sorteio(texto):
    """Número entre 0 e 1 que depende só do texto: o mesmo sinal dá sempre o mesmo sorteio."""
    return int(hashlib.sha256(texto.encode()).hexdigest()[:13], 16) / 16 ** 13


def indicadores(velas, c):
    """Acrescenta máxima/mínima do canal, média, ATR e variação de 24h. Só olha para trás."""
    n = len(velas)
    fech = [v[4] for v in velas]
    alc = [0.0] * n
    for i, v in enumerate(velas):
        ant = fech[i - 1] if i else v[1]
        alc[i] = max(v[2] - v[3], abs(v[2] - ant), abs(v[3] - ant))
    soma_m = soma_a = 0.0
    saida = []
    for i in range(n):
        soma_m += fech[i] - (fech[i - c.media] if i >= c.media else 0)
        soma_a += alc[i] - (alc[i - c.atr] if i >= c.atr else 0)
        if i < c.media:
            saida.append(None)
            continue
        janela = velas[i - c.canal:i]            # não inclui o candle atual
        saida.append(dict(
            topo=max(v[2] for v in janela), fundo=min(v[3] for v in janela),
            media=soma_m / c.media, atr=soma_a / c.atr,
            var24=fech[i] / fech[i - c.por_dia] - 1))
    return saida


def sinal(v, ind, c):
    """+1 compra, -1 vende, 0 nada. Usa só o candle já fechado."""
    f = v[4]
    if f > ind["topo"] and f > ind["media"]:
        return 1
    if f < ind["fundo"] and f < ind["media"] and ind["var24"] <= c.alta_bloqueia_venda:
        return -1
    return 0


class Conta:
    """Uma conta fantasma com as travas."""

    def __init__(self, nome, c):
        self.nome, self.c = nome, c
        self.caixa = c.capital
        self.topo = c.capital
        self.pos, self.ops, self.curva, self.pend, self.recusas = {}, [], [], {}, {}
        self.dia = None
        self.ini_dia = c.capital
        self.travado_dia = False
        self.parado = False

    def valor(self, preco):
        return self.caixa + sum(p["lado"] * p["qtd"] * (preco.get(m, p["ult"]) - p["entrada"])
                                for m, p in self.pos.items())

    def recusa(self, motivo):
        self.recusas[motivo] = self.recusas.get(motivo, 0) + 1

    def abrir(self, m, lado, abertura, dist, ts, valor):
        c = self.c
        if m in self.pos:
            return self.recusa("já tem posição na moeda")
        if self.parado:
            return self.recusa("trava total")
        if self.travado_dia:
            return self.recusa("trava do dia")
        if sum(p["lado"] == lado for p in self.pos.values()) >= c.max_mesmo_lado:
            return self.recusa("muitas posições do mesmo lado")
        entrada = abertura * (1 + lado * c.escorregao)
        custo = 2 * c.taxa + c.escorregao + c.escorregao_stop
        qtd = valor * c.risco / (dist + entrada * custo)     # o risco já inclui os custos
        usado = sum(p["qtd"] * p["ult"] for p in self.pos.values())
        livre = valor * c.teto_posicao - usado
        if livre <= 0:
            return self.recusa("teto de posição")
        qtd = min(qtd, livre / entrada)
        taxa = qtd * entrada * c.taxa
        self.caixa -= taxa
        self.pos[m] = dict(lado=lado, qtd=qtd, entrada=entrada, stop=entrada - lado * dist,
                           stop0=entrada - lado * dist, ts=ts, melhor=entrada, ult=abertura,
                           taxas=taxa, financ=0.0, risco=qtd * dist)

    def fechar(self, m, preco, ts, motivo):
        p = self.pos.pop(m)
        saida = preco * (1 - p["lado"] * self.c.escorregao_stop)
        taxa = p["qtd"] * saida * self.c.taxa
        bruto = p["lado"] * p["qtd"] * (saida - p["entrada"])
        self.caixa += bruto - taxa
        self.ops.append(dict(moeda=m, lado=p["lado"], abriu=p["ts"], fechou=ts, entrada=p["entrada"],
                             saida=saida, posicao=p["qtd"] * p["entrada"], bruto=bruto,
                             custos=p["taxas"] + taxa + p["financ"],
                             resultado=bruto - taxa - p["taxas"] - p["financ"],
                             risco=p["risco"], motivo=motivo))

    def candle(self, ts, velas, inds, financ):
        """velas/inds: {moeda: candle/indicador} deste horário."""
        c = self.c
        dia = ts // DIA
        aber = {m: v[1] for m, v in velas.items()}
        if dia != self.dia:
            self.dia, self.ini_dia, self.travado_dia = dia, self.valor(aber), False
        valor = self.valor(aber)
        for m, (lado, dist) in sorted(self.pend.items()):
            if m in velas:
                self.abrir(m, lado, velas[m][1], dist, ts, valor)
        self.pend = {}
        for m in list(self.pos):
            if m not in velas:
                continue
            p, v = self.pos[m], velas[m]
            taxa_f = financ.get(m, {}).get(ts)
            if taxa_f is not None:                         # financiamento: comprado paga quando é positivo
                custo = p["lado"] * taxa_f * p["qtd"] * v[1]
                self.caixa -= custo
                p["financ"] += custo
            bateu = v[3] <= p["stop"] if p["lado"] == 1 else v[2] >= p["stop"]
            if bateu:
                # se o preço abriu além do stop, sai no preço pior, não no stop
                px = min(p["stop"], v[1]) if p["lado"] == 1 else max(p["stop"], v[1])
                self.fechar(m, px, ts, "stop" if p["stop"] == p["stop0"] else "stop móvel")
                continue
            p["ult"] = v[4]
            if inds.get(m):
                p["melhor"] = max(p["melhor"], v[4]) if p["lado"] == 1 else min(p["melhor"], v[4])
                novo = p["melhor"] - p["lado"] * c.segue_atr * inds[m]["atr"]
                p["stop"] = max(p["stop"], novo) if p["lado"] == 1 else min(p["stop"], novo)
        valor = self.valor({m: v[4] for m, v in velas.items()})
        self.topo = max(self.topo, valor)
        if valor <= self.ini_dia * (1 - c.trava_dia):
            self.travado_dia = True
        if valor <= self.topo * (1 - c.trava_total):
            self.parado = True
        self.curva.append((ts, round(valor, 2)))


def gemeo(serie, inds, i, lado, dist, c, financ):
    """Resultado de um único sinal, em múltiplos do risco (R), sem travas. None se ainda está aberto."""
    ent = serie[i][1] * (1 + lado * c.escorregao)
    stop = ent - lado * dist
    melhor, pago = ent, 0.0
    for k in range(i, len(serie)):
        v = serie[k]
        pago += lado * (financ.get(v[0]) or 0) * v[1]
        if (v[3] <= stop) if lado == 1 else (v[2] >= stop):
            px = min(stop, v[1]) if lado == 1 else max(stop, v[1])
            sai = px * (1 - lado * c.escorregao_stop)
            return (lado * (sai - ent) - c.taxa * (sai + ent) - pago) / dist
        melhor = max(melhor, v[4]) if lado == 1 else min(melhor, v[4])
        novo = melhor - lado * c.segue_atr * inds[k]["atr"]
        stop = max(stop, novo) if lado == 1 else min(stop, novo)
    return None


def rodar(series, c=Config(), inicio=0, financ=None):
    """series: {moeda: [[ts, abertura, máxima, mínima, fechamento], ...]} só com candles fechados."""
    financ = financ or {}
    inds = {m: indicadores(s, c) for m, s in series.items()}
    pos = {m: {v[0]: i for i, v in enumerate(s)} for m, s in series.items()}
    tempos = sorted({v[0] for s in series.values() for v in s if v[0] >= inicio})
    tend, acaso = Conta("Tendência", c), Conta("Acaso", c)
    pares = []                                            # (resultado comprado, vendido, lado escolhido)
    ocupado = {}
    for ts in tempos:
        agora = {m: pos[m][ts] for m in series if ts in pos[m]}
        velas = {m: series[m][i] for m, i in agora.items()}
        ind = {m: inds[m][i] for m, i in agora.items()}
        for conta in (tend, acaso):
            conta.candle(ts, velas, ind, financ)
        for m, i in agora.items():
            if not ind[m]:
                continue
            lado = sinal(velas[m], ind[m], c)
            dist = c.stop_atr * ind[m]["atr"]
            if not lado or m in tend.pos:
                continue
            if 2 * c.taxa * velas[m][4] > c.custo_max * dist:
                tend.recusa("taxa alta demais para o movimento")
                continue
            tend.pend[m] = (lado, dist)
            # o Acaso entra na mesma moeda, na mesma hora e com o mesmo stop; só o lado é sorteado
            acaso.pend[m] = (1 if sorteio(f"{m}|{ts}") < 0.5 else -1, dist)
            if i + 1 < len(series[m]) and ts >= ocupado.get(m, 0):
                a, b = (gemeo(series[m], inds[m], i + 1, l, dist, c, financ.get(m, {})) for l in (1, -1))
                ocupado[m] = ts + 6 * DIA // c.por_dia     # no máximo um par por moeda a cada 6 candles
                if a is not None and b is not None:
                    pares.append((a, b, lado))
    return dict(tendencia=tend, acaso=acaso, sorte=medir_sorte(pares, c))


def medir_sorte(pares, c):
    """Em quantos sorteios de lado a escolha da Tendência ganha?"""
    if not pares:
        return dict(sinais=0, vence=None, soma_r=0.0)
    nosso = sum(a if l == 1 else b for a, b, l in pares)
    vence = sum(nosso > sum(a if sorteio(f"{s}|{k}") < 0.5 else b for k, (a, b, _) in enumerate(pares))
                for s in range(c.acasos))
    return dict(sinais=len(pares), vence=vence / c.acasos, soma_r=round(nosso, 2))


def resumo(conta):
    ops = conta.ops
    g = [o["resultado"] for o in ops if o["resultado"] > 0]
    p = [o["resultado"] for o in ops if o["resultado"] <= 0]
    topo, queda = -math.inf, 0.0
    for _, v in conta.curva:
        topo = max(topo, v)
        queda = max(queda, 1 - v / topo)
    atual = conta.curva[-1][1] if conta.curva else conta.c.capital
    return dict(nome=conta.nome, valor=atual, resultado=round(atual - conta.c.capital, 2),
                operacoes=len(ops), acerto=len(g) / len(ops) if ops else None,
                ganho_medio=sum(g) / len(g) if g else None, perda_media=sum(p) / len(p) if p else None,
                custos=round(sum(o["custos"] for o in ops) + sum(x["taxas"] + x["financ"] for x in conta.pos.values()), 2),
                maior_queda=queda, travado_dia=conta.travado_dia, parado=conta.parado, recusas=conta.recusas)
