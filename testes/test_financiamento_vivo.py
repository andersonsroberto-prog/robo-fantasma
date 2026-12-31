import contextlib, io, json, os, sys, tempfile
sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")]
import numpy as np
import financiamento as F
import financiamento_vivo as V

H1, H8, T0 = V.H1, V.H8, 1735689600000                                   # 01/01/2025, 0h UTC
N = 8 * 3 * 60                                                           # 60 dias em horas


def mundo(k, taxa, moedas=("BTC", "ETH"), vol=.006, horas=N):
    """Preço de hora em hora (à vista e contrato) e a taxa de cada 8 horas."""
    g, w = np.random.default_rng(k), {}
    for j, m in enumerate(moedas):
        s = 100 * (j + 1) * np.exp(np.concatenate([[0], np.cumsum(g.normal(0, vol, horas))]))
        f = s * (1 + g.normal(0, .0003, horas + 1))
        x = taxa[m] if isinstance(taxa, dict) else np.full(horas // 8 + 1, float(taxa))
        w[m] = dict(s=s, f=f, alta=np.maximum(f[:-1], f[1:]) * (1 + abs(g.normal(0, vol, horas)) * .3), taxa=x)
    return w


T = lambda x: repr(float(x))                                             # número como a OKX manda: texto


class Okx:
    """Responde como a OKX. `spread`: metade do spread nas duas pontas. O preço entre duas horas é o da última hora cheia."""

    def __init__(self, w, spread=.0001, giro=1e9, atrasa=()):
        self.w, self.x, self.giro, self.atrasa, self.agora = w, spread, giro, atrasa, 0

    def h(self):
        return (self.agora - T0) // H1

    def __call__(self, caminho, **p):
        m = p.get("instId", "").split("-")[0]
        if caminho.endswith("tickers"):
            k, fim = ("s", "-USDT") if p["instType"] == "SPOT" else ("f", "-USDT-SWAP")
            return [dict(instId=n + fim, askPx=T(v[k][self.h()] * (1 + self.x)), bidPx=T(v[k][self.h()] * (1 - self.x)), last=T(v[k][self.h()]), volCcy24h=T(self.giro / v[k][self.h()])) for n, v in self.w.items()]
        if caminho.endswith("candles"):
            v, passo = self.w[m], 24 * H1 if p["bar"] == "1Dutc" else H1
            out, t = [], min(p["after"], self.agora) - 1
            t -= t % passo
            while t >= T0 and len(out) < 100:
                i = (t - T0) // H1
                if t + passo <= self.agora:
                    c = v["f"][i + passo // H1]
                    out.append([str(t), T(v["f"][i]), T(v["alta"][i]), "1", T(c), "0", T(self.giro / c), "0", "1"])
                t -= passo
            return out if "history" not in caminho or out else []
        if caminho.endswith("funding-rate-history"):
            ts = [T0 + i * H8 for i in range(1, len(self.w[m]["taxa"])) if T0 + i * H8 <= self.agora - (3 * H1 // 2 if i in self.atrasa else 0) and T0 + i * H8 < p.get("after", 9e15)]
            return [dict(fundingTime=str(t), fundingRate=T(float(self.w[m]["taxa"][(t - T0) // H8]))) for t in ts[::-1][:100]]
        if caminho.endswith("insurance-fund"):
            return [dict(details=[dict(ts=str(T0 + i * 24 * H1), balance=str(100 - i)) for i in range(20)])]
        return [dict(fundingTime=str(self.agora - self.agora % H8 + H8), fundingRate="0.0001")]


def viver(o, horas, minutos=0):
    pasta, velho, r = tempfile.mkdtemp(), V.AQUI, []
    os.mkdir(pasta + "/docs")
    V.AQUI = pasta
    try:
        for h in horas:
            o.agora = T0 + h * H1 + (minutos(h) if callable(minutos) else minutos) * 60000
            with contextlib.redirect_stdout(io.StringIO()):
                r.append(V.rodada(o, o.agora, lambda a, t: .0365))
    finally:
        V.AQUI = velho
    return r


def em8(w):
    """O mesmo mundo em trechos de 8 horas, para o programa do teste."""
    n = (len(w["BTC"]["s"]) - 1) // 8
    M = {k: np.array([[v[c][i * 8 + d] for i in range(n)] for v in w.values()]) for k, c, d in (("so", "s", 0), ("sc", "s", 8), ("fo", "f", 0), ("fc", "f", 8))}
    M["fh"] = np.array([[v["alta"][i * 8:i * 8 + 8].max() for i in range(n)] for v in w.values()])
    M["taxa"], M["giro"] = np.array([[v["taxa"][i + 1] for i in range(n)] for v in w.values()]), np.full((len(w), n), 1e9)
    return [m + "USDT" for m in w], M, np.ones((len(w), n), dtype=bool)


def test_igual_ao_teste_do_passado():
    """Acordando na hora cheia, com o spread do teste, a conta ao vivo é a do teste do passado, centavo por centavo."""
    g, vistas = np.random.default_rng(3), 0
    for k in range(4):
        x = {m: np.repeat(g.normal(.0001, .0002, 20), 10)[:N // 8 + 1] for m in ("BTC", "ETH")}
        w = mundo(k, x, vol=.012)
        r = viver(Okx(w), range(21 * 8, N - 7, 8))
        for regra in ("sempre", "paga"):
            c, ops, _ = F.simular(*em8(w), regra, 21, N // 8)
            dif = np.abs(np.array([d["contas"][regra]["total"] / 1000 for d in r])[1:-1] - c[1:len(r) - 1])
            feitas = [(o["moeda"], (o["desde"] - T0) // H8, (o["ate"] - T0) // H8, o["r"]) for o in r[-1]["estado"][regra]["ops"]]
            certas = sorted((o["moeda"], o["de"], o["ate"], o["r"]) for o in ops if o["motivo"] == "parou de pagar" and o["ate"] <= len(r) + 20)
            assert [x[:3] for x in sorted(feitas)] == [x[:3] for x in certas] and all(abs(x[3] - y[3]) < 2e-6 for x, y in zip(sorted(feitas), certas))
            # na hora de abrir ou fechar, o teste anota o capital antes do custo e o robô, depois: só nesses instantes há diferença
            trocas = {o["de"] for o in ops} | {o["ate"] for o in ops}
            assert all(x < 2e-6 for j, x in enumerate(dif) if j + 22 not in trocas) and dif.max() < .002, (k, regra, dif.max())
            vistas += len(feitas)
        assert r[-1]["contas"]["sempre"]["pos"][0]["ajustes"] + r[-1]["contas"]["sempre"]["pos"][1]["ajustes"] > 0 or k
    print("   ajustes de garantia:", [p["ajustes"] for p in r[-1]["contas"]["sempre"]["pos"]], "| vezes que desligou:", vistas)
    assert vistas > 2


def test_horas_puladas_e_taxa_atrasada():
    """Acordando em minutos quebrados e pulando horas, nenhum pagamento se perde nem entra duas vezes, e a conta sempre fecha."""
    g = np.random.default_rng(9)
    w = mundo(5, .0002, vol=.008)
    horas = [h for h in range(170, N - 1) if g.random() > .45]
    r = viver(Okx(w, spread=.00002, atrasa=(30, 31, 47)), horas, lambda h: 3 + h * 7 % 55)
    d = r[-1]
    for m in ("BTC", "ETH"):
        p = next(p for p in d["contas"]["sempre"]["pos"] if p["moeda"] == m)
        ts = [x["t"] for x in d["livro"] if x["conta"] == "sempre" and x["moeda"] == m]
        assert len(ts) == len(set(ts)) and p["pagamentos"] == sum(d["inicio"] < T0 + i * H8 <= d["atualizado"] for i in range(200))
        assert abs(p["valor"] - (p["inicio"] + p["vista"] + p["contrato"] + p["recebido"] - p["custos"])) < .02
        assert abs(p["vista"] + p["contrato"]) < 3                       # um lado paga o outro: sobra só a diferença entre os dois preços
    assert abs(d["renda_fixa"] - 1000 * (1 + .0365 * (d["atualizado"] - d["inicio"]) / (365 * V.DIA))) < .02
    assert d["seguro"]["BTC"] == dict(saldo=81, antes=88, t=T0 + 19 * 24 * H1) and len(d["contas"]) == 3
    b = [x["decidiu"] for x in r]
    assert all(x["decidiu"] % H8 == 0 for x in r) and b == sorted(b)
    json.dumps(d)


def test_liquida():
    w = mundo(6, .0, vol=.0001)
    w["BTC"]["alta"][200] *= 1.6
    r = viver(Okx(w), range(168, 260), 20)
    c = r[-1]["contas"]["sempre"]
    ruim, = [o for o in r[-1]["estado"]["sempre"]["ops"]]
    assert c["liquidadas"] == 1 and ruim["moeda"] == "BTC" and -.35 < ruim["r"] < -.33 and .16 < c["queda"] < .18
    assert [p["moeda"] for p in c["pos"]] == ["ETH", "BTC"]                       # religa na próxima decisão, com o que sobrou
    p = next(p for p in r[0]["contas"]["sempre"]["pos"])
    assert .45 < p["folga"] < .47


def test_varre():
    m = ("BTC", "ETH", "AAA", "BBB", "CCC", "XAU")
    x = {k: np.full(N // 8 + 1, v / 1095) for k, v in zip(m, (.05, .05, .40, .25, .15, .90))}
    r = viver(Okx(mundo(7, x, m, vol=.001)), range(24 * 9, 24 * 9 + 20), 10)
    assert [p["moeda"] for p in r[-1]["contas"]["varre"]["pos"]] == ["AAA", "BBB"] and not r[-1]["contas"]["paga"]["pos"]
    assert abs(r[-1]["contas"]["varre"]["caixa"] - 600) < 1 and abs(r[-1]["termometro"][0]["media"] - .40) < .001
    assert not viver(Okx(mundo(7, x, m, vol=.001), giro=3e7), range(24 * 9, 24 * 9 + 2), 10)[-1]["contas"]["varre"]["pos"]


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f(), print("ok", n, flush=True)
