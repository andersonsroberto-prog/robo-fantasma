"""Robô do ouro: um só, ao vivo, em conta fantasma. Pedido do Anderson em 30/12/2026.

Regra congelada antes da primeira rodada, igual à de repique_limite.py, só do lado da compra:
  1. diário e 4 horas em alta (MA7 > MA14 > MA28, com o diário fechado acima da MA28)
  2. o último candle de 1 hora fechou acima da MA28, e a MA28 está subindo
  3. ordem de compra limite na MA28, que muda de hora em hora
  4. stop de 1,5 ATR (14) do gráfico de 4 horas, alvo em 2 vezes o risco, no máximo 7 dias
  Risco de 1% de US$ 1.000 fictícios, custos da Pepperstone e o preço do contrato XAU-USDT da OKX.
Não está aprovada: o tamanho do stop foi escolhido olhando o passado. O preço que ainda vai acontecer é o teste limpo.

Ao lado roda o "sem esperar": mesma tendência, mesmo stop, alvo e custos, mas compra na hora, sem esperar o recuo.
É a comparação que falta: contra horas da mesma tendência, a espera ainda não provou que acrescenta.
"""
import os
import time

import okx
import orbita as O
import pesquisa_nova as N
import repique as R
import repique_limite as L
from motor import DIA

H1 = R.H1
MOEDA, ID, LARGURA, CUSTO = "XAU", "OURO", 1.5, L.CUSTOS["Pepperstone"]
AQUECE = 45 * DIA


def tendencia(s):
    """(diário, 4 horas, ATR) já conhecidos na abertura do próximo candle."""
    prox, out = s[-1][0] + H1, []
    for d in (R.lado_maior(s, 24, True), R.lado_maior(s, 4, False), L.atr4(s)):
        k = [t for t in d if t <= prox]
        out.append(d[max(k)] if k else None)
    return out


def fim_falso(s):
    """Um candle parado no fim: o que só sair nele ainda está aberto. Assim o último candle de verdade conta inteiro."""
    p = s[-1][4]
    return s + [[s[-1][0] + H1, p, p, p, p]]


def separar(ops, s, travar=True):
    """(fechadas, aberta, parado): corta na queda de 20% do topo, como nos outros robôs."""
    fim, saldo, topo, out = s[-1][0] + H1, 0.0, 0.0, []
    for t in ops:
        if t["ate"] >= fim:
            return out, t, False
        out.append(t)
        saldo += t["res"]
        topo = max(topo, saldo)
        if travar and topo - saldo >= O.C.trava_total * (O.C.capital + topo):
            return out, None, True
    return out, None, False


def sem_esperar(s, inicio, custo=CUSTO, largura=LARGURA):
    dia, h4, at = R.lado_maior(s, 24, True), R.lado_maior(s, 4, False), L.atr4(s)
    ops, ld, lh, a, livre = [], 0, 0, None, inicio
    for i in range(1, len(s) - 1):
        abre = s[i][0]
        ld, lh, a = dia.get(abre, ld), h4.get(abre, lh), at.get(abre, a)
        if abre >= livre and ld == lh == 1 and a and (t := L.posicao(s, i, 1, 1, s[i][1], a * largura, custo, limite=False)):
            ops.append(t)
            livre = t["ate"] + H1
    return ops


def saiu(t):
    """Hora em que a saída ficou conhecida: o fim do candle, ou a abertura quando foi por prazo."""
    return t["ate"] + H1 * (t["motivo"] != "prazo")


def resumo(t):
    return dict(lado=1, entrada=O.arred(t["entrada"]), qtd=O.arred(t["qtd"]), desde=t["desde"], stop=O.arred(t["stop"]), alvo=O.arred(t["alvo"]))


def montar(s, inicio):
    """O retrato do robô com os candles fechados até agora. Refaz tudo desde o início, sem guardar estado."""
    f, m = fim_falso(s), R.media([v[4] for v in s], 28)
    fechadas, pos, parado = separar(L.limite(f, inicio, CUSTO, LARGURA, lados=(1,)), s)
    dia, h4, atr = tendencia(s)
    preco, ordem, alta = s[-1][4], None, dia == h4 == 1
    if pos:
        dist = pos["risco"] / pos["qtd"]
        pos.update(stop=pos["entrada"] - dist, alvo=pos["entrada"] + 2 * dist)
        # sair agora pagaria o que o candle falso cobrou: taxa, escorregão e financiamento
        estado = "comprado"
    elif parado:
        estado = "oficina"
    elif alta and atr and preco > m[-1] > m[-1 - R.QUEDA]:
        d = atr * LARGURA
        ordem, estado = dict(preco=O.arred(m[-1]), stop=O.arred(m[-1] - d), alvo=O.arred(m[-1] + 2 * d)), "ordem"
    else:
        estado = "aguarda" if alta else "fora"
    outras, solta, _ = separar(sem_esperar(f, inicio), s, travar=False)
    robo = dict(id=ID, moeda=MOEDA, regra=None, estado=estado, fechado=round(sum(t["res"] for t in fechadas), 2), aberto=round(pos["res"], 2) if pos else 0, ops=len(fechadas),
                ganhas=sum(t["res"] > 0 for t in fechadas), custos=round(sum(t["custo"] for t in fechadas), 2), preco=preco, pos=pos and resumo(pos), ordem=ordem,
                ultimas=[dict(lado=1, entrada=O.arred(t["entrada"]), motivo=t["motivo"], res=round(t["res"], 2), ate=saiu(t)) for t in fechadas[-6:]])
    eventos = []                                               # a hora é a do fim do candle, quando o robô ficou sabendo
    for t in fechadas + ([pos] if pos else []):
        eventos.append(dict(t=t["desde"] + H1, id=ID, tipo="entrou", lado=1, preco=O.arred(t["entrada"])))
        if t is not pos:
            eventos.append(dict(t=saiu(t), id=ID, tipo="saiu", lado=1, motivo=t["motivo"], res=round(t["res"], 2)))
    return dict(inicio=inicio, capital=O.C.capital, fechou=s[-1][0] + H1, taxa=CUSTO[1], financ_dia=N.FINANC_DIA, dia=dia or 0, h4=h4 or 0, robo=robo,
                sem_esperar=dict(total=round(sum(t["res"] for t in outras) + (solta["res"] if solta else 0), 2), ops=len(outras), aberta=bool(solta)),
                velas=[[v[0]] + [O.arred(x) for x in v[1:5]] + [O.arred(k)] for v, k in zip(s[-36:], m[-36:])]), eventos


def ao_vivo(ler=okx.ler, agora=None):
    agora = agora or int(time.time() * 1000)
    arq = os.path.join(O.AQUI, "inicio_ouro.txt")
    if os.path.exists(arq):
        inicio = int(open(arq).read())
    else:
        inicio = agora - agora % H1 + H1                      # começa no próximo candle inteiro
    s = okx.candles(MOEDA, inicio - inicio % DIA - AQUECE, None, ler, "1H")
    faltam = sum((b[0] - a[0]) // H1 - 1 for a, b in zip(s, s[1:]))
    if len(s) < 40 * 24 or faltam > 48:
        raise RuntimeError(f"ouro: histórico incompleto, {len(s)} candles e {faltam} faltando")
    if not os.path.exists(arq):                               # só grava o início se os preços vieram
        open(arq, "w").write(str(inicio))
    return montar(s, inicio)
