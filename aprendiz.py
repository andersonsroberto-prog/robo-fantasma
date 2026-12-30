"""Crítico e Evolutor: aprender com as operações fechadas sem confundir azar com erro.

Ideia do post de Matheus Hunoff que o Anderson mandou em 30/12/2026 (Scout, Trader, Risk, Critic, Evolver, Validator).
Escrito antes de ver qualquer resultado. O que mudou em relação ao post:
  - o post revisa e troca a estratégia no backtest, que é o mesmo passado de onde saiu a ideia. Aqui a mudança só vale
    se continuar melhor em operações que ainda não tinham acontecido quando ela foi proposta
  - as perguntas são 17, escritas aqui e que não mudam. Cada uma pode virar "só entrar quando sim" ou "só quando não"
  - a certeza já desconta que foram 17 perguntas ao mesmo tempo, e conta semanas inteiras: numa semana de queda, todas
    as moedas perdem juntas, e isso é um azar só, não vinte

Crítico    a cada 90 dias olha as operações fechadas e mede, para cada pergunta, se quem responde sim rende diferente
           de quem responde não. Precisa de 30 operações e de 8 semanas.
Evolutor   se a melhor pista tiver 95% de certeza, propõe uma mudança. Uma por vez.
Desafiante a mudança roda ao lado, sem mexer na regra atual. Com 30 operações novas (10 de cada lado): 80% de certeza,
           é aceita; 20% ou menos, ou um ano sem decidir, é descartada e fica um ano sem poder voltar.
Rebaixar   mudança aceita que passa a atrapalhar (20% ou menos em 30 operações novas) sai.
Anderson   ao vivo, nada entra sem a aprovação dele. No teste do passado, a aprovação é sempre sim.

Teste: todas as entradas do Caçador em 20 criptos, de 2021 a 2025 (2026 guardado), na ordem em que aconteceram.
Três traders: regra fixa; "do post" (a cada revisão empilha a mudança que mais melhora o backtest); e o nosso.
Aprender ajuda se as entradas que o trader aceitou renderam mais que as que ele recusou, com 95% de certeza.
Dá lucro se a média das aceitas, já com taxas, ficou acima de zero.
"""
import json
import os
import sys
import time

import numpy as np

import cacador as C
from motor import DIA

H1 = C.H1
AQUI = os.path.dirname(os.path.abspath(__file__))
SEMANA = 7 * DIA
REVISA, AQUECE, MINIMO, SEMANAS, LADO_MINIMO = 90 * DIA, 180 * DIA, 30, 8, 10
PROPOE, ACEITA, DESCARTA, ESPERA = .95, .80, .20, 360 * DIA
# (nome, como fica a regra quando exige sim, como fica quando exige não)
PERGUNTAS = [(n, a, b) for n, a, b in [
    ("Diário com força", "só com o diário forte", "só com o diário ainda fraco"),
    ("Lado certo da média de 4 horas", "só do lado certo da média de 4 horas", "só do lado errado da média de 4 horas"),
    ("Não está esticado", "só sem esticar", "só esticado"),
    ("Candle de confirmação forte", "só com candle de confirmação forte", "só com candle de confirmação fraco"),
    ("Volume acima da média", "só com volume acima da média", "só com volume abaixo da média"),
    ("Espaço até o alvo", "só com espaço até o alvo", "só sem espaço até o alvo"),
    ("Custo leve", "só com custo leve", "só com custo pesado"),
    ("Nota 9 ou 10", "só nota 9 ou 10", "só nota até 8"),
    ("Compra", "só compras", "só vendas"),
    ("Sinal das 0 às 8 UTC", "só na sessão da Ásia", "nunca na sessão da Ásia"),
    ("Sinal das 8 às 16 UTC", "só na sessão da Europa", "nunca na sessão da Europa"),
    ("Fim de semana", "só no fim de semana", "nunca no fim de semana"),
    ("Mercado agitado", "só com o mercado agitado", "só com o mercado calmo"),
    ("Bitcoin do mesmo lado", "só com o Bitcoin do mesmo lado", "só com o Bitcoin do outro lado ou parado"),
    ("Última entrada do ativo perdeu", "só depois de perder no ativo", "nunca depois de perder no ativo"),
    ("Bando", "só com 3 ou mais entradas iguais no dia", "nunca com 3 ou mais entradas iguais no dia"),
    ("Stop no topo do repique", "só com stop no topo do repique", "só com stop de 1 oscilação"),
]]
NQ = len(PERGUNTAS)


