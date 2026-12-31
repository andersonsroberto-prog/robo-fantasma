"""Aprender com os erros: o inverso de tudo, a autópsia de cada perda e um Professor que estuda os erros. Escrito em 31/12/2026, antes do resultado.

Pedido do Anderson: "se todas as regras falharam, é só fazer o inverso delas ou aprender com os erros. O que errou, faltou e o que
poderia ter acertado, e corrigir a regra".

1. INVERSO. Cada regra já testada, no mesmo instante e preço, do lado contrário, de dois jeitos:
   espelho  troca as pontas: onde era stop vira alvo e onde era alvo vira stop. Acerta muito e perde o dobro quando erra
   contra   o lado contrário com stop e alvo próprios, na proporção do Anderson: alvo de 2 vezes o stop
   A taxa não inverte: ela é paga dos dois lados. Então o inverso só ganha se a regra errar a direção por mais do que a taxa.
   Cripto: as 24 de price action e o Caçador 9 e 10 (50 tentativas). Diário de outros mercados: rompimento dos dois jeitos e as três
   regras de tendência viradas, em 3 grupos (15). Uma hora em 25 mercados: Caçador e compra no recuo (4). Total: 69 tentativas.
   Régua: lucro médio com custos nos dois períodos; certeza de 95% no estudo e 80% na conferência de que o lucro não é sorte,
   por blocos de tempo inteiros; 60 e 20 operações. "Aprovada" pede 99,93% nos dois períodos juntos (5% dividido por 69).
2. AUTÓPSIA (só explica, não aprova nada): quanto foi direção e quanto foi taxa; quantos stops foram "violinada" (depois do stop o preço
   chegou ao alvo dentro do prazo); quantas perdas já tinham andado 1 risco a favor.
3. PROFESSOR. Para cada sinal das 24 regras e do Caçador (todas as notas), 28 informações do momento da decisão: tendência, esticada,
   agitação, candle, volume, quantas regras concordam, Bitcoin, as outras moedas, hora, dia, tamanho da taxa e uma que nunca usamos: o
   financiamento, que mostra se a multidão está comprada ou vendida. Dois modelos de árvores aprendem com os erros quanto renderia seguir
   e quanto renderia ir contra (1 para 2). Ele escolhe o melhor dos dois, e só entra se esperar 0,10 risco ou mais, já com a taxa.
   Estuda só o passado: para operar 2022 aprende com 2021; para 2023, com 2021 e 2022; e assim até 2025. Uma posição por moeda.
   Régua: lucro nos dois períodos (2022 a 2024 e 2025) e certeza de 95% e 80%, por blocos de 4 semanas. Uma versão só, sem regular nada
   depois de ver. Se passar, prova final em 2026.
"""
import json
import os
import sys
import time

import numpy as np

import cacador as C
import priceaction as P
import repique as R
import repique_limite as L

AQUI, H1, DIA = P.AQUI, P.H1, P.DIA
TENTATIVAS, MARGEM = 69, .10
ANO_DE = lambda t: time.gmtime(t / 1000).tm_year


# ---- a conta de um lado qualquer
def levar(p, i, e, ds, da, prazo, custo, rompendo=False):
    """Compra (no gráfico já virado para o lado) em `e`, stop a ds e alvo a da. Resultado em stops (ds), como em priceaction.levar."""
    tl, tm, es, em = custo
    e += abs(e) * (es if rompendo else em)
    stop, alvo, fim = e - ds, e + da, i + prazo
    s, b = p.l[i:fim] <= stop, p.h[i:fim] >= alvo
    ks, kb = int(s.argmax()) if s.any() else prazo, int(b.argmax()) if b.any() else prazo
    if ks <= kb and ks < prazo:
        j, motivo = i + ks, "stop"
        sai = min(p.o[j], stop) if ks else stop
        sai, taxa = sai - abs(sai) * es, tm
    elif kb < prazo:
        j, motivo, sai, taxa = i + kb, "alvo", alvo, tl
    else:
        j, motivo, sai, taxa = fim, "prazo", p.o[fim] - abs(p.o[fim]) * em, tm
    gasto = abs(e) * tm + abs(sai) * taxa + (abs(e) * P.FINANC_DIA * (j - i) / 24 if any(custo) else 0)
    return (sai - e - gasto) / ds, j, motivo


ZERO = (0, 0, 0, 0)


