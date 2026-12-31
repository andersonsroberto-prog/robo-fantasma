"""Price action: 12 entradas dos livros e da web, escritas como regra exata. Escrito em 30/12/2026, antes de ver qualquer resultado.

Pedido do Anderson: procurar documentação de price action, implementar e testar. De onde veio cada definição:
  pino, engolfo, estrela   candles clássicos, só dentro de uma zona de suporte (compra) ou resistência (venda)
  dentro                   inside bar a favor da tendência: rompimento do candle mãe
  segunda                  High 2 / Low 2 de Al Brooks: segunda tentativa de retomar a tendência, acima da média de 20
  reteste                  rompeu uma zona, voltou para testar e segurou
  armadilha                Turtle Soup (Connors e Raschke, 1995): rompe o extremo de 20 candles, que tem 4 ou mais de idade, e volta
  vazio                    fair value gap: buraco entre 3 candles, volta e segura
  bloco                    order block: último candle contrário antes do rompimento de estrutura
  rompe                    rompimento do extremo de 20 candles com candle forte (Donchian)
  duplo                    fundo duplo e topo duplo, no rompimento da linha do meio
  aperto                   NR7 de Toby Crabel (1990): o candle mais estreito dos últimos 7, a favor da tendência
Estrutura, sem indicador: topos e fundos confirmados com 5 candles de cada lado. Tendência de alta = os dois últimos
topos sobem e os dois últimos fundos sobem. Zona: 3 ou mais topos e fundos juntos, dentro de meia oscilação (ATR de 14).

Uma versão só de cada, igual para as 12: gráficos de 4 horas e de 1 dia (os menores já perderam para a taxa em 28/12),
alvo de 2 vezes o risco (piso do Anderson), stop onde a figura manda, nunca menor que 1 oscilação nem maior que 4,
prazo de 7 dias no 4 horas e de 30 no diário. A posição é seguida de hora em hora, com os custos da Bybit.
São 24 candidatas. Régua, para cada uma:
  1. lucro médio por operação, já com custos, nos dois períodos (2021 a 2024 e 2025). 2026 segue guardado
  2. ganhar da comparação justa: o mesmo ativo, lado, stop, alvo, prazo e custo, na mesma estrutura, em 12 momentos:
     o primeiro candle com a mesma estrutura a partir de 5, 10, 15... 60 candles depois do sinal.
     Certeza de 95% no estudo e 80% em 2025, contando blocos de tempo inteiros
  3. pelo menos 60 operações no estudo e 20 em 2025
  Quem passa em 1, 2 e 3 vira "candidata" e vai para a conta fantasma. Como são 24 tentativas de uma vez, só é
  "aprovada" quem também tiver certeza de 99,8% nos 5 anos juntos (5% dividido por 24).
A comparação só usa momentos depois do sinal: os de antes já embutem o caminho que formou a figura e enganam a conta.
E cada momento é escolhido só com o que já se sabia nele. A primeira versão, conferida em mercado inventado antes de
qualquer preço real, sorteava entre os candles em que a estrutura continuou, o que deixava a comparação pior do que é.
Pergunta 25: entradas do Caçador com alguma destas figuras do 4 horas no mesmo lado, nas últimas 24 horas, rendem mais?
Só informação, sem aprovar: candles clássicos fora de zona, e o ouro com os custos da Pepperstone.
"""
import json
import os
import time

import numpy as np

import repique as R
import repique_limite as L

AQUI = os.path.dirname(os.path.abspath(__file__))
H1, DIA = R.H1, 24 * R.H1
FINANC_DIA = .0003
ALVO, LADO, SOBRA = 2, 5, .1                         # alvo em riscos, candles de cada lado de um topo, folga do stop em oscilações
ESPACOS = range(5, 61, 5)
GRAFICOS = {"4 horas": (4, 7 * 24, 7), "1 dia": (24, 30 * 24, 28)}          # horas do candle, prazo em horas, dias por bloco
NOMES = {"pino": "Pin bar na zona", "engolfo": "Engolfo na zona", "estrela": "Estrela na zona", "dentro": "Inside bar na tendência",
         "segunda": "Segunda entrada (Al Brooks)", "reteste": "Rompeu e retestou", "armadilha": "Rompimento falso", "vazio": "Fair value gap",
         "bloco": "Order block", "rompe": "Rompimento de 20 candles", "duplo": "Fundo ou topo duplo", "aperto": "NR7, candle estreito"}