def responder(ops, btc):
    """Acrescenta q (as 17 respostas, 0 ou 1), só com o que se sabia no sinal. `btc`: {hora em que o candle fechou: lado do diário do Bitcoin}."""
    ops = sorted(ops, key=lambda t: (t["sinal"], t["ativo"]))
    for k, t in enumerate(ops):
        fecha = t["sinal"] + H1
        antes = [o for o in ops[:k] if o["ativo"] == t["ativo"] and not o.get("aberta") and o["ate"] + H1 <= fecha]
        ultima = max(antes, key=lambda o: o["ate"]) if antes else None
        bando = sum(o["lado"] == t["lado"] and t["sinal"] - o["sinal"] < DIA for o in ops[max(0, k - 200):k])
        hora, dia = t["sinal"] // H1 % 24, time.gmtime(t["sinal"] / 1000).tm_wday
        t["q"] = [int(bool(x)) for x in t["pontos"][3:10] + [t["nota"] >= C.PERFEITA, t["lado"] > 0, hora < 8, 8 <= hora < 16, dia >= 5, t["agito"],
                                                            (t["btc"] if t.get("btc") is not None else btc.get(fecha, 0)) == t["lado"], ultima and ultima["r"] < 0, bando >= 2, t["largo"]]]
    return ops