def tres(p, q, j, e, dist, prazo, custo, rompendo):
    """O original, o espelho e o contra da mesma entrada. `p` é o lado do sinal e `q` o contrário."""
    r, sai, motivo = levar(p, j, e, dist, 2 * dist, prazo, custo, rompendo)
    bruto = levar(p, j, e, dist, 2 * dist, prazo, ZERO)[0]
    x, saix, _ = levar(q, j, -e, 2 * dist, dist, prazo, custo)
    c, saic, _ = levar(q, j, -e, dist, 2 * dist, prazo, custo)
    ate = p.h[j:sai]
    andou = float((ate.max() - e) / dist) if len(ate) else 0.0
    volta = motivo == "stop" and bool((p.h[sai + 1:j + prazo] >= e + 2 * dist).any())
    return dict(r=r, bruto=bruto, espelho=x, contra=c, motivo=motivo, andou=andou, volta=volta), sai, saix, saic


# ---- sinais das 24 regras, com o retrato do momento
def juntar_volume(s, horas):
    g = {}
    for v in s:
        k = v[0] - v[0] % (horas * H1)
        g[k] = g.get(k, 0.0) + (v[5] if len(v) > 5 else 0.0)
    return g


RETRATO = ["estrutura", "esticado_ema", "inclinacao_ema", "lugar_20", "lugar_100", "andou_5", "andou_20", "andou_60", "corpo", "tamanho", "agitacao", "oscilacao_pct", "stop", "taxa",
           "concordam", "discordam", "btc_estrutura", "btc_andou", "outras", "financ", "financ_mercado", "volume", "hora", "semana", "lado", "regra", "grafico", "nota"]


def retratar(v, i, vol):
    """O que se sabia no fechamento do candle i, do ponto de vista do lado do sinal."""
    a, f = v.a[i], v.c[i]
    faixa = lambda n: (f - v.l[max(0, i - n + 1):i + 1].min()) / max(1e-12, v.h[max(0, i - n + 1):i + 1].max() - v.l[max(0, i - n + 1):i + 1].min())
    volta = lambda n: (f - v.c[i - n]) / a if i >= n else np.nan
    m = np.nanmean(v.a[max(14, i - 99):i + 1])
    vm = vol[max(0, i - 19):i + 1].mean()
    return [v.estr[i], (f - v.ema[i]) / a, (v.ema[i] - v.ema[i - 5]) / a, faixa(20), faixa(100), volta(5), volta(20), volta(60), (f - v.o[i]) / max(1e-12, v.h[i] - v.l[i]), (v.h[i] - v.l[i]) / a, a / m,
            100 * a / abs(f)], (vol[i] / vm if vm > 0 else np.nan)


