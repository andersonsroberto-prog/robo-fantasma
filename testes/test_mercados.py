import os, sys, time
sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."), os.path.dirname(os.path.abspath(__file__))]
import numpy as np
import mercados as M

CUSTO = (.0001, .0001, .0002, .0001)
ZERO = (0, 0, 0, 0)


def mundo(k, quantos=8, anos=21.5, sobe=0.0, comum=.6, tendencia=0.0):
    """Mercados diários que andam juntos, com agitação que muda. `sobe`: alta por ano. `tendencia`: a deriva muda de lado e dura uns 8 meses."""
    g, n = np.random.default_rng(k), int(anos * 261)
    d0 = M.ms("2003-06-02") // M.DIA
    dias = [d for d in range(d0, d0 + int(n * 1.4) + 9) if (d + 3) % 7 < 5][:n]
    e, lv = g.normal(0, .08, n), np.zeros(n)
    for i in range(1, n):
        lv[i] = .985 * lv[i - 1] + e[i]
    vol = .011 * np.exp(lv - .5 * lv.var())
    m, out = g.standard_t(5, (n, 24)) / (5 / 3) ** .5, []
    for q in range(quantos):
        z = comum * m + (1 - comum ** 2) ** .5 * g.standard_t(5, (n, 24)) / (5 / 3) ** .5
        lado = np.cumprod(np.where(g.random(n) < 1 / 170, -1, 1))
        passo = z * (vol / 24 ** .5)[:, None] + (sobe / 261 + tendencia * vol * lado)[:, None] / 24 - (vol ** 2 / 48)[:, None]
        x = np.cumsum(passo).reshape(n, 24)
        a = np.concatenate([[0], x[:-1, -1]])
        p = 100 * np.exp(np.concatenate([a[:, None], x], 1))
        out.append([[dias[i] * M.DIA, p[i, 0], p[i].max(), p[i].min(), p[i, -1]] for i in range(n)])
    return out


def test_nao_ve_o_futuro():
    c = mundo(1, 1)[0]
    for r in ("canal", "momento28", "momento12m"):
        a = M.alvos(c, r)
        for corte in (900, 2222, 4001):
            assert (M.alvos(c[:corte + 1], r)[:corte] == a[:corte]).all(), r
        assert set(a) == {-1, 0, 1} and (a[:20] == 0).all()
    a = M.alvos(c, "momento12m")
    trocas = [i for i in range(1, len(c)) if a[i] != a[i - 1]][:5]
    assert all(time.gmtime(c[i][0] / 1000).tm_mon != time.gmtime(c[i + 1][0] / 1000).tm_mon for i in trocas)


def test_segurar_na_mao():
    c = [[i * M.DIA, 100, 101, 99, 100.0] for i in range(40)]                             # oscilação 2, stop a 6
    alvo = np.array([0] * 25 + [1] * 4 + [-1] * 11)                                       # muda no fechamento do 29: troca na abertura do 30
    c[28][1:] = [103, 104, 102, 103]
    c[30][1:] = [104, 105, 103, 104]
    ops, lado = M.segurar(c, alvo, ZERO, 0)
    assert abs(ops[0]["r"] - 4 / (3 * M.P.Leitura(c, 1).a[25])) < 1e-9 and ops[0]["motivo"] == "regra" and ops[0]["t"] == 26 * M.DIA and ops[0]["ate"] == 30 * M.DIA
    assert ops[1]["lado"] == -1 and ops[1]["t"] == 30 * M.DIA and list(lado[25:32]) == [0, 1, 1, 1, 1, -1, -1]
    d = [v[:] for v in c]
    d[27][1:] = [100, 101, 90, 95]                                                         # fura o stop e a regra continua comprada: espera a virada
    ops, lado = M.segurar(d, alvo, ZERO, 0)
    assert ops[0]["motivo"] == "stop" and abs(ops[0]["r"] + 1) < 1e-9 and list(lado[26:31]) == [1, 1, 0, 0, -1]
    d[27][1:] = [92, 93, 90, 91]                                                           # abre já abaixo do stop: sai na abertura
    assert M.segurar(d, alvo, ZERO, 0)[0][0]["r"] < -1.2