def matriz(ops):
    return (np.array([t["q"] for t in ops], float).reshape(len(ops), NQ), np.array([t["r"] for t in ops], float), np.array([t["desde"] // SEMANA for t in ops], int))


def _somas(Q, r, s):
    """Quanto cada semana puxa cada pergunta para o sim, já sem a média."""
    p = (Q - Q.mean(0)) * (r - r.mean())[:, None]
    _, i = np.unique(s, return_inverse=True)
    out = np.zeros((i.max() + 1, Q.shape[1]))
    np.add.at(out, i, p)
    return out


def criticar(ops, g, vetadas=(), vezes=2000):
    """As pistas, da mais forte para a mais fraca. A certeza desconta todas as perguntas em jogo."""
    if len(ops) < MINIMO:
        return []
    Q, r, s = matriz(ops)
    n = Q.sum(0)
    vale = [k for k in range(NQ) if k not in vetadas and min(n[k], len(ops) - n[k]) >= LADO_MINIMO]
    if not vale or len(np.unique(s)) < SEMANAS:
        return []
    w = _somas(Q[:, vale], r, s)
    dp = np.sqrt((w ** 2).sum(0)) + 1e-12
    t = w.sum(0) / dp
    acaso = np.abs((g.integers(0, 2, (vezes, len(w))) * 2 - 1) @ w / dp).max(1)
    out = [dict(q=k, exige=int(t[j] > 0), sim=round(float(r[Q[:, k] == 1].mean()), 3), nao=round(float(r[Q[:, k] == 0].mean()), 3), n_sim=int(n[k]), n_nao=int(len(ops) - n[k]),
                certeza=round(float((acaso < abs(t[j])).mean()), 3)) for j, k in enumerate(vale)]
    return sorted(out, key=lambda x: -x["certeza"])


def confere(ops, serve, g, vezes=4000):
    """Certeza de que quem a mudança aceita rende mais do que quem ela recusa. None se ainda há pouco dado."""
    if not ops:
        return None
    a = np.array([bool(serve(t)) for t in ops])
    if len(ops) < MINIMO or min(a.sum(), (~a).sum()) < LADO_MINIMO:
        return None
    _, r, s = matriz(ops)
    w = _somas(a[:, None].astype(float), r, s)[:, 0]
    acaso = (g.integers(0, 2, (vezes, len(w))) * 2 - 1) @ w
    return float((acaso < w.sum()).mean() + (acaso == w.sum()).mean() / 2)


def passa(t, filtros):
    return all(t["q"][f["q"]] == f["exige"] for f in filtros)


def frase(f):
    return PERGUNTAS[f["q"]][1 if f["exige"] else 2]


class Evolutor:
    """O ciclo completo. Guarda as mudanças em vigor, o desafiante e o diário."""

    def __init__(self, semente=1):
        self.filtros, self.desafiante, self.castigo, self.diario, self.g = [], None, {}, [], np.random.default_rng(semente)

    def anota(self, quando, o_que, f, certeza):
        self.diario.append(dict(t=int(quando), tipo=o_que, regra=frase(f), certeza=round(certeza, 3) if certeza is not None else None))

    def revisar(self, ops, agora):
        """`ops`: todas as operações fechadas até agora."""
        for f in list(self.filtros):
            outros = [x for x in self.filtros if x is not f]
            c = confere([t for t in ops if t["sinal"] >= f["desde"] and passa(t, outros)], lambda t: passa(t, [f]), self.g)
            if c is not None and c <= DESCARTA:
                self.filtros.remove(f)
                self.castigo[f["q"]] = agora + ESPERA
                self.anota(agora, "saiu", f, c)
        base = [t for t in ops if passa(t, self.filtros)]
        d = self.desafiante
        if d:
            c = confere([t for t in base if t["sinal"] >= d["desde"]], lambda t: passa(t, [d]), self.g)
            if c is not None and c >= ACEITA:
                self.filtros.append(dict(q=d["q"], exige=d["exige"], desde=agora))
                self.anota(agora, "aceita", d, c)
                self.desafiante = None
            elif (c is not None and c <= DESCARTA) or agora - d["desde"] >= ESPERA:
                self.castigo[d["q"]] = agora + ESPERA
                self.anota(agora, "descartada", d, c)
                self.desafiante = None
        if not self.desafiante:
            veto = {f["q"] for f in self.filtros} | {q for q, ate in self.castigo.items() if ate > agora}
            p = criticar([t for t in ops if passa(t, self.filtros)], self.g, veto)
            if p and p[0]["certeza"] >= PROPOE:
                self.desafiante = dict(q=p[0]["q"], exige=p[0]["exige"], desde=agora)
                self.anota(agora, "proposta", self.desafiante, p[0]["certeza"])


class DoPost:
    """V1.0, V1.1, V1.2...: empilha a mudança que mais melhora o backtest, sem conferir no que ainda não aconteceu."""

    def __init__(self, semente=1):
        self.filtros, self.diario = [], []

    def revisar(self, ops, agora):
        x = [t for t in ops if passa(t, self.filtros)]
        if len(x) < MINIMO:
            return
        Q, r, _ = matriz(x)
        tem = {f["q"] for f in self.filtros}
        op = [(float(r[Q[:, k] == e].mean()), k, e) for k in range(NQ) if k not in tem for e in (0, 1) if (Q[:, k] == e).sum() >= MINIMO]
        if op and max(op)[0] > r.mean():
            m, k, e = max(op)
            self.filtros.append(dict(q=k, exige=e, desde=agora))
            self.diario.append(dict(t=int(agora), tipo="aceita", regra=frase(self.filtros[-1]), certeza=None))


def viver(ops, trader):
    """Anda no tempo: decide cada entrada com a regra em vigor e revisa a cada 90 dias. Devolve [(operação, aceitou)] depois do aquecimento."""
    ops = sorted(ops, key=lambda t: t["sinal"])
    ini = ops[0]["sinal"] + AQUECE
    out, prox = [], ini
    for t in ops:
        while t["sinal"] >= prox:
            trader.revisar([o for o in ops if o["ate"] + H1 <= prox], prox)
            prox += REVISA
        if t["sinal"] >= ini:
            out.append((t, passa(t, trader.filtros)))
    return out


def balanco(vida, g):
    sim, nao = [t["r"] for t, a in vida if a], [t["r"] for t, a in vida if not a]
    f = lambda x: dict(n=len(x), acerto=round(float(np.mean([v > 0 for v in x])), 3), media=round(float(np.mean(x)), 3), soma=round(float(sum(x)), 1)) if x else dict(n=0)
    aceitou = {id(t) for t, a in vida if a}
    c = confere([t for t, _ in vida], lambda t: id(t) in aceitou, g)
    return dict(aceitas=f(sim), recusadas=f(nao), certeza=None if c is None else round(c, 3), ajuda=c is not None and c >= .95, lucro=bool(sim) and float(np.mean(sim)) > 0)


def comparar(ops, semente=1):
    g, out = np.random.default_rng(semente), {}
    todas = viver(ops, type("Fixa", (), dict(filtros=[], revisar=lambda *a: None))())
    out["fixa"] = balanco(todas, g)
    for nome, T in (("post", DoPost), ("nosso", Evolutor)):
        tr = T(semente)
        out[nome] = dict(balanco(viver(ops, tr), g), diario=tr.diario, filtros=[frase(f) for f in tr.filtros])
        if nome == "nosso":
            so = lambda f: dict(q=f["q"], exige=f["exige"], regra=frase(f))
            out[nome].update(vigor=[so(f) for f in tr.filtros], prova=so(tr.desafiante) if tr.desafiante else None)
    return out


def do_cacador(base, btc_nome="BTC"):
    """Todas as entradas do Caçador numa base de candles {ativo: série}, prontas para as perguntas."""
    import repique_limite as L
    custo = L.CUSTOS["Cripto, Bybit"]
    ops = [dict(ativo=m, sinal=t["sinal"], desde=t["desde"], ate=t["ate"], lado=t["lado"], nota=t["nota"], pontos=t["pontos"], agito=t["agito"], largo=t["largo"], r=round(t["res"] / t["risco"], 4))
           for m, s in base.items() for t in C.entradas(s, custo)]
    mapa = C.Mapa(base[btc_nome], custo)
    return responder(ops, {v[0] + H1: d for v, d in zip(base[btc_nome], mapa.dia)})


def publicar(ops):
    r = comparar(ops)
    pistas = criticar(ops, np.random.default_rng(1))
    print(len(ops), "entradas, média", round(float(np.mean([t["r"] for t in ops])), 3))
    for k, v in r.items():
        print(k, json.dumps(v, ensure_ascii=False))
    for p in pistas:
        print(f"   {PERGUNTAS[p['q']][0]:34}", {k: p[k] for k in ("sim", "nao", "n_sim", "n_nao", "certeza")})
    with open(os.path.join(AQUI, "docs", "aprendiz_teste.json"), "w", encoding="utf-8") as f:
        json.dump(dict(feito=int(time.time() * 1000), perguntas=[list(p) for p in PERGUNTAS], entradas=len(ops), de=ops[0]["sinal"], traders=r, pistas=pistas), f, ensure_ascii=False)


def passado():
    """As entradas de 2021 a 2025 já respondidas, para refazer a conta sem baixar os preços de novo."""
    with open(os.path.join(AQUI, "docs", "aprendiz_passado.json")) as f:
        d = json.load(f)
    return [dict(zip(d["campos"], x)) for x in d["ops"]]


def principal():
    if "refaz" in sys.argv[1:]:
        return publicar(passado())
    from concurrent.futures import ThreadPoolExecutor
    import okx
    from cacador_teste import MAIS
    from pesquisa import ler_com_limite
    from rodada import ms
    moedas, ate = okx.MOEDAS + MAIS, ms("2026-01-01")
    with ThreadPoolExecutor(6) as ex:
        base = dict(zip(moedas, ex.map(lambda m: okx.candles(m, ms("2020-11-01"), ate, ler_com_limite, "1H", 0, True), moedas)))
    ops = do_cacador({m: s for m, s in base.items() if len(s) > 24 * 200})
    ops = [t for t in ops if t["ate"] + H1 < ate]
    publicar(ops)
    campos = ("ativo", "sinal", "desde", "ate", "lado", "nota", "r", "q")
    json.dump(dict(campos=campos, ops=[[t[c] for c in campos] for t in ops]), open(os.path.join(AQUI, "docs", "aprendiz_passado.json"), "w"), separators=(",", ":"))


if __name__ == "__main__":
    principal()