SOLTOS = {"pino solto": "Pin bar em qualquer lugar", "engolfo solto": "Engolfo em qualquer lugar", "estrela solta": "Estrela em qualquer lugar"}
TENTATIVAS = 2 * len(NOMES)


class Serie:
    """Candles vistos do lado da compra. Para a venda, o gráfico é virado de ponta-cabeça e a mesma regra serve."""

    def __init__(self, c, lado):
        a = np.array([v[:5] for v in c], dtype=float)
        self.t, self.lado, self.n = a[:, 0].astype(np.int64), lado, len(a)
        self.o, self.c = lado * a[:, 1], lado * a[:, 4]
        self.h, self.l = (a[:, 2], a[:, 3]) if lado > 0 else (-a[:, 3], -a[:, 2])


def _media_exp(x, n):
    out, k = np.array(x, dtype=float), 2 / (n + 1)
    for i in range(1, len(out)):
        out[i] = out[i - 1] + k * (x[i] - out[i - 1])
    return out


class Leitura(Serie):
    """O que um leitor de gráfico vê em cada candle, usando só o que já fechou."""

    def __init__(self, c, lado):
        super().__init__(c, lado)
        o, h, l, f, n = self.o, self.h, self.l, self.c, self.n
        antes = np.concatenate([o[:1], f[:-1]])
        tr = np.maximum(h, antes) - np.minimum(l, antes)
        soma = np.cumsum(tr)
        self.a = np.full(n, np.nan)
        self.a[14:] = (soma[14:] - soma[:-14]) / 14
        self.ema = _media_exp(f, 20)
        self.topos = [j for j in range(LADO, n - LADO) if h[j] == h[j - LADO:j + LADO + 1].max() and h[j] > h[j - LADO:j].max()]
        self.fundos = [j for j in range(LADO, n - LADO) if l[j] == l[j - LADO:j + LADO + 1].min() and l[j] < l[j - LADO:j].min()]
        self.estr = np.zeros(n, dtype=int)
        p = q = 0
        for i in range(n):
            while p < len(self.topos) and self.topos[p] + LADO <= i:
                p += 1
            while q < len(self.fundos) and self.fundos[q] + LADO <= i:
                q += 1
            if p > 1 and q > 1:
                x, y = h[self.topos[p - 1]] - h[self.topos[p - 2]], l[self.fundos[q - 1]] - l[self.fundos[q - 2]]
                self.estr[i] = 1 if x > 0 and y > 0 else -1 if x < 0 and y < 0 else 0
        pontos = sorted([(j, h[j]) for j in self.topos] + [(j, l[j]) for j in self.fundos])
        self._pj, self._pv, self._zonas = np.array([x[0] for x in pontos]), np.array([x[1] for x in pontos]), {}

    def zonas(self, i):
        """[(baixo, cima)] com os topos e fundos confirmados até o candle i, dos últimos 200 candles."""
        if i not in self._zonas:
            a, out = self.a[i], []
            if len(self._pj) and a == a:
                de, ate = np.searchsorted(self._pj, i - 200), np.searchsorted(self._pj, i - LADO, side="right")
                v, k = np.sort(self._pv[de:ate]), 0
                while k < len(v):
                    m = int(np.searchsorted(v, v[k] + .5 * a, side="right"))
                    if m - k >= 3:
                        out.append((v[k] - SOBRA * a, v[m - 1] + SOBRA * a))
                        k = m
                    else:
                        k += 1
            self._zonas[i] = out
        return self._zonas[i]

    def na_zona(self, i, minimo):
        """O preço furou para dentro de uma zona por cima, sem atravessar, e fechou acima do meio dela."""
        return any(b - .5 * self.a[i] <= minimo <= c and self.c[i] > (b + c) / 2 for b, c in self.zonas(i))


