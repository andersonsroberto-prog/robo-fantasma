"""Prova final da única candidata de `mercados.py`: Momento de 12 meses em matérias-primas, nos preços guardados de 2025 e 2026.

Escrito em 30/12/2026, antes de abrir esses preços. Uma tentativa só, sem mudar a regra, os mercados, o stop nem os custos.
Começa sem posição em 01/01/2025, entra na primeira abertura com o lado que a regra já mandava e fecha tudo no último preço.
Passa se, juntas: a soma das operações for positiva, já com custos, e a certeza contra ficar no lado médio da própria regra
(medido de 2005 a 2024) for de 80% ou mais, contando blocos de 28 dias inteiros do grupo todo.
São só 2 anos: passar aqui não prova sozinho, e não passar encerra o assunto.

Só informação, sem mudar o veredito, tudo de 2005 a 2024: tirar um mercado de cada vez, tirar as 5 maiores operações, e a
mesma regra com 6, 9, 15 e 18 meses. Se só 12 funcionar, foi sorte de número.
"""
import json
import os
import time

import numpy as np

import mercados as M
import priceaction as P

GRUPO = "Matérias-primas"
INICIO = M.ms("2025-01-01")


def alvos_meses(c, meses):
    f, out, p = np.array([v[4] for v in c]), np.zeros(len(c), dtype=int), 0
    for i in range(len(c)):
        if i >= 21 * meses and M._mes(c, i):
            p = int(np.sign(f[i] - f[i - 21 * meses]))
        out[i] = p
    return out


def prova(c, custo, financ):
    """(operações desde 2025, vantagem de cada dia)."""
    alvo = M.alvos(c, "momento12m")
    k0 = next(k for k, v in enumerate(c) if v[0] >= INICIO)
    _, lado = M.segurar(c, alvo, custo, financ)
    medio = float(np.mean([lado[k] for k in range(21, k0) if c[k][0] >= M.PERIODOS[0][1]]))
    novo = alvo.copy()
    novo[:k0 - 1] = 0                                                     # o fechamento de 2024 já traz o lado que a regra mandava
    ops, lado = M.segurar(c, novo, custo, financ)
    a = P.Leitura(c, 1).a
    return ops, [(c[k][0] // (28 * M.DIA), float((lado[k] - medio) * (c[k][4] - c[k - 1][4]) / a[k - 1])) for k in range(k0, len(c))]


def principal():
    de, base = M.ms("2003-06-01"), {}
    for cod, nome, spread, com in M.GRUPOS[GRUPO]:
        c, _ = M.limpar(M.yahoo(cod, de, int(time.time() * 1000)))
        velho = [v for v in c if v[0] < INICIO]
        base[cod] = (nome, c, velho, M.custo_de(velho, spread, com))
        time.sleep(.5)
    f, dentro = M.FINANC[GRUPO], lambda x: [t for t in x if M.PERIODOS[0][1] <= t["t"] < INICIO]
    # passado: de quem depende?
    passado = {cod: M.segurar(v, M.alvos(v, "momento12m"), cu, f) for cod, (_, _, v, cu) in base.items()}
    todas = [t["r"] for ops, _ in passado.values() for t in dentro(ops)]
    info = dict(todas=round(float(np.mean(todas)), 3), soma=round(sum(todas), 1), sem_as_5_maiores=round(sum(sorted(todas)[:-5]), 1), maiores=[round(x, 1) for x in sorted(todas)[-5:]],
                cada={base[k][0]: (len(dentro(o)), round(sum(t["r"] for t in dentro(o)), 1)) for k, (o, _) in passado.items()}, sem_um={}, meses={})
    for fora in base:
        d = [x for k, (_, l) in passado.items() if k != fora for _, a, b in M.PERIODOS for x in M.por_dia(base[k][2], l, a, b)]
        info["sem_um"][base[fora][0]] = (round(sum(t["r"] for k, (o, _) in passado.items() if k != fora for t in dentro(o)), 1), round(M.certeza_dias(d, np.random.default_rng(7)), 3))
    for m in (6, 9, 12, 15, 18):
        r = {k: M.segurar(v, alvos_meses(v, m), cu, f) for k, (_, _, v, cu) in base.items()}
        d = [x for k, (_, l) in r.items() for _, a, b in M.PERIODOS for x in M.por_dia(base[k][2], l, a, b)]
        o = [t["r"] for x, _ in r.values() for t in dentro(x)]
        info["meses"][m] = (len(o), round(float(np.mean(o)), 3), round(sum(o), 1), round(M.certeza_dias(d, np.random.default_rng(7)), 3))
    for k, v in info.items():
        print("PASSADO", k, v, flush=True)
    # prova final
    r = {cod: prova(c, cu, f) for cod, (_, c, _, cu) in base.items()}
    ops, dias = [t for o, _ in r.values() for t in o], [x for _, d in r.values() for x in d]
    c = M.certeza_dias(dias, np.random.default_rng(7))
    z = dict(M.linha(ops), certeza=round(c, 4), ate=max(v[1][-1][0] for v in base.values()), cada={base[k][0]: (len(o), round(sum(t["r"] for t in o), 2), o[-1]["lado"] if o else 0) for k, (o, _) in r.items()})
    z["passou"] = z["soma"] > 0 and c >= .80
    print("PROVA FINAL", json.dumps(z, ensure_ascii=False), flush=True)
    with open(os.path.join(M.AQUI, "docs", "mercados_final.json"), "w", encoding="utf-8") as g:
        json.dump(dict(feito=int(time.time() * 1000), passado=info, prova=z), g, ensure_ascii=False)


if __name__ == "__main__":
    principal()