def test_data_do_yahoo():
    """Moeda carimbada à meia-noite de Londres e futuro à meia-noite de Nova York, no verão e no inverno; bolsa carimbada na abertura."""
    import datetime, io, json, zoneinfo
    velho = M.urllib.request.urlopen
    dias = [datetime.date(2024, 1, 1) + datetime.timedelta(k) for k in range(364)]
    dias = [d for d in dias if d.weekday() < 5]
    try:
        for zona, hora in (("Europe/London", 0), ("America/New_York", 0), ("America/New_York", 9), ("Asia/Tokyo", 9), ("Australia/Sydney", 10), ("America/Sao_Paulo", 10)):
            z = zoneinfo.ZoneInfo(zona)
            ts = [int(datetime.datetime(d.year, d.month, d.day, hora, 0, tzinfo=z).timestamp()) for d in dias]
            fuso = int(datetime.datetime(2026, 12, 30, tzinfo=z).utcoffset().total_seconds())
            r = dict(chart=dict(result=[dict(meta=dict(gmtoffset=fuso), timestamp=ts, indicators=dict(quote=[{k: [1.0] * len(ts) for k in ("open", "high", "low", "close")}]))]))
            M.urllib.request.urlopen = lambda *a, r=r, **k: io.StringIO(json.dumps(r))
            c = M.yahoo("X", 0, 1)
            assert [v[0] // M.DIA for v in c] == [(d - datetime.date(1970, 1, 1)).days for d in dias], (zona, hora)
    finally:
        M.urllib.request.urlopen = velho


def test_limpar():
    c = mundo(2, 1)[0][:800]
    limpo, n = M.limpar(c)
    assert n <= 4 and len(limpo) >= 799
    s = [v[:] for v in c]
    s[400] = [s[400][0]] + [x * 1.6 for x in s[400][1:]]                                   # pico que volta
    s[500][2] *= 2                                                                         # pavio absurdo
    s.insert(300, [s[299][0] + 2 * M.DIA] + s[299][1:] if (s[299][0] // M.DIA + 3) % 7 == 4 else s[299][:])
    limpo, n2 = M.limpar(s)
    assert all(v[0] != c[400][0] for v in limpo) and max(v[2] / v[4] for v in limpo) < 1.4 and n2 >= n + 2


def verediticos(k, **w):
    f = [M.um_mercado(c, CUSTO, .0001) for c in mundo(k, **w)]
    return {r: M.julgar(f, r) for r in M.REGRAS}


def test_regua(n=12):
    """Bolsa que só sobe, sem tendência nenhuma além disso, não pode aprovar quase nada; tendência de verdade tem que ser achada."""
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor() as ex:
        nada = list(ex.map(alta, range(200, 200 + n)))
        tem = list(ex.map(tende, range(500, 500 + max(6, n // 4))))
    v = lambda z, r: [x[r]["veredito"] for x in z]
    for r in M.REGRAS:
        print("  ", f"{r:11}", "sem tendência:", {x: v(nada, r).count(x) for x in set(v(nada, r))}, "certeza média", round(float(np.mean([x[r]["estudo"]["certeza"] for x in nada])), 2), "| com tendência:", {x: v(tem, r).count(x) for x in set(v(tem, r))})
    passou = sum(x[r]["veredito"] != "reprovada" for x in nada for r in M.REGRAS)
    assert passou <= max(2, .06 * n * 4), passou
    assert sum(x[r]["veredito"] != "reprovada" for x in tem for r in ("canal", "momento12m")) >= len(tem)


def alta(k):
    return verediticos(k, sobe=.09)


def tende(k):
    return verediticos(k, tendencia=.10)


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f(*([int(sys.argv[1])] if n == "test_regua" and sys.argv[1:] else [])), print("ok", n, flush=True)