def figuras(g):
    """{nome: [(candle em que se sabe, preço da ordem de compra ou None para mercado, stop, quantos candles a ordem vale)]}"""
    o, h, l, f, a, n = g.o, g.h, g.l, g.c, g.a, g.n
    out = {k: [] for k in list(NOMES) + list(SOLTOS)}
    corpo, faixa = np.abs(f - o), h - l
    subindo = f > o
    m20 = np.full(n, np.inf)
    n20 = np.full(n, -np.inf)
    for i in range(20, n):
        m20[i], n20[i] = h[i - 20:i].max(), l[i - 20:i].min()
    esperas = dict(reteste=[], vazio=[], bloco=[])                    # (até quando, teto, chão, stop)
    estado, topo, ult_topo, pt, pf = 9, 0, None, 0, 0
    duplos = []
    for i in range(30, n):
        A = a[i]
        # --- candles clássicos
        achou = []
        if faixa[i] >= .75 * A and min(o[i], f[i]) - l[i] >= faixa[i] * 2 / 3:
            achou.append(("pino", l[i]))
        if subindo[i] and not subindo[i - 1] and corpo[i] >= .5 * A and corpo[i] > corpo[i - 1] and f[i] > o[i - 1] and o[i] <= f[i - 1] + .05 * A:
            achou.append(("engolfo", min(l[i], l[i - 1])))
        if o[i - 2] - f[i - 2] >= .75 * A and corpo[i - 1] <= .3 * corpo[i - 2] and subindo[i] and f[i] > (o[i - 2] + f[i - 2]) / 2:
            achou.append(("estrela", l[i - 2:i + 1].min()))
        for nome, baixo in achou:
            x = (i, None, baixo - SOBRA * A, 0)
            out["estrela solta" if nome == "estrela" else nome + " solto"].append(x)
            if g.na_zona(i, baixo):
                out[nome].append(x)
        # --- inside bar e NR7, a favor da estrutura
        if g.estr[i] == 1:
            if h[i] <= h[i - 1] and l[i] >= l[i - 1] and faixa[i - 1] >= .75 * A:
                out["dentro"].append((i, h[i - 1], l[i - 1], 3))
            if faixa[i] < faixa[i - 6:i].min():
                out["aperto"].append((i, h[i], l[i], 3))
        # --- segunda entrada de Al Brooks
        if h[i] >= h[i - 19:i + 1].max():
            estado, topo = 0, i
        elif estado == 0 and h[i] < h[i - 1]:
            estado = 1
        elif estado == 1 and h[i] > h[i - 1]:
            estado = 2
        elif estado == 2 and h[i] < h[i - 1]:
            estado = 3
        elif estado == 3 and h[i] > h[i - 1]:
            estado = 9
        if estado == 3 and g.ema[i] > g.ema[i - 5] and f[i] > g.ema[i]:
            out["segunda"].append((i, h[i], l[topo:i + 1].min() - SOBRA * A, 1))
        # --- rompimento falso e rompimento de verdade
        if l[i] < n20[i] < f[i] and i - (i - 20 + int(np.argmin(l[i - 20:i]))) >= 4:
            out["armadilha"].append((i, None, l[i] - SOBRA * A, 0))
        if f[i] > m20[i] and subindo[i] and corpo[i] >= .6 * faixa[i] and faixa[i] >= A:
            out["rompe"].append((i, None, l[i] - SOBRA * A, 0))
        # --- o que espera a volta do preço
        for nome, fila in esperas.items():
            fica, sinal = [], None
            for ate, teto, chao, stop, saiu in fila:
                if f[i] < chao or i > ate:
                    continue
                if not saiu:
                    saiu = l[i] > teto
                elif l[i] <= teto and subindo[i] and f[i] > (teto if nome == "reteste" else (teto + chao) / 2):
                    sinal = max(sinal, stop) if sinal is not None else stop
                    continue
                fica.append((ate, teto, chao, stop, saiu))
            esperas[nome] = fica
            if sinal is not None:
                out[nome].append((i, None, sinal - SOBRA * A, 0))
        if f[i] > f[i - 1]:
            for b, c in g.zonas(i - 1):
                if f[i - 1] <= c < f[i]:
                    esperas["reteste"].append((i + 10, c, (b + c) / 2, b, True))
        if l[i] - h[i - 2] >= .25 * A and subindo[i - 1] and corpo[i - 1] >= .6 * faixa[i - 1] and g.estr[i] == 1:
            esperas["vazio"].append((i + 20, l[i], h[i - 2], l[i - 2], True))
        while pt < len(g.topos) and g.topos[pt] + LADO < i:
            ult_topo, pt = h[g.topos[pt]], pt + 1
        if ult_topo is not None and f[i - 1] <= ult_topo < f[i] and corpo[i - 2:i + 1].max() >= A:
            j = next((j for j in range(i - 1, i - 11, -1) if not subindo[j]), None)
            if j is not None:
                esperas["bloco"].append((i + 30, h[j], l[j], l[j], l[i] > h[j]))
        # --- fundo duplo
        while pf < len(g.fundos) and g.fundos[pf] + LADO <= i:
            q = g.fundos[pf]
            for p in reversed(g.fundos[max(0, pf - 8):pf]):
                if 10 <= q - p <= 60 and abs(l[p] - l[q]) <= .5 * A:
                    meio, piso = h[p:q + 1].max(), min(l[p], l[q])
                    if meio - max(l[p], l[q]) >= 2 * A and l[p:q + 1].min() >= piso:
                        duplos.append((q + 30, meio, piso))
                        break
            pf += 1
        fica = []
        for ate, meio, piso in duplos:
            if i > ate or f[i] < piso:
                continue
            if f[i - 1] <= meio < f[i]:
                out["duplo"].append((i, None, (meio + piso) / 2, 0))
                continue
            fica.append((ate, meio, piso))
        duplos = fica
    return {k: _unicos(v) for k, v in out.items()}


