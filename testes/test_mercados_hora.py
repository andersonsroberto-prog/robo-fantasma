import lzma, os, struct, sys, tempfile, time
sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."), os.path.dirname(os.path.abspath(__file__))]
import numpy as np
import mercados_hora as X

CUSTO = X.MERCADOS["USA500IDXUSD"][2]
SEG = X.M.ms("2012-01-02")


def pregao(k, anos=2.0, vol=.0022, sobe=0.0):
    """Horas de um mercado que para das 17h às 18h e no fim de semana, com volume e agitação que muda."""
    g, out, t = np.random.default_rng(k), [], SEG
    n = int(anos * 365.25 * 24)
    ts = [SEG + i * X.H1 for i in range(n)]
    ny = [((t // X.H1) - 5 + 7) for t in ts]                                               # hora de inverno basta para o teste
    ts = [t for t, h in zip(ts, ny) if (h // 24 + 3) % 7 < 5 and h % 24 != 0]
    n = len(ts)
    e, lv = g.normal(0, .04, n), np.zeros(n)
    for i in range(1, n):
        lv[i] = .99 * lv[i - 1] + e[i]
    v = vol * np.exp(lv - .5 * lv.var())
    p = np.cumsum((g.standard_t(5, (n, 30)) / (5 / 3) ** .5 * (v / 30 ** .5)[:, None] - (v ** 2 / 60)[:, None] + sobe / 5900 / 30)).reshape(n, 30)
    a = np.concatenate([[0], p[:-1, -1]])
    q = 100 * np.exp(np.concatenate([a[:, None], p], 1))
    vol_ = g.uniform(50, 150, n)
    return [[ts[i], q[i, 0], q[i].max(), q[i].min(), q[i, -1], vol_[i]] for i in range(n)]


def test_igual_ao_original_sem_buraco():
    """Numa série sem buraco e com o dia em UTC, o pregão tem que dar exatamente as mesmas operações do código que está ao vivo."""
    from test_cacador import com_volume
    from test_repique import acaso
    s = com_volume(acaso(31, 24 * 1200, .003))
    de = s[0][0] // X.H1
    velho = X.Pregao.__init__

    def utc(self, serie):
        velho(self, serie)
        self.grupo = {24: [(v[0] // X.H1 - de) // 24 for v in serie], 4: [(v[0] // X.H1 - de) // 4 for v in serie]}
    assert s[0][0] % X.DIA == 0
    antes, X.Pregao.__init__, f = X.N.FINANC_DIA, utc, X.FINANC
    try:
        X.FINANC = antes / 1.4
        novo = X.operar(s, CUSTO)
    finally:
        X.Pregao.__init__, X.FINANC = velho, f
    b = [v[:5] for v in s]
    certo = [t for t in X.L.limite(b, 0, CUSTO, 1.5, lados=(1,)) if (t["desde"] - s[0][0]) // X.H1 + 200 < len(s)]
    assert len(certo) > 15 and [round(t["res"] / t["risco"], 9) for t in certo] == [round(t["r"], 9) for t in novo["recuo"]]
    cac = [t for t in X.C.fila(X.C.entradas(s, CUSTO, X.C.PERFEITA)) if (t["desde"] - s[0][0]) // X.H1 + 200 < len(s)]
    assert len(cac) > 5 and [round(t["res"] / t["risco"], 9) for t in cac] == [round(t["r"], 9) for t in novo["cacador"]]
    assert X.R.juntar.__module__ == "repique" and X.N.FINANC_DIA == antes


def test_dia_de_nova_york():
    s = [v for v in pregao(1, .8)]
    p = X.Pregao(s)
    d = p.juntar(p.s, 24)
    fim = [p.real[(v[0] + 24 * X.H1) // X.H1 - 1] for v in d]                               # última hora de cada dia
    horas = {(time.gmtime(t / 1000).tm_hour, time.gmtime(t / 1000).tm_wday) for t in fim[3:-3]}
    assert {w for _, w in horas} <= {0, 1, 2, 3, 4} and {h for h, _ in horas} <= {20, 21}      # 16h de Nova York, no inverno e no verão
    assert abs(len(d) - .8 * 261) < 4
    # um dia só aparece para as regras depois que a última hora dele fechou
    e = X.R.juntar
    for v in d[40:60]:
        k = (v[0] + 24 * X.H1) // X.H1
        assert v[4] == p.s[k - 1][4] and p.grupo[24][k] != p.grupo[24][k - 1]


def test_nao_ve_o_futuro():
    s = pregao(3, 2.2)
    a = X.operar(s, CUSTO)
    b = X.operar(s[:-2500], CUSTO)
    fim = s[-2500 - 260][0]
    for r in ("recuo", "cacador"):
        x, y = ([(t["t"], round(t["r"], 9)) for t in z[r] if t["t"] < fim] for z in (a, b))
        assert x == y and len(x) > 0, r


def test_leitura_da_dukascopy():
    import dukas
    with tempfile.TemporaryDirectory() as d:
        velho, dukas.PASTA = dukas.PASTA, d
        try:
            r = b"".join(struct.pack(">IIIIIf", 3600 * k, 1800100 + k, 1800200 + k, 1799900, 1800900, 0 if k == 2 else 1.5) for k in range(5))
            open(f"{d}/XAUUSD-2020-03.bi5", "wb").write(lzma.compress(r, format=lzma.FORMAT_ALONE))
            open(f"{d}/XAUUSD-2020-04.bi5", "wb").write(b"")
            s = dukas.ler("XAUUSD")
            assert [v[0] for v in s] == [X.M.ms("2020-03-01") + k * X.H1 for k in (0, 1, 3, 4)] and s[1] == [X.M.ms("2020-03-01") + X.H1, 1800.101, 1800.9, 1799.9, 1800.201, 1.5]
        finally:
            dukas.PASTA = velho


def um(k):
    return X.operar(pregao(k, 13.0, sobe=.08), CUSTO)


def test_regua(n=6):
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor() as ex:
        f = list(ex.map(um, range(700, 700 + 3 * n)))
    pr, v = X.PERIODOS["Índices"], {}
    for r in X.REGRAS:
        z = [X.julgar([t for m in f[3 * k:3 * k + 3] for t in m[r]], pr) for k in range(n)]
        d = [t["r"] - t["par"] for m in f for t in m[r] if t["par"] is not None]
        print("  ", r, "operações por grupo", z[0]["juntos"]["n"], "vereditos", {x["veredito"] for x in z}, "certeza média", round(float(np.mean([x["estudo"]["certeza"] for x in z])), 2), "vantagem", round(float(np.mean(d)), 3), "±", round(float(np.std(d) / len(d) ** .5), 3))
        assert abs(np.mean(d)) < 4 * np.std(d) / len(d) ** .5
        assert sum(x["veredito"] != "reprovada" for x in z) <= max(1, .1 * n)


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f(*([int(sys.argv[1])] if n == "test_regua" and sys.argv[1:] else [])), print("ok", n, flush=True)