def colher(nome_ativo, s, custo, financ=None):
    """Todas as operações das 24 regras e do Caçador num ativo, com original, espelho, contra e retrato (sem o que depende das outras moedas)."""
    ops = []
    lados = {l: P.Serie(s, l) for l in (1, -1)}
    vistos = {}                                                        # {(grafico, lado): [(hora em que se soube, regra)]}
    guarda = []
    for g, (graf, (horas, prazo, _)) in enumerate(P.GRAFICOS.items()):
        c = R.juntar(s, horas)
        if len(c) < 120:
            continue
        vm = juntar_volume(s, horas)
        vol = np.array([vm.get(x[0], 0.0) for x in c])
        for lado in (1, -1):
            p, q, v = lados[lado], lados[-lado], P.Leitura(c, lado)
            onde = np.searchsorted(p.t, v.t + horas * H1)
            figs = {k: x for k, x in P.figuras(v).items() if k in P.NOMES}
            vistos[graf, lado] = sorted((int(x[0]), n) for n, fs in figs.items() for x in fs)
            for nome, fs in figs.items():
                livre = 0
                for i, ordem, stop, vale in fs:
                    k, A = int(onde[i]), v.a[i]
                    if k < livre or k >= p.n or p.t[k] != v.t[i] + horas * H1 or not (x := P.entrar(p, k, ordem, stop, vale * horas)):
                        continue
                    j, e = x
                    dist = max(e - stop, A)
                    if dist > 4 * A or j + prazo >= p.n:
                        continue
                    d, sai, saix, saic = tres(p, q, j, e, dist, prazo, custo, ordem is not None)
                    livre = sai + 1
                    if i < 100:
                        continue
                    ret, vr = retratar(v, i, vol)
                    guarda.append((graf, lado, i, nome))
                    ops.append(dict(d, ativo=nome_ativo, regra=nome, graf=graf, lado=lado, sinal=int(v.t[i] + horas * H1), t=int(p.t[j]), ate=int(p.t[sai]), ate_contra=int(p.t[min(saic, p.n - 1)]),
                                    ret=ret + [dist / A, (abs(e) * (2 * custo[1] + custo[3])) / dist], vr=vr, nota=np.nan))
    import bisect
    for t, (graf, lado, i, nome) in zip(ops, guarda):
        for z, l in (("concordam", lado), ("discordam", -lado)):
            v = vistos.get((graf, l), [])
            t[z] = len({n for _, n in v[bisect.bisect_left(v, (i - 3, "")):bisect.bisect_right(v, (i, "~"))]} - ({nome} if l == lado else set()))
    # o Caçador, no gráfico de 1 hora
    if len(s[0]) > 5:
        vol = np.array([x[5] for x in s])
        leit = {l: P.Leitura(s, l) for l in (1, -1)}
        ix = {x[0]: k for k, x in enumerate(s)}
        for o in C.entradas(s, custo):
            i, x, dist = ix[o["sinal"]], o["lado"], o["risco"] / o["qtd"]
            if i < 100 or i + 1 + 170 >= len(s):
                continue
            e = s[i + 1][1]
            d, sai, saix, saic = tres(lados[x], lados[-x], i + 1, x * e, dist, 7 * 24, custo, False)
            ret, vr = retratar(leit[x], i, vol)
            A = leit[x].a[i]
            ops.append(dict(d, ativo=nome_ativo, regra="cacador", graf="1 hora", lado=x, sinal=o["sinal"] + H1, t=o["desde"], ate=int(s[sai][0]), ate_contra=int(s[saic][0]),
                            ret=ret + [dist / A, (e * (2 * custo[1] + custo[3])) / dist], vr=vr, concordam=np.nan, discordam=np.nan, nota=o["nota"]))
    f = np.array(financ or [], dtype=float).reshape(-1, 2)
    if len(f):
        soma = np.concatenate([[0], np.cumsum(f[:, 1])])
        for t in ops:
            b, a = np.searchsorted(f[:, 0], t["sinal"], side="right"), np.searchsorted(f[:, 0], t["sinal"] - 7 * DIA, side="right")
            t["fin"] = (soma[b] - soma[a]) * 365 / 7 if b - a >= 15 else np.nan
    return ops