def _unicos(v):
    d = {}
    for x in v:
        d.setdefault(x[0], x)
    return [d[k] for k in sorted(d)]


def levar(p, i, e, dist, prazo, custo, rompendo=False):
    """Compra em `e` no candle de 1 hora i; ordem de rompimento escorrega como um stop. Devolve (resultado em riscos, já com custos, candle da saída). Na dúvida, foi stop."""
    tl, tm, es, em = custo
    e += abs(e) * (es if rompendo else em)
    stop, alvo, fim = e - dist, e + ALVO * dist, i + prazo
    s, b = p.l[i:fim] <= stop, p.h[i:fim] >= alvo
    ks, kb = int(s.argmax()) if s.any() else prazo, int(b.argmax()) if b.any() else prazo
    if ks <= kb and ks < prazo:
        j = i + ks
        sai = min(p.o[j], stop) if ks else stop
        sai, taxa = sai - abs(sai) * es, tm
    elif kb < prazo:
        j, sai, taxa = i + kb, alvo, tl
    else:
        j, sai, taxa = fim, p.o[fim] - abs(p.o[fim]) * em, tm
    gasto = abs(e) * tm + abs(sai) * taxa + (abs(e) * FINANC_DIA * (j - i) / 24 if any(custo) else 0)
    return (sai - e - gasto) / dist, j


def entrar(p, i, ordem, stop, horas):
    """(candle da entrada, preço) ou None. Ordem de rompimento morre se o preço passar antes pelo stop."""
    if ordem is None:
        return i, p.o[i]
    for j in range(i, min(i + horas, p.n)):
        if p.h[j] >= ordem:
            return j, max(ordem, p.o[j])
        if p.l[j] <= stop:
            return None
    return None


