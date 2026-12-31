"""Crítico e Evolutor ao vivo. Leem o que os robôs publicaram; não mandam ordem e não mudam regra nenhuma sozinhos.

Tudo é refeito do início a cada rodada, com as entradas do Caçador que já fecharam. A régua é a de `aprendiz.py`:
revisão a cada 90 dias, uma mudança por vez, e o desafiante precisa provar em operações novas.
Diferença para o teste: mudança que passa na prova fica em "esperando", até o Anderson responder. A resposta fica em
`aprovacoes.json`: {"<código da mudança>": {"resposta": "sim" ou "nao", "t": hora}}. Aprovada, ela vira uma conta fantasma
ao lado das duas do Caçador, que seguem iguais até o fim do teste de 90 dias.
O primeiro desafiante pode vir do teste do passado: o que estava valendo ou em prova no fim de 2025.

Efeito na carteira (desde 31/12/2026, só mostra, não decide): a prova usa todas as notas, mas quem importa é a conta de nota 9 ou 10. Aqui a
carteira é montada duas vezes, com e sem a mudança: perdas que o veto evitou, ganhos que ele custou e quem entrou nas vagas que sobraram.
Revisão que não decide nada fica no diário como "inconclusiva".
"""
import json
import os
import time

import numpy as np

import aprendiz as A
import cacador as C
import carteira as K

H1 = C.H1
FRACO = ["diário fraco", "lado errado da média de 4 horas", "preço esticado", "candle de confirmação fraco", "volume baixo", "pouco espaço até o alvo", "custo pesado"]
MOTIVO = {"stop": "bateu no stop", "alvo": "bateu no alvo", "prazo": "saiu por prazo"}


