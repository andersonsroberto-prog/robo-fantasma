"""Retornos mês a mês, de 2005 a 2026, para o conferidor de estratégia. Só organiza: nenhuma regra nova.

A rotação dos 3 melhores é a mesma de `doze.py`, com os mesmos custos. `sobra` é a rotação menos a mistura parada com os pesos médios dela até 2024:
é a parte que é mérito de trocar, sem o que veio só de ter Bitcoin na lista.
"""
import json
import os
import time

import numpy as np

import doze as Z
import mercados as M
import rotacao_final as F


def por_mes(d, x):
    """Junta retornos diários em mensais, compostos."""
    m = np.array([time.strftime("%Y-%m", time.gmtime(int(k) * 86400)) for k in d])
    i = np.flatnonzero(np.concatenate([[True], m[1:] != m[:-1]]))
    return m[i].tolist(), np.expm1(np.add.reduceat(np.log1p(x), i))


def principal():
    nomes = {c[0]: (g, c) for g, l in M.GRUPOS.items() for c in l}
    ordem, prec = ["^NDX"] + [k for k in Z.ROTA if k != "^NDX"], {}
    for k in ordem:
        if k == "BTC-USD":
            a = np.array(M.yahoo(k, M.ms("2014-09-01"), F.FIM))
            prec[k] = a[:, 0].astype(np.int64) // Z.DIA, a[:, 4], .001, .0003
            continue
        g, (_, _, spread, com) = nomes[k]
        c, _ = M.limpar(M.yahoo(k, M.ms("2003-06-01"), F.FIM))
        a = np.array(c)
        prec[k] = a[:, 0].astype(np.int64) // Z.DIA, 1 / a[:, 4] if k == "USDJPY=X" else a[:, 4], M.custo_de([v for v in c if v[0] < M.ms("2025-01-01")], spread, com)[1] + .0001, M.FINANC[g]

    def roda(o):
        d, c = Z.alinhar([prec[k][:2] for k in o])
        cu, fi = [prec[k][2] for k in o], [prec[k][3] for k in o]
        _, pesos, _ = F.medir(d, c, cu, fi, M.ms("2005-01-01"), M.ms("2025-01-01"))
        x, y, _ = Z.rotacao(d, c, cu, fi)
        return d, c, x, y, F.parada(d, c, cu, fi, pesos)
    d, c, x, y, m = roda(ordem)
    q = (d >= M.ms("2005-01-01") // Z.DIA) & (d < F.FIM // Z.DIA)
    sb = roda([k for k in ordem if k != "BTC-USD"])
    assert np.array_equal(sb[0], d)
    s = {"rotacao": x, "iguais": y, "mistura": m, "sem_bitcoin": sb[2]}
    out = {}
    for k, v in s.items():
        meses, r = por_mes(d[q], v[q])
        out[k] = r
    out["sobra"] = out["rotacao"] - out["mistura"]
    z = dict(feito=int(time.time() * 1000), meses=meses, series={k: [round(float(v), 5) for v in r] for k, r in out.items()})
    print(len(meses), meses[0], meses[-1], {k: round(float(5000 * np.prod(1 + r))) for k, r in out.items()})
    with open(os.path.join(Z.AQUI, "docs", "quant.json"), "w", encoding="utf-8") as f:
        json.dump(z, f, separators=(",", ":"))


if __name__ == "__main__":
    principal()
