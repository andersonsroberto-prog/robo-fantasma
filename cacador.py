"""Caçador: varre muitos ativos, dá uma nota de 0 a 10 para cada entrada e só opera as quase perfeitas.

Pedido do Anderson em 30/12/2026. A nota foi escrita antes de ver qualquer resultado. Vale para vender e para comprar.
Obrigatórios, todos valendo no candle que confirma (o desenho que ele marcou no gráfico):
  1. diário na tendência (MA7, MA14 e MA28 em ordem, preço do lado certo)
  2. 4 horas na mesma tendência
  3. no 1 hora, o preço voltou até a MA28 e foi recusado
Qualidade, 1 ponto cada:
  4. diário com força: MA7 longe da MA28 pelo menos 1 oscilação diária
  5. preço do lado certo da MA28 de 4 horas
  6. não está esticado: até 3 oscilações diárias da MA28 do diário
  7. candle de confirmação forte: corpo de 60% ou mais, tamanho de pelo menos 1 oscilação de 1 hora
  8. volume do candle acima da média das últimas 24 horas
  9. espaço: o fundo (ou topo) de 5 dias está a pelo menos 1,5 vez o risco
  10. custo leve: ida e volta levam no máximo 10% do risco
"Perfeita" é 9 ou 10. Entra a mercado na abertura seguinte. Stop: o topo do repique ou 1 oscilação de 4 horas, o que for maior.
Alvo de 2 vezes o risco, no máximo 7 dias. Risco de 1% da conta.
"""
import repique as R
import repique_limite as L
from motor import DIA

H1 = R.H1
NOMES = ["Diário na tendência", "4 horas na tendência", "Voltou à média e foi recusado", "Diário com força", "Lado certo da média de 4 horas",
         "Não está esticado", "Candle de confirmação forte", "Volume acima da média", "Espaço até o alvo", "Custo leve"]
PERFEITA = 9


def atr(c, n=14):
    a, out, s = [], [None] * len(c), 0.0
    for i, v in enumerate(c):
        f = c[i - 1][4] if i else v[1]
        a.append(max(v[2], f) - min(v[3], f))
        s += a[i] - (a[i - n] if i >= n else 0)
        if i >= n:
            out[i] = s / n
    return out


def maiores(s, h):
    """{hora em que o candle maior fechou: (MA7, MA28, oscilação, fechamento)}"""
    c = R.juntar(s, h)
    f = [v[4] for v in c]
    a, d, o = R.media(f, 7), R.media(f, 28), atr(c)
    return {v[0] + h * H1: (a[i], d[i], o[i], f[i]) for i, v in enumerate(c) if d[i] is not None and o[i]}


def ida_e_volta(custo):
    return 2 * custo[1] + 2 * custo[3]


class Mapa:
    """Tudo o que a nota usa, já calculado para uma série de 1 hora com volume: [ts, o, h, l, c, volume]."""

    def __init__(self, s, custo):
        self.s, self.custo = s, custo
        self.sinais, self.m28 = R.sinais(s)
        self.a1 = atr(s)
        ld, lh, md, mh = R.lado_maior(s, 24, True), R.lado_maior(s, 4, False), maiores(s, 24), maiores(s, 4)
        self.dia, self.h4, self.md, self.mh = [], [], [], []
        a = b = 0
        c = d = None
        for v in s:
            t = v[0] + H1
            a, b, c, d = ld.get(t, a), lh.get(t, b), md.get(t, c), mh.get(t, d)
            self.dia.append(a), self.h4.append(b), self.md.append(c), self.mh.append(d)

    def risco(self, i, x, topo):
        return max(x * (self.s[i][4] - topo) if topo else 0, self.mh[i][2])

    def agitado(self, i, janela=28 * 24):
        """1 se a oscilação de 4 horas, em relação ao preço, está acima da média dos últimos 28 dias. Não entra na nota: é pergunta do Crítico."""
        x = [m[2] / m[3] for m in self.mh[max(0, i - janela + 1):i + 1] if m]
        return int(x[-1] > sum(x) / len(x)) if x else 0

    def pontos(self, i, x, topo=None, recusado=False):
        """As 10 marcas no fechamento do candle i, para o lado x."""
        s, v, md, mh = self.s, self.s[i], self.md[i], self.mh[i]
        if md is None or mh is None or not self.a1[i] or i < 120:
            return None
        dist, p, faixa = self.risco(i, x, topo), v[4], v[2] - v[3]
        ponta = min(k[3] for k in s[i - 119:i + 1]) if x < 0 else max(k[2] for k in s[i - 119:i + 1])
        volume = sum(k[5] for k in s[i - 24:i]) / 24
        return [self.dia[i] == x, self.h4[i] == x, recusado, x * (md[0] - md[1]) >= md[2], x * (p - mh[1]) > 0, x * (p - md[1]) <= 3 * md[2],
                x * (p - v[1]) >= .6 * faixa and faixa >= self.a1[i], v[5] > volume, x * (ponta - p) >= 1.5 * dist, ida_e_volta(self.custo) * p <= .10 * dist]


def entradas(s, custo, minimo=0, custo_nota=None):
    """Toda entrada recusada na média, com a nota, o resultado e o resultado do lado contrário. Sem fila: cada uma conta sozinha."""
    m, out = Mapa(s, custo_nota or custo), []
    for i, x, topo in m.sinais:
        if i + 2 >= len(s) or (p := m.pontos(i, x, topo, True)) is None or not all(p[:3]) or sum(p) < minimo:
            continue
        e, dist = s[i + 1][1], m.risco(i, x, topo)
        t, o = (L.posicao(s, i + 1, y, y, e, dist, custo, limite=False) for y in (x, -x))
        if t and o:
            t.update(oposto=o["res"], nota=sum(p), pontos=[int(k) for k in p], sinal=s[i][0], agito=m.agitado(i), largo=int(dist > m.mh[i][2] * (1 + 1e-9)))
            out.append(t)
    return out


def fila(ops):
    """Uma de cada vez por ativo, como o robô faria."""
    out, livre = [], 0
    for t in ops:
        if t["desde"] >= livre:
            out.append(t)
            livre = t["ate"] + H1
    return out
