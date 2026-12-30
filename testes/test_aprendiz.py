import os, sys
sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."), os.path.dirname(os.path.abspath(__file__))]
import numpy as np
import aprendiz as A
from motor import DIA

T0 = 1609459200000


def mundo(k, efeito=0.0, some=None, n=2000, dias=5 * 365):
    """Entradas com alvo de 2 para 1. Metade do resultado vem de uma maré semanal comum. `efeito`: quanto a pergunta 3 muda a chance; `some`: dia em que ela para de valer."""
    g = np.random.default_rng(k)
    dia = np.sort(g.uniform(0, dias, n))
    mare, clima = g.normal(0, .8, dias // 7 + 2), g.integers(0, 2, (dias // 7 + 2, A.NQ))
    out = []
    for d in dia:
        q = g.integers(0, 2, A.NQ)
        s = int((T0 // A.SEMANA * A.SEMANA + d * DIA) // A.SEMANA - T0 // A.SEMANA)
        q[8:14] = clima[s][8:14]                                            # estas valem para a semana toda
        lado = 1 if q[8] else -1
        x = -.45 + (mare[s] * lado) * .5 + (efeito * (q[3] - .5) * 2 if some is None or d < some else 0)
        r = 1.93 if g.normal() < x else -1.07
        t = int(T0 + d * DIA) // A.H1 * A.H1
        out.append(dict(ativo=str(g.integers(20)), sinal=t, desde=t + A.H1, ate=t + A.H1 * int(g.integers(3, 100)), lado=lado, r=r, q=[int(v) for v in q]))
    return out


def test_perguntas_so_olham_para_tras():
    g = np.random.default_rng(0)
    ops = [dict(ativo=f"M{i % 4}", sinal=T0 + int(h) * A.H1, desde=T0 + (int(h) + 1) * A.H1, ate=T0 + (int(h) + 1 + int(g.integers(1, 90))) * A.H1, lado=int(g.choice([-1, 1])), nota=8 + i % 3, pontos=[1] * 10, agito=i % 2, largo=0, r=float(g.choice([1.9, -1.1])))
           for i, h in enumerate(np.sort(g.choice(3000, 300, False)))]
    btc = {T0 + h * A.H1: int(g.integers(-1, 2)) for h in range(3001)}
    um = A.responder([dict(t) for t in ops], btc)
    corte = ops[200]["sinal"]
    # muda tudo o que só se soube depois do corte: resultado de quem fechou depois, entradas novas, Bitcoin futuro
    outro = [dict(t, r=t["r"] if t["ate"] + A.H1 <= corte else 9.0) for t in ops[:201]] + [dict(t, lado=-t["lado"]) for t in ops[201:]]
    dois = A.responder(outro, {k: v if k <= corte + A.H1 else 1 for k, v in btc.items()})
    assert [t["q"] for t in um[:200]] == [t["q"] for t in dois[:200]] and all(len(t["q"]) == A.NQ for t in um)
    t = um[150]
    assert t["q"][13] == int(btc[t["sinal"] + A.H1] == t["lado"]) and t["q"][8] == int(t["lado"] > 0) and t["q"][7] == int(t["nota"] >= 9)


def test_decide_sem_ver_o_futuro():
    ops = mundo(5, .25)
    corte = sorted(o["sinal"] for o in ops)[1200]
    for T in (A.Evolutor, A.DoPost):
        a = A.viver([dict(o) for o in ops], T(3))
        b = A.viver([dict(o, r=o["r"] if o["ate"] + A.H1 <= corte else -o["r"]) for o in ops], T(3))
        x = [f for t, f in a if t["sinal"] < corte]
        assert x == [f for t, f in b if t["sinal"] < corte] and len(x) > 800


def test_mundos(n=60):
    def roda(**k):
        out = []
        for i in range(n):
            ops = mundo(1000 + i, **k)
            e, p = A.Evolutor(i), A.DoPost()
            ve, vp = A.viver(ops, e), A.viver(ops, p)
            g = np.random.default_rng(i)
            out.append((e, A.balanco(ve, g), p, A.balanco(vp, g)))
        return out
    sorte, bom = roda(), roda(efeito=.22)
    conta = lambda v, tipo: np.mean([sum(d["tipo"] == tipo for d in e.diario) for e, *_ in v])
    print("   sorte pura: propostas por mundo", conta(sorte, "proposta"), "aceitas", conta(sorte, "aceita"), "| mudanças do post", np.mean([len(p.filtros) for _, _, p, _ in sorte]),
          "| 'ajuda' nosso", np.mean([b["ajuda"] for _, b, _, _ in sorte]), "post", np.mean([b["ajuda"] for *_, b in sorte]))
    certo = lambda filtros: any(f["q"] == 3 and f["exige"] == 1 for f in filtros)
    errados = lambda filtros: sum(f["q"] != 3 for f in filtros)
    print("   pergunta 3 vale: nosso achou", np.mean([certo(e.filtros) for e, *_ in bom]), "filtros errados", np.mean([errados(e.filtros) for e, *_ in bom]),
          "| post achou", np.mean([certo(p.filtros) for _, _, p, _ in bom]), "filtros errados", np.mean([errados(p.filtros) for _, _, p, _ in bom]))
    print("   entradas aceitas com a pergunta valendo: nosso", np.mean([b["aceitas"]["n"] for _, b, _, _ in bom]), "média", round(np.mean([b["aceitas"]["media"] for _, b, _, _ in bom]), 3),
          "| post", np.mean([b["aceitas"]["n"] for *_, b in bom]), "média", round(np.mean([b["aceitas"]["media"] for *_, b in bom]), 3))
    assert conta(sorte, "aceita") <= .15 and np.mean([b["ajuda"] for _, b, _, _ in sorte]) <= .07 and np.mean([b["ajuda"] for *_, b in sorte]) <= .1
    assert np.mean([certo(e.filtros) for e, *_ in bom]) >= .85 and np.mean([errados(e.filtros) for e, *_ in bom]) <= .2


def test_desaprende(n=30):
    saiu = []
    for i in range(n):
        e = A.Evolutor(i)
        ops = mundo(5000 + i, .3, some=900)
        virou = [dict(o, r=o["r"] if o["sinal"] < T0 + 900 * DIA or o["q"][3] == 0 else -1.07) for o in ops]      # depois do dia 900 a pergunta 3 passa a só dar perda
        A.viver(virou, e)
        saiu.append(any(d["tipo"] == "aceita" and "candle de confirmação forte" in d["regra"] for d in e.diario) and not any(f["q"] == 3 and f["exige"] for f in e.filtros))
    print("   aprendeu e depois desaprendeu:", np.mean(saiu))
    assert np.mean(saiu) >= .8


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f(), print("ok", n)