def operar(s, custo, quais=None):
    """Todas as operações de um ativo, uma de cada vez por regra e gráfico, com a comparação justa ao lado."""
    ops = []
    for graf, (horas, prazo, _) in GRAFICOS.items():
        c = R.juntar(s, horas)
        if len(c) < 60:
            continue
        for lado in (1, -1):
            p, v = Serie(s, lado), Leitura(c, lado)
            onde = np.searchsorted(p.t, v.t + horas * H1)
            igual = {}                                                 # {estrutura: próximo candle, a partir de cada um, com ela}
            for e in (-1, 0, 1):
                z = np.where(v.estr == e, np.arange(v.n), v.n)
                igual[e] = np.minimum.accumulate(z[::-1])[::-1]
            for nome, fs in figuras(v).items():
                if quais and nome not in quais:
                    continue
                livre = 0
                for i, ordem, stop, vale in fs:
                    k, A = int(onde[i]), v.a[i]
                    if k < livre or k >= p.n or p.t[k] != v.t[i] + horas * H1 or not (x := entrar(p, k, ordem, stop, vale * horas)):
                        continue
                    j, e = x
                    dist = max(e - stop, A)
                    if dist > 4 * A or j + prazo >= p.n:
                        continue
                    r, sai = levar(p, j, e, dist, prazo, custo, ordem is not None)
                    livre = sai + 1
                    u = [int(igual[v.estr[i]][i + m]) if i + m < v.n else v.n for m in ESPACOS]
                    serve = all(z < v.n and onde[z] + prazo < p.n for z in u)
                    y = [levar(p, int(onde[z]), p.o[onde[z]], dist / A * v.a[z], prazo, custo)[0] for z in u] if serve else []
                    ops.append(dict(regra=nome, graf=graf, lado=lado, t=int(p.t[j]), sinal=int(v.t[i] + horas * H1), ate=int(p.t[sai]), e=float(lado * e), dist=float(dist), r=float(r),
                                    par=float(np.mean(y)) if y else None))
    return ops