def contexto(ops, base, fin=None):
    """Completa o retrato com o Bitcoin, as outras moedas e o financiamento, só com candles de 4 horas já fechados."""
    btc = P.Leitura(R.juntar(base["BTC"], 4), 1)
    tb = btc.t + 4 * H1
    alta = {}
    for m, s in base.items():
        c = R.juntar(s, 4)
        for i in range(20, len(c)):
            alta.setdefault(c[i][0] + 4 * H1, []).append(c[i][4] > c[i - 20][4])
    ts = np.array(sorted(alta))
    larg = np.array([np.mean(alta[t]) for t in ts])
    dias = {}                                                           # {dia: financiamento da moeda do meio, em 7 dias, na abertura do dia}
    for f in (fin or {}).values():
        f = np.array(f, dtype=float).reshape(-1, 2)
        if not len(f):
            continue
        soma, d = np.concatenate([[0], np.cumsum(f[:, 1])]), np.arange(int(f[0, 0]) // DIA + 8, int(f[-1, 0]) // DIA + 2)
        y = soma[np.searchsorted(f[:, 0], d * DIA, side="right")] - soma[np.searchsorted(f[:, 0], (d - 7) * DIA, side="right")]
        for k, v in zip(d.tolist(), y):
            dias.setdefault(k, []).append(v * 365 / 7)
    dias = {k: float(np.median(v)) for k, v in dias.items()}
    regras = {n: k for k, n in enumerate(list(P.NOMES) + ["cacador"])}
    graf = {"1 hora": 0, "4 horas": 1, "1 dia": 2}
    for t in ops:
        l, i, k = t["lado"], np.searchsorted(tb, t["sinal"], side="right") - 1, np.searchsorted(ts, t["sinal"], side="right") - 1
        d = t["sinal"] // DIA
        t["x"] = t["ret"] + [t["concordam"], t["discordam"], l * btc.estr[i] if i >= 0 else np.nan, l * (btc.c[i] - btc.c[i - 20]) / btc.a[i] if i >= 34 else np.nan,
                             l * (2 * larg[k] - 1) if k >= 0 else np.nan, l * t.get("fin", np.nan), l * dias.get(d, np.nan), t["vr"], (t["sinal"] // H1) % 24, (d + 3) % 7, l, regras[t["regra"]], graf[t["graf"]], t["nota"]]
    return ops


# ---- régua do lucro
def certeza(r, t, dias, vezes=20000, semente=7):
    """Chance de o lucro médio ser de verdade, trocando o sinal de blocos inteiros de tempo."""
    b = {}
    for x, k in zip(r, t):
        b[k // (dias * DIA)] = b.get(k // (dias * DIA), 0) + x
    if len(b) < 8:
        return 0.0
    w = np.array(list(b.values()))
    s = (np.random.default_rng(semente).integers(0, 2, (vezes, len(w))) * 2 - 1) @ w
    return float((s < w.sum()).mean() + (s == w.sum()).mean() / 2)


def linha(r):
    r = np.asarray(r, dtype=float)
    return dict(n=len(r), acerto=round(float((r > 0).mean()), 3), media=round(float(r.mean()), 3), soma=round(float(r.sum()), 1)) if len(r) else dict(n=0)


def julgar(ops, campo, periodos, dias, tentativas=TENTATIVAS):
    z = {}
    for n, a, b in list(periodos) + [("juntos", periodos[0][1], periodos[-1][2])]:
        x = [t for t in ops if a <= t["t"] < b]
        z[n] = linha([t[campo] for t in x])
        z[n]["certeza"] = round(certeza([t[campo] for t in x], [t["t"] for t in x], dias), 4) if x else 0.0
    e, c = z[periodos[0][0]], z[periodos[1][0]]
    ok = e["n"] >= 60 and c["n"] >= 20 and e["media"] > 0 and c["media"] > 0 and e["certeza"] >= .95 and c["certeza"] >= .80
    z["veredito"] = "aprovada" if ok and z["juntos"]["certeza"] >= 1 - .05 / tentativas else "candidata" if ok else "reprovada"
    return z


def sem_sobrepor(ops):
    """Uma por vez por ativo, na ordem do tempo."""
    out, livre = [], {}
    for t in sorted(ops, key=lambda t: t["t"]):
        if t["t"] >= livre.get(t["ativo"], 0):
            out.append(t)
            livre[t["ativo"]] = t["ate"] + H1
    return out


# ---- autópsia
def autopsia(ops):
    r, b = np.array([t["r"] for t in ops]), np.array([t["bruto"] for t in ops])
    perdas = [t for t in ops if t["r"] <= 0]
    stops = [t for t in ops if t["motivo"] == "stop"]
    return dict(n=len(ops), media=round(float(r.mean()), 3), direcao=round(float(b.mean()), 3), taxa=round(float((b - r).mean()), 3), acerto=round(float((r > 0).mean()), 3), violinada=round(float(np.mean([t["volta"] for t in stops])), 3) if stops else None,
                andou_1=round(float(np.mean([t["andou"] >= 1 for t in perdas])), 3) if perdas else None, nunca_andou=round(float(np.mean([t["andou"] < .3 for t in perdas])), 3) if perdas else None,
                prazo=round(float(np.mean([t["motivo"] == "prazo" for t in ops])), 3), espelho=round(float(np.mean([t["espelho"] for t in ops])), 3), contra=round(float(np.mean([t["contra"] for t in ops])), 3))


# ---- o Professor
def modelo():
    from sklearn.ensemble import HistGradientBoostingRegressor
    return HistGradientBoostingRegressor(max_iter=200, learning_rate=.03, max_depth=4, min_samples_leaf=400, l2_regularization=10, early_stopping=False, random_state=0)


def professor(ops, anos=(2022, 2023, 2024, 2025)):
    """Em cada ano, estuda só o que já tinha terminado antes dele. Devolve as entradas escolhidas e os modelos."""
    ops = sorted(ops, key=lambda t: t["t"])
    X = np.array([t["x"] for t in ops], dtype=float)
    X[:, ~np.isfinite(X).any(0)] = 0                                    # informação que não existe para ninguém (só nos mercados inventados)
    ys, yc = (np.clip([t[k] for t in ops], -1.5, 2.2) for k in ("r", "contra"))
    t0, fim = np.array([t["t"] for t in ops]), np.array([max(t["ate"], t["ate_contra"]) for t in ops])
    ano = np.array([ANO_DE(x) for x in t0])
    out, ms_ = [], {}
    for a in anos:
        corte = int(np.datetime64(f"{a}-01-01").astype("datetime64[ms]").astype(np.int64))
        tr, te = fim < corte, ano == a
        if tr.sum() < 3000 or not te.any():
            continue
        m = [modelo().fit(X[tr], y[tr]) for y in (ys, yc)]
        ms_[a] = m
        ps, pc = (k.predict(X[te]) for k in m)
        for t, s, c in zip([ops[k] for k in np.nonzero(te)[0]], ps, pc):
            if max(s, c) >= MARGEM:
                segue = s >= c
                out.append(dict(t, escolha="segue" if segue else "contra", espera=float(max(s, c)), rp=t["r"] if segue else t["contra"], ate=t["ate"] if segue else t["ate_contra"]))
    return sem_sobrepor(out), ms_, X, ys, yc, ano


def perguntas(ops):
    """O que separava acerto de erro, uma informação de cada vez: metade de cima contra metade de baixo, no estudo e em 2025."""
    X, r, a = np.array([t["x"] for t in ops], dtype=float), np.array([t["r"] for t in ops]), np.array([ANO_DE(t["t"]) for t in ops])
    out = []
    for k, n in enumerate(RETRATO):
        if n in ("regra", "nota", "hora", "semana"):
            continue
        x = X[:, k]
        ok = np.isfinite(x)
        m = np.median(x[ok & (a < 2025)])
        z = []
        for sel in (a < 2025, a == 2025):
            hi, lo = ok & sel & (x > m), ok & sel & (x <= m)
            z.append((float(r[hi].mean() - r[lo].mean()), float(r[hi].mean()), float(r[lo].mean()), int(hi.sum()), int(lo.sum())) if hi.sum() > 200 and lo.sum() > 200 else None)
        if all(z):
            out.append(dict(info=n, corte=round(float(m), 3), estudo=[round(v, 3) for v in z[0][:3]], conferencia=[round(v, 3) for v in z[1][:3]]))
    return sorted(out, key=lambda t: -abs(t["estudo"][0]))


# ---- programas
def cripto():
    from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
    import financiamento as F
    import okx
    from cacador_teste import MAIS
    from pesquisa import ler_com_limite
    t0, ate, moedas = time.time(), F.ms(2026), okx.MOEDAS + MAIS
    pr = [("estudo", F.ms(2021), F.ms(2025)), ("conferencia", F.ms(2025), ate)]
    meses = [f"{y}-{m:02d}" for y in range(2020, 2026) for m in range(1, 13) if (y, m) >= (2020, 11)]
    with ThreadPoolExecutor(6) as ex:
        fin = dict(zip(moedas, ex.map(lambda m: [(F.tempo(x[0]), float(x[2])) for k in meses for x in F.linhas(F.VISAO + f"futures/um/monthly/fundingRate/{m}USDT/{m}USDT-fundingRate-{k}.zip")], moedas)))
        print({m: len(v) for m, v in fin.items()}, "pagamentos de financiamento", flush=True)
        base = dict(zip(moedas, ex.map(lambda m: okx.candles(m, F.ms(2020, 11), ate, ler_com_limite, "1H", 0, True), moedas)))
    base = {m: s for m, s in base.items() if len(s) > 24 * 200}
    print(len(base), "moedas", f"{(time.time() - t0) / 60:.0f} min", flush=True)
    with ProcessPoolExecutor() as ex:
        partes = list(ex.map(colher, base, base.values(), [L.CUSTOS["Cripto, Bybit"]] * len(base), [fin[m] for m in base]))
    analisar([t for x in partes for t in x if t["t"] >= pr[0][1]], base, pr, fin=fin)


def analisar(ops, base, pr, arquivo="erros.json", fin=None):
    ops = contexto(ops, base, fin)
    print(len(ops), "operações", flush=True)
    inv, aut = {}, {}
    grupos = {f"{n}|{g}": [t for t in ops if t["regra"] == n and t["graf"] == g] for g in P.GRAFICOS for n in P.NOMES}
    grupos["cacador|1 hora"] = sem_sobrepor([t for t in ops if t["regra"] == "cacador" and t["nota"] >= 9])
    for k, x in grupos.items():
        dias = 28 if k.endswith("1 dia") else 7
        aut[k] = autopsia(x)
        inv[k] = {c: julgar(x, c, pr, dias) for c in ("espelho", "contra")}
        print("INVERSO", f"{k:20}", {c: (z["veredito"], z["estudo"]["media"], z["estudo"]["certeza"], z["conferencia"]["media"], z["conferencia"]["certeza"], z["juntos"]["acerto"]) for c, z in inv[k].items()}, "| original", aut[k]["media"], flush=True)
    aut["todas"] = autopsia([t for t in ops if t["regra"] != "cacador"])
    aut["cacador, todas as notas"] = autopsia([t for t in ops if t["regra"] == "cacador"])
    for k, z in aut.items():
        print("AUTÓPSIA", f"{k:24}", z, flush=True)
    per = perguntas(ops)
    for z in per:
        print("PERGUNTA", z, flush=True)
    esc, ms_, X, ys, yc, ano = professor(ops)
    pp = [("estudo", int(np.datetime64("2022-01-01").astype("datetime64[ms]").astype(np.int64)), pr[0][2]), pr[1]]
    for t in esc:
        t["r_final"] = t["rp"]
    z = julgar(esc, "r_final", pp, 28, 1) if esc else dict(veredito="reprovada", estudo=dict(n=0), conferencia=dict(n=0), juntos=dict(n=0))
    z["anos"] = {a: linha([t["rp"] for t in esc if ANO_DE(t["t"]) == a]) for a in (2022, 2023, 2024, 2025)}
    z["escolhas"] = {e: linha([t["rp"] for t in esc if t["escolha"] == e]) for e in ("segue", "contra")}
    z["graficos"] = {g: linha([t["rp"] for t in esc if t["graf"] == g]) for g in ("1 hora", "4 horas", "1 dia")}
    z["esperava"] = round(float(np.mean([t["espera"] for t in esc])), 3) if esc else None
    # quanto ele acertou no que estudou, para mostrar a diferença entre decorar e aprender
    if ms_:
        a = max(ms_)
        tr = ano < a
        ps, pc = (m.predict(X[tr]) for m in ms_[a])
        pega = np.maximum(ps, pc) >= MARGEM
        z["no_que_estudou"] = linha(np.where(ps >= pc, ys[tr], yc[tr])[pega])
        te = ano == a
        g, imp = np.random.default_rng(0), {}
        certo = [float(np.corrcoef(m.predict(X[te]), y[te])[0, 1]) for m, y in zip(ms_[a], (ys, yc))]
        for k, n in enumerate(RETRATO):
            Z = X[te].copy()
            Z[:, k] = g.permutation(Z[:, k])
            imp[n] = round(float(np.mean([c - np.corrcoef(m.predict(Z), y[te])[0, 1] for m, y, c in zip(ms_[a], (ys, yc), certo)])), 4)
        z["previsao_x_real"] = [round(c, 3) for c in certo]
        z["pesou"] = dict(sorted(imp.items(), key=lambda x: -x[1])[:8])
    for k, v in z.items():
        print("PROFESSOR", k, v, flush=True)
    with open(os.path.join(AQUI, "docs", arquivo), "w", encoding="utf-8") as f:
        json.dump(dict(feito=int(time.time() * 1000), operacoes=len(ops), nomes=dict(P.NOMES, cacador="Caçador, notas 9 e 10"), inverso=inv, autopsia=aut, perguntas=per, professor=z, tentativas=TENTATIVAS), f, ensure_ascii=False)
    return inv, z


def diario():
    """O inverso nas regras diárias de índices, matérias-primas e moedas."""
    import mercados as M
    out, juntos = {}, {}
    for grupo, lista in M.GRUPOS.items():
        for cod, nome, spread, com in lista:
            c, _ = M.limpar(M.yahoo(cod, M.ms("2003-06-01"), M.PERIODOS[-1][2]))
            cu, f = M.custo_de(c, spread, com), M.FINANC[grupo]
            for r in ("canal", "momento28", "momento12m"):
                juntos.setdefault((r, "contra", grupo), []).extend(M.segurar(c, -M.alvos(c, r), cu, f)[0])
            for t in rompimento_diario(c, cu, f, M.ROMPE):
                juntos.setdefault(("rompimento", "espelho", grupo), []).append(dict(t, r=t["espelho"]))
                juntos.setdefault(("rompimento", "contra", grupo), []).append(dict(t, r=t["contra"]))
            time.sleep(.5)
    for (r, tipo, g), x in juntos.items():
        z = out[f"{r}|{tipo}|{g}"] = julgar(x, "r", M.PERIODOS, 28)
        print("DIÁRIO", f"{r:11}{tipo:8}{g:16}", z["veredito"], {k: z[k] for k in ("estudo", "conferencia")}, flush=True)
    with open(os.path.join(AQUI, "docs", "erros_diario.json"), "w", encoding="utf-8") as f:
        json.dump(dict(feito=int(time.time() * 1000), inverso=out), f, ensure_ascii=False)


def rompimento_diario(c, custo, financ, quais):
    ops, antes = [], P.FINANC_DIA
    P.FINANC_DIA = financ * 24 * 1.4
    try:
        for lado in (1, -1):
            v, q = P.Leitura(c, lado), P.Serie(c, -lado)
            for nome, fs in P.figuras(v).items():
                livre = 0
                for i, ordem, stop, vale in fs if nome in quais else []:
                    if i + 1 < livre or i + 1 >= v.n or not (x := P.entrar(v, i + 1, ordem, stop, vale)):
                        continue
                    j, e = x
                    dist = max(e - stop, v.a[i])
                    if dist > 4 * v.a[i] or j + 30 >= v.n:
                        continue
                    d, sai, _, _ = tres(v, q, j, e, dist, 30, custo, ordem is not None)
                    livre = sai + 1
                    ops.append(dict(d, regra=nome, lado=lado, t=int(v.t[j])))
    finally:
        P.FINANC_DIA = antes
    return ops


def hora():
    """O inverso do Caçador e da compra no recuo em 25 mercados, no gráfico de 1 hora."""
    from concurrent.futures import ProcessPoolExecutor
    import cacador_mundo as W
    import dukas
    import mercados_hora as H
    pr, base = H.PERIODOS["Índices"], {}
    for cod, (nome, _, cu) in {**W.MERCADOS, **{k: v for k, v in H.MERCADOS.items() if v[1] == "Índices"}}.items():
        s = [v for v in dukas.ler(cod) if v[0] < pr[-1][2]]
        if len(s) > 24 * 260:
            base[cod] = (s, cu)
    print(len(base), "mercados", flush=True)
    with ProcessPoolExecutor() as ex:
        partes = list(ex.map(inverso_hora, *zip(*base.values())))
    out = {}
    for r in ("cacador", "recuo"):
        for tipo in ("espelho", "contra"):
            x = [t for p in partes for t in p[r]]
            z = out[f"{r}|{tipo}"] = julgar(x, tipo, pr, 7)
            print("HORA", f"{r:9}{tipo:8}", z["veredito"], {k: z[k] for k in ("estudo", "conferencia")}, "| original", linha([t["r"] for t in x if pr[0][1] <= t["t"] < pr[-1][2]]), flush=True)
    with open(os.path.join(AQUI, "docs", "erros_hora.json"), "w", encoding="utf-8") as f:
        json.dump(dict(feito=int(time.time() * 1000), inverso=out, mercados=len(base)), f, ensure_ascii=False)


def inverso_hora(serie, custo):
    import mercados_hora as H
    p = H.Pregao(serie)
    antes, financ = R.juntar, H.N.FINANC_DIA
    R.juntar, H.N.FINANC_DIA = p.juntar, H.FINANC * 1.4
    try:
        s = [v[:5] for v in p.s]
        out = {}
        for nome, ops in (("cacador", C.fila(C.entradas(p.s, custo, C.PERFEITA))), ("recuo", L.limite(s, 0, custo, 1.5, lados=(1,)))):
            out[nome] = []
            for t in ops:
                i, x, d = t["desde"] // H1, t["lado"], t["risco"] / t["qtd"]
                if i + 200 >= len(s):
                    continue
                lim = nome == "recuo"
                e = t["entrada"] if lim else s[i][1]
                a, b = (L.posicao(s, i, x, -x, e, d * m, custo, limite=lim, razao=2 / m ** 2) for m in (2, 1))
                out[nome].append(dict(t=int(p.real[i]), r=t["res"] / t["risco"], espelho=a["res"] / a["risco"], contra=b["res"] / b["risco"]))
        return out
    finally:
        R.juntar, H.N.FINANC_DIA = antes, financ


if __name__ == "__main__":
    dict(cripto=cripto, diario=diario, hora=hora)[sys.argv[1]]()
