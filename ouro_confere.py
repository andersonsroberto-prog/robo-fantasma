"""De onde veio o lucro do robô do ouro? A mesma regra, semestre a semestre, em três fontes de preço. Só informação.

Dukascopy (ouro à vista, com pregão), token XAUT da OKX (24 horas, todos os dias) e contrato XAU da OKX.
Para separar o que é preço do que é calendário, a Dukascopy roda dos dois jeitos: com o dia de Nova York e com o dia em UTC.
"""
import json
import os
import time

import mercados as M
import mercados_hora as H
import priceaction as P
import repique_limite as L

CUSTO = L.CUSTOS["Pepperstone"]


def semestres(ops):
    d = {}
    for t in ops:
        g = time.gmtime(t["t"] / 1000)
        d.setdefault(f"{g.tm_year}-{1 + (g.tm_mon > 6)}", []).append(t["r"])
    return {k: (len(v), sum(x > 0 for x in v), round(sum(v), 1)) for k, v in sorted(d.items())}


def principal():
    import dukas
    import okx
    from pesquisa import ler_com_limite
    out, de = {}, M.ms("2022-01-01")
    for i in ("XAUT-USDT", "XAU-USDT-SWAP"):
        s = okx.candles(i, de, M.ms("2026-12-30"), ler_com_limite, "1H", 0)
        out[i] = semestres([dict(t=t["desde"], r=t["res"] / t["risco"]) for t in L.limite(s, s[0][0], CUSTO, 1.5, lados=(1,))])
    s = [v for v in dukas.ler("XAUUSD") if v[0] >= de]
    out["Dukascopy, dia de Nova York"] = semestres(H.operar(s, CUSTO)["recuo"])
    velho = H.Pregao.__init__

    def utc(self, serie):
        velho(self, serie)
        self.grupo = {24: [v[0] // H.DIA for v in serie], 4: [v[0] // (4 * H.H1) for v in serie]}
    H.Pregao.__init__ = utc
    out["Dukascopy, dia em UTC"] = semestres(H.operar(s, CUSTO)["recuo"])
    H.Pregao.__init__ = velho
    for k, v in out.items():
        print("FONTE", f"{k:30}", {a: b for a, b in v.items()}, "| total", sum(x[0] for x in v.values()), round(sum(x[2] for x in v.values()), 1), "| 22 a 24", sum(x[0] for a, x in v.items() if a < "2025"), round(sum(x[2] for a, x in v.items() if a < "2025"), 1), flush=True)
    with open(os.path.join(M.AQUI, "docs", "ouro_confere.json"), "w", encoding="utf-8") as f:
        json.dump(dict(feito=int(time.time() * 1000), fontes=out), f, ensure_ascii=False)


if __name__ == "__main__":
    principal()