def certeza(ops, dias, g, vezes=20000):
    """Chance de a vantagem sobre a comparação não ser sorte, trocando o sinal de blocos inteiros de tempo."""
    x = [(t["t"] // (dias * DIA), t["r"] - t["par"]) for t in ops if t["par"] is not None]
    if len(x) < 10:
        return None
    b = {}
    for k, d in x:
        b[k] = b.get(k, 0) + d
    w = np.array(list(b.values()))
    s = (g.integers(0, 2, (vezes, len(w))) * 2 - 1) @ w
    return float((s < w.sum()).mean() + (s == w.sum()).mean() / 2)


def linha(ops, dias=7, g=None):
    if not ops:
        return dict(n=0)
    r, d = np.array([t["r"] for t in ops]), [t["r"] - t["par"] for t in ops if t["par"] is not None]
    out = dict(n=len(ops), acerto=round(float((r > 0).mean()), 3), media=round(float(r.mean()), 3), soma=round(float(r.sum()), 1), vantagem=round(float(np.mean(d)), 3) if d else None)
    if g is not None:
        c = certeza(ops, dias, g)
        out["certeza"] = None if c is None else round(c, 4)
    return out


def julgar(ops, periodos):
    """{(regra, gráfico): números e veredito}"""
    out = {}
    for graf, (_, _, dias) in GRAFICOS.items():
        for nome in list(NOMES) + list(SOLTOS):
            g = np.random.default_rng(7)
            x = [t for t in ops if t["regra"] == nome and t["graf"] == graf]
            z = {n: linha([t for t in x if a <= t["t"] < b], dias, g) for n, a, b in periodos}
            z["juntos"] = linha([t for t in x if periodos[0][1] <= t["t"] < periodos[-1][2]], dias, g)
            e, c = z[periodos[0][0]], z[periodos[1][0]]
            ok = e["n"] >= 60 and c["n"] >= 20 and e["media"] > 0 and c["media"] > 0 and (e["certeza"] or 0) >= .95 and (c["certeza"] or 0) >= .80
            z["veredito"] = "informação" if nome in SOLTOS else "aprovada" if ok and z["juntos"]["certeza"] >= 1 - .05 / TENTATIVAS else "candidata" if ok else "reprovada"
            for l, r in ((1, "compras"), (-1, "vendas")):
                z[r] = linha([t for t in x if t["lado"] == l and periodos[0][1] <= t["t"] < periodos[-1][2]])
            out[f"{nome}|{graf}"] = z
    return out


def figuras_no_tempo(s, horas=4):
    """{lado: [(quando se soube, nome)]}, para a pergunta do Caçador e para o radar."""
    c, out = R.juntar(s, horas), {}
    for lado in (1, -1):
        v = Leitura(c, lado)
        out[lado] = sorted((int(v.t[x[0]] + horas * H1), nome) for nome, fs in figuras(v).items() if nome in NOMES for x in fs)
    return out


def com_cacador(base, periodos):
    import bisect
    import aprendiz as A
    ops, vistas = [t for t in A.do_cacador(base)], {m: figuras_no_tempo(s) for m, s in base.items()}
    for t in ops:
        v, fim = vistas[t["ativo"]][t["lado"]], t["sinal"] + H1
        t["quantas"] = len({nome for _, nome in v[bisect.bisect_right(v, (fim - DIA, "~")):bisect.bisect_right(v, (fim, "~"))]})
    g, r = np.random.default_rng(1), {}
    f = lambda z: dict(n=len(z), acerto=round(float(np.mean([t["r"] > 0 for t in z])), 3), media=round(float(np.mean([t["r"] for t in z])), 3)) if z else dict(n=0)
    for nome, a, b in periodos:
        x = [t for t in ops if a <= t["desde"] < b]
        c = A.confere(x, lambda t: t["quantas"] >= 1, g)
        r[nome] = dict(certeza=None if c is None else round(c, 3), com=f([t for t in x if t["quantas"] >= 1]), sem=f([t for t in x if not t["quantas"]]))
    e, c = r[periodos[0][0]], r[periodos[1][0]]
    r["passou"] = (e["certeza"] or 0) >= .95 and (c["certeza"] or 0) >= .80 and e["com"].get("media", -1) > 0 and c["com"].get("media", -1) > 0
    return r


def exemplo(s, ops, nome, graf, antes=34, depois=26):
    """O caso mais recente de uma regra, com os candles em volta, para desenhar."""
    x = [t for t in ops if t["regra"] == nome and t["graf"] == graf]
    if not x:
        return None
    t, horas = x[-1], GRAFICOS[graf][0]
    c = R.juntar(s, horas)
    k = next(i for i, v in enumerate(c) if v[0] + horas * H1 == t["sinal"])
    de = max(0, k - antes)
    return dict(candles=[[v[0]] + [float(f"{y:.6g}") for y in v[1:5]] for v in c[de:k + depois]], sinal=k - de, lado=t["lado"], entrada=t["e"], stop=t["e"] - t["lado"] * t["dist"],
                alvo=t["e"] + t["lado"] * ALVO * t["dist"], r=round(t["r"], 2), ate=t["ate"], ativo=t.get("ativo"))


FAMILIAS = {"Rompimento": ["rompe", "reteste", "duplo"], "Continuação": ["dentro", "segunda", "aperto", "vazio", "bloco"], "Reversão": ["pino", "engolfo", "estrela", "armadilha"]}


def familias():
    """As 24 juntas em três famílias, ano a ano. Agrupado depois de ver o resultado: é pista, não é prova."""
    pasta = os.path.join(AQUI, "docs")
    with open(os.path.join(pasta, "priceaction_passado.json")) as f:
        d = json.load(f)
    ops = [dict(regra=d["regras"][o[0]].split("|")[0], t=o[3] * H1, r=o[5], par=o[6]) for o in d["ops"]]
    ano, out = lambda t: time.gmtime(t["t"] / 1000).tm_year, {}
    for nome, ns in FAMILIAS.items():
        x = [t for t in ops if t["regra"] in ns]
        out[nome] = dict(linha(x, 28, np.random.default_rng(1)), figuras=ns, anos={a: linha([t for t in x if ano(t) == a]) for a in range(2021, 2026)})
        print(nome, json.dumps(out[nome], ensure_ascii=False))
    arq = os.path.join(pasta, "priceaction_teste.json")
    with open(arq, encoding="utf-8") as f:
        r = json.load(f)
    r["familias"] = out
    with open(arq, "w", encoding="utf-8") as f:
        json.dump(r, f, ensure_ascii=False)


def principal():
    from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
    import okx
    from cacador_teste import MAIS
    from pesquisa import ler_com_limite
    from rodada import ms
    t0, ate, moedas = time.time(), ms("2026-01-01"), okx.MOEDAS + MAIS
    pr = [("estudo", ms("2021-01-01"), ms("2025-01-01")), ("conferencia", ms("2025-01-01"), ate)]
    ouro = okx.candles("XAUT-USDT", ms("2022-01-01"), ms("2026-12-30"), ler_com_limite, "1H", 0)
    with ThreadPoolExecutor(6) as ex:
        base = dict(zip(moedas, ex.map(lambda m: okx.candles(m, ms("2020-11-01"), ate, ler_com_limite, "1H", 0, True), moedas)))
    base = {m: s for m, s in base.items() if len(s) > 24 * 200}
    print({m: len(s) for m, s in base.items()}, f"{(time.time() - t0) / 60:.0f} min", flush=True)
    with ProcessPoolExecutor() as ex:
        partes = list(ex.map(operar, base.values(), [L.CUSTOS["Cripto, Bybit"]] * len(base)))
    ops = [dict(t, ativo=m) for m, x in zip(base, partes) for t in x if t["t"] >= pr[0][1]]
    r = julgar(ops, pr)
    print(len(ops), "operações;", TENTATIVAS, "candidatas", flush=True)
    for k, z in sorted(r.items(), key=lambda x: -x[1]["juntos"].get("media", -9)):
        print(f"{k:28}{z['veredito']:12}", "estudo", z["estudo"], "| 2025", z["conferencia"], "| 5 anos", z["juntos"], flush=True)
        print(f"{'':40}compras", z["compras"], "| vendas", z["vendas"], flush=True)
    cac = com_cacador(base, pr)
    print("CAÇADOR com figura nas últimas 24 h:", json.dumps(cac), flush=True)
    au = [dict(t, ativo="Ouro") for t in operar(ouro, L.CUSTOS["Pepperstone"])]
    dados_ouro = {f"{n}|{g}": dict(todas=linha(x), compras=linha([t for t in x if t["lado"] > 0]), vendas=linha([t for t in x if t["lado"] < 0]))
                  for g in GRAFICOS for n in NOMES for x in [[t for t in au if t["regra"] == n and t["graf"] == g]]}
    for k, z in dados_ouro.items():
        print("OURO", f"{k:26}", z, flush=True)
    ex = {f"{n}|{g}": exemplo(base["BTC"], [t for t in ops if t["ativo"] == "BTC"], n, g) for g in GRAFICOS for n in NOMES}
    with open(os.path.join(AQUI, "docs", "priceaction_teste.json"), "w", encoding="utf-8") as f:
        json.dump(dict(feito=int(time.time() * 1000), nomes=dict(NOMES, **SOLTOS), tentativas=TENTATIVAS, operacoes=len(ops), regras=r, cacador=cac, ouro=dados_ouro, ouro_de=ouro[0][0], exemplos=ex), f, ensure_ascii=False)
    chaves, ativos = list(r), list(base)
    with open(os.path.join(AQUI, "docs", "priceaction_passado.json"), "w") as f:
        json.dump(dict(regras=chaves, ativos=ativos, colunas=["regra", "ativo", "lado", "entrada_h", "saida_h", "r", "par"],
                       ops=[[chaves.index(f"{t['regra']}|{t['graf']}"), ativos.index(t["ativo"]), t["lado"], t["t"] // H1, t["ate"] // H1, round(t["r"], 3), None if t["par"] is None else round(t["par"], 3)] for t in ops]), f, separators=(",", ":"))


if __name__ == "__main__":
    import sys
    familias() if sys.argv[1:] == ["familias"] else principal()