def ler(nome, padrao=None):
    try:
        with open(os.path.join(A.AQUI, nome), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return padrao


def codigo(f):
    return f"{f['q']}-{f['exige']}-{f['desde']}"


class EvolutorVivo(A.Evolutor):
    """Igual ao do teste, mas a mudança aceita pela prova espera a resposta do Anderson."""

    def __init__(self, aprovacoes, herdado=None):
        super().__init__(1)
        self.respostas, self.esperando, self.desafiante = aprovacoes, [], herdado

    def responder(self, agora):
        for f in list(self.esperando):
            x = self.respostas.get(codigo(f))
            if x and x["t"] <= agora:
                self.esperando.remove(f)
                if x["resposta"] == "sim":
                    self.filtros.append(dict(q=f["q"], exige=f["exige"], desde=x["t"]))
                else:
                    self.castigo[f["q"]] = x["t"] + A.ESPERA
                self.anota(x["t"], "aprovada" if x["resposta"] == "sim" else "recusada", f, None)

    def revisar(self, ops, agora):
        self.responder(agora)
        if self.esperando:                                      # enquanto ele não responde, não aparece outra
            return
        antes, d = {id(f) for f in self.filtros}, self.desafiante
        super().revisar(ops, agora)
        if d and self.desafiante is d:
            self.anota(agora, "inconclusiva", d, None)
        for f in [f for f in self.filtros if id(f) not in antes]:
            self.filtros.remove(f)
            self.esperando.append(f)
            if self.desafiante and self.desafiante["desde"] == agora:       # a proposta seguinte espera a resposta desta
                self.desafiante = None
                self.diario.pop()


def preparar(ops, btc=None):
    """Entradas do Caçador no formato do Crítico. As antigas, de antes de ele existir, não têm todas as respostas e ficam de fora."""
    x = [dict(t, r=round(t["res"] / (abs(t["entrada"] - t["stop"]) * t["qtd"]), 3)) for t in ops if "agito" in t and t.get("btc") is not None]
    return A.responder(x, btc or {})


def autopsia(t):
    falta = [f for f, k in zip(FRACO, t["pontos"][3:10]) if not k]
    return dict(nome=t["nome"], lado=t["lado"], nota=t["nota"], r=t["r"], res=t["res"], ate=t["ate"], motivo=MOTIVO.get(t["motivo"], t["motivo"]), faltou=falta, bitcoin=t["btc"] * t["lado"])


def placar(ops):
    r = [t["r"] for t in ops]
    return dict(n=len(r), acerto=round(sum(v > 0 for v in r) / len(r), 3), media=round(sum(r) / len(r), 3), soma=round(sum(r), 2)) if r else dict(n=0)


def efeito(ops, f, filtros=()):
    """A carteira de nota 9 ou 10 com e sem a mudança `f`, nas operações já fechadas. Tudo em riscos."""
    base = [t for t in ops if t["nota"] >= C.PERFEITA and A.passa(t, filtros)]
    sem, com = (K.escolher(base, s)[0] for s in (lambda t: True, lambda t: A.passa(t, [f])))
    chave = lambda l: {(t["ativo"], t["sinal"]): t for t in l if not t["aberta"]}
    a, b = chave(sem), chave(com)
    saiu, entrou = [a[k]["r"] for k in a if k not in b], [b[k]["r"] for k in b if k not in a]
    s = lambda v: round(sum(v), 2)
    return dict(sem=placar(list(a.values())), com=placar(list(b.values())), mudou=len(saiu) + len(entrou), evitou=dict(n=sum(r <= 0 for r in saiu), soma=s([-r for r in saiu if r <= 0])),
                custou=dict(n=sum(r > 0 for r in saiu), soma=s([r for r in saiu if r > 0])), entrou=dict(n=len(entrou), soma=s(entrou)), saldo=round(s(entrou) - s(saiu), 2))


def descreve(f, novas=None):
    out = dict(codigo=codigo(f), q=f["q"], exige=f["exige"], desde=f["desde"], regra=A.frase(f), herdada=bool(f.get("herdada")))
    if novas is not None:
        out.update(aceitas=placar([t for t in novas if A.passa(t, [f])]), recusadas=placar([t for t in novas if not A.passa(t, [f])]))
    return out


def herdar(teste, inicio):
    """O que o Evolutor do teste deixou no fim de 2025: a mudança em vigor mais antiga ou, sem nenhuma, a que estava em prova."""
    x = (teste or {}).get("traders", {}).get("nosso", {})
    f = (x.get("vigor") or []) + ([x["prova"]] if x.get("prova") else [])
    return dict(q=f[0]["q"], exige=f[0]["exige"], desde=inicio, herdada=True) if f else None


def no_passado(f):
    """O mesmo efeito, medido nas entradas de 2021 a 2025 em 20 criptos."""
    try:
        ops = [dict(t, aberta=False, ate=t["ate"] + H1) for t in A.passado() if t["desde"] >= 1609459200000]
    except (OSError, ValueError):
        return None
    return efeito(ops, f)


def montar(cac, inicio, agora, aprovacoes, teste, livro):
    ops = preparar(cac["ops"])
    fechadas = [t for t in ops if not t["aberta"]]
    e, prox = EvolutorVivo(aprovacoes, herdar(teste, inicio)), inicio + A.REVISA
    while prox <= agora:
        e.revisar([t for t in fechadas if t["ate"] + H1 <= prox], prox)
        prox += A.REVISA
    e.responder(agora)
    d = e.desafiante
    novas = [t for t in fechadas if d and t["sinal"] >= d["desde"] and A.passa(t, e.filtros)]
    return dict(inicio=inicio, atualizado=agora, revisao=prox, minimo=A.MINIMO, lado_minimo=A.LADO_MINIMO, semanas=A.SEMANAS, versao=f"1.{len(e.filtros)}",
                fechadas=placar(fechadas), abertas=len(ops) - len(fechadas), semanas_vistas=len({t["desde"] // A.SEMANA for t in fechadas}),
                pistas=[dict(p, nome=A.PERGUNTAS[p["q"]][0]) for p in A.criticar(fechadas, np.random.default_rng(1))[:6]],
                autopsias=[autopsia(t) for t in sorted(fechadas, key=lambda t: -t["ate"])[:12]],
                vigor=[descreve(f, [t for t in fechadas if t["sinal"] >= f["desde"]]) for f in e.filtros], esperando=[descreve(f) for f in e.esperando],
                desafiante=dict(descreve(d, novas), efeito=efeito([t for t in ops if t["sinal"] >= d["desde"]], d, e.filtros), passado=no_passado(d)) if d else None, diario=e.diario[-20:], livro=livro)


def anotar(livro, orb):
    """Livro das operações fechadas dos outros robôs. A estação só publica os últimos eventos, então aqui eles se acumulam."""
    tem = {(x["id"], x["t"]) for x in livro}
    novas = [dict(t=v["t"], id=v["id"], lado=v["lado"], motivo=MOTIVO.get(v.get("motivo"), v.get("motivo")), res=v["res"]) for v in (orb or {}).get("eventos", []) if v["tipo"] == "saiu" and (v["id"], v["t"]) not in tem]
    return sorted(livro + novas, key=lambda x: x["t"])[-300:]


def rodada(agora=None):
    agora = agora or int(time.time() * 1000)
    cac = ler("docs/cacador.json")
    if not cac:
        raise RuntimeError("o Caçador ainda não publicou nada")
    antes = ler("docs/aprendiz.json", {})
    inicio = antes.get("inicio") or agora - agora % H1
    d = montar(cac, inicio, agora, ler("aprovacoes.json", {}), ler("docs/aprendiz_teste.json"), anotar(antes.get("livro", []), ler("docs/orbita.json")))
    with open(os.path.join(A.AQUI, "docs", "aprendiz.json"), "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    print("Crítico:", d["fechadas"], "| desafiante", d["desafiante"] and d["desafiante"]["regra"], "| esperando", [x["regra"] for x in d["esperando"]], "| próxima revisão", time.strftime("%d/%m/%Y", time.gmtime(d["revisao"] / 1000)))
    return d


if __name__ == "__main__":
    rodada()
