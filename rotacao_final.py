"""Prova final da rotação dos 3 melhores (`doze.py`), a única das 19 tentativas que passou na régua. Escrito em 31/12/2026, antes de ver 2025 e 2026.

Regra sem nenhuma mudança: ouro, Nasdaq, prata, Bitcoin, iene, petróleo e euro; fica nos 3 que mais subiram em 12 meses, troca por mês, mesmos custos.
O que já se sabe e pesa contra: sem o Bitcoin a regra não passou (74% de certeza, e não 99,7%). Quem montou a lista em 2026 já sabia que o Bitcoin
tinha subido muito. Comparar com os 7 em partes iguais não desconta isso, porque a rotação dá ao Bitcoin um peso maior que 1 em 7.

Prova, de 01/2025 a 12/2026, uma vez só. Passa se cumprir as três:
  1. lucro com custos
  2. certeza de 80% de ganhar dos 7 parados em partes iguais, trocando o sinal de blocos de 28 dias (o critério original)
  3. certeza de 80% de ganhar da mistura parada com os pesos médios que a própria regra usou até 2024, contados só nos
     dias em que cada ativo já podia ser escolhido (o desconto do Bitcoin)
Não é um período totalmente limpo: ouro, prata e petróleo de 2025 e 2026 já foram vistos no Momento de 12 meses, e o Bitcoin em outros testes.
Raio-x, só informação, de 2005 a 2024: contra a mistura parada, tirando um ativo por vez, com 6, 9, 15 e 18 meses, com os 2 ou 4 melhores, e a regra
aplicada a todos os 32 mercados de `mercados.py`, sem ninguém escolhido a dedo.
"""
import json
import os
import time

import numpy as np

import doze as Z
import mercados as M

FIM = M.ms("2027-01-01")
PROVA = [("2025", M.ms("2025-01-01"), M.ms("2026-01-01")), ("2026", M.ms("2026-01-01"), FIM)]


def parada(d, c, custos, por_dia, pesos):
    """Mistura de pesos fixos entre os ativos que já existem, refeita por dia, com o mesmo total investido."""
    ret = np.diff(c, axis=1) / c[:, :-1]
    tem = ~np.isnan(ret)
    w = np.where(tem, np.asarray(pesos)[:, None], 0.0)
    w = w / np.maximum(w.sum(0), 1e-9)
    return np.append(0, (w * (np.nan_to_num(ret) - np.outer(por_dia, np.diff(d)))).sum(0))


def medir(d, c, cu, pd, a, b, pesos=None, **q):
    """A regra entre a e b contra as duas comparações. `pesos`: mistura média da regra até 2024."""
    x, y, w = Z.rotacao(d, c, cu, pd, **q)
    k = (d >= a // Z.DIA) & (d < b // Z.DIA) & (w.sum(0) > 0)
    if pesos is None:
        n = q.get("atras", 252)
        pode = np.concatenate([np.zeros((len(c), n), dtype=bool), ~np.isnan(c[:, :-n])], 1) & k                 # só os dias em que o ativo já podia ser escolhido
        pesos = [float(w[i, pode[i]].mean()) if pode[i].any() else 0.0 for i in range(len(c))]
    m = parada(d, c, cu, pd, pesos)
    f = lambda v, e: Z.fecha(v[k], e[k], d[k], [("p", a, (a + b) // 2), ("q", (a + b) // 2, b)])["tudo"]
    r, i, p = f(x, x - y), f(y, y), f(m, m)
    return dict(saldo=r["saldo"], por_ano=r["por_ano"], maior_queda=r["maior_queda"], iguais=i["saldo"], iguais_queda=i["maior_queda"], mistura=p["saldo"], mistura_queda=p["maior_queda"],
                contra_iguais=r["certeza"], contra_mistura=f(x, x - m)["certeza"], lucro=r["soma"]), [float(v) for v in pesos], w


def principal():
    prec = {}
    for g, lista in M.GRUPOS.items():
        for cod, nome, spread, com in lista:
            c, _ = M.limpar(M.yahoo(cod, M.ms("2003-06-01"), FIM))
            a = np.array(c)
            velho = [v for v in c if v[0] < M.ms("2025-01-01")]                  # o custo é o mesmo do primeiro teste
            prec[cod] = a[:, 0].astype(np.int64) // Z.DIA, a[:, 4], M.custo_de(velho, spread, com)[1] + .0001, M.FINANC[g], nome
    bt = np.array(M.yahoo("BTC-USD", M.ms("2014-09-01"), FIM))
    prec["BTC-USD"] = bt[:, 0].astype(np.int64) // Z.DIA, bt[:, 4], .001, .0003, "Bitcoin"

    def monta(ordem):
        d, c = Z.alinhar([(prec[k][0], 1 / prec[k][1] if k == "USDJPY=X" else prec[k][1]) for k in ordem])
        return d, c, [prec[k][2] for k in ordem], [prec[k][3] for k in ordem]

    sete = ["^NDX"] + [k for k in Z.ROTA if k != "^NDX"]
    a, b, nomes = M.ms("2005-01-01"), M.ms("2025-01-01"), [prec[k][4] for k in sete]
    s = monta(sete)
    velho, pesos, w = medir(*s, a, b)
    out = dict(feito=int(time.time() * 1000), passado=velho, mistura={n: round(p, 3) for n, p in zip(nomes, pesos)})
    z, _, w = medir(*s, PROVA[0][1], FIM, pesos)
    out["prova"] = dict(z, passou=bool(z["lucro"] > 0 and z["contra_iguais"] >= .8 and z["contra_mistura"] >= .8), ate=time.strftime("%Y-%m-%d", time.gmtime(int(s[0][-1]) * 86400)))
    out["prova_por_ano"] = {n: medir(*s, p, q, pesos)[0] for n, p, q in PROVA}
    d = s[0]
    out["escolhas"] = {m: [nomes[i] for i in np.flatnonzero(w[:, k] > 0)] for m, k in {time.strftime("%Y-%m", time.gmtime(int(x) * 86400)): i for i, x in enumerate(d) if x >= PROVA[0][1] // Z.DIA}.items()}
    rx = {}
    for i, k in enumerate(sete):
        if k != "^NDX":
            rx["sem " + nomes[i]] = medir(*monta([x for x in sete if x != k]), a, b)[0]
    rx["sem Nasdaq 100"] = medir(*monta([k for k in sete if k != "^NDX"]), a, b)[0]
    for n in (126, 189, 315, 378):
        rx[f"{n // 21} meses"] = medir(*s, a, b, atras=n)[0]
    for n in (2, 4):
        rx[f"os {n} melhores"] = medir(*s, a, b, quantos=n)[0]
    todos = ["^GSPC"] + [k for k in prec if k not in ("^GSPC", "BTC-USD")]
    t = monta(todos)
    rx["3 melhores dos 32 mercados"] = medir(*t, a, b)[0]
    rx["3 melhores dos 32 mercados, 2025 e 2026"] = medir(*t, PROVA[0][1], FIM)[0]
    rx["2005 a 2014, antes do Bitcoin"], rx["2015 a 2024"] = medir(*s, a, M.ms("2015-09-15"))[0], medir(*s, M.ms("2015-09-15"), b)[0]
    out["raio_x"] = rx
    with open(os.path.join(Z.AQUI, "docs", "rotacao_final.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    principal()
