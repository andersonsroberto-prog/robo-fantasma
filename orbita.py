"""Órbita 60: 60 robôs em conta fantasma. São 12 regras em 5 moedas, com preço real do perpétuo da OKX.

As ideias das 12 regras vêm do projeto Órbita 60 do Anderson. O que mudou aqui:
  - custo de perpétuo (0,05% por ordem) em vez de 0,25%, com escorregão pior na saída por stop
  - o robô recusa a operação quando a taxa de ida e volta passa de 10% da distância do stop
  - decisão e execução no mesmo mercado
  - cada robô tem a própria conta e vai para a oficina se cair 20% do topo
  - cada operação tem uma gêmea com o lado sorteado, para medir quanto do resultado é sorte

Tudo é recalculado do zero a partir dos candles fechados. Não existe ordem nem chave neste arquivo.
"""
import bisect
import json
import math
import os
import sys
import time
from dataclasses import dataclass

import okx
from motor import DIA, sorteio

AQUI = os.path.dirname(os.path.abspath(__file__))
H1 = 3600 * 1000
MOEDAS = ["BTC", "ETH", "SOL", "XRP", "LTC"]
TEMPOS = [("1 hora", 60), ("2 horas", 120), ("4 horas", 240), ("1 dia", 1440)]
AQUECE = 60                 # candles antes do primeiro sinal
META_DIAS = 90


@dataclass(frozen=True)
class Config:
    capital: float = 1000.0
    risco: float = 0.01               # até 1% da conta do robô por operação
    taxa: float = 0.0005
    escorregao: float = 0.0002
    escorregao_stop: float = 0.0010
    custo_max: float = 0.10
    stop_min: float = 0.003
    trava_total: float = 0.20
    pausa: int = 2                    # candles de descanso depois de sair


C = Config()
# nome, tipo, o que procura, stop em ATR, alvo em ATR, máximo de candles na posição
REGRAS = [
    ("Vetor", "Tendência por médias", "Segue a média rápida quando ela se afasta da lenta.", 1.6, 3.0, 18),
    ("Horizonte", "Rompimento", "Entra quando o preço passa a máxima ou a mínima dos 18 candles anteriores.", 1.7, 3.6, 24),
    ("Ímpeto", "Aceleração", "Entra quando seis candles andam mais do que o normal.", 1.4, 2.6, 12),
    ("Maré", "Volta do exagero", "Compra depois de queda forte e vende depois de alta forte, pelo RSI.", 1.4, 2.0, 10),
    ("Delta", "Volta à média", "Aposta na volta quando o preço se afasta demais da média de 20.", 1.6, 2.2, 14),
    ("Prisma", "Virada no extremo", "Procura reação perto da máxima ou da mínima de 14 candles.", 1.2, 2.0, 9),
    ("Pulso", "Candle forte com volume", "Segue um candle grande com volume acima do normal.", 1.6, 3.0, 14),
    ("Eco", "Recuo na tendência", "Espera o preço tocar a média curta e voltar a favor da tendência.", 1.3, 2.5, 16),
    ("Fóton", "Saída do aperto", "Espera o preço ficar quieto e segue o lado em que ele escapa.", 1.4, 3.1, 16),
    ("Pivô", "Falso rompimento", "Entra contra um rompimento que não se sustenta.", 1.2, 2.1, 12),
    ("Farol", "Engolfo", "Segue o candle que engole o anterior no sentido contrário.", 1.4, 2.3, 10),
    ("Eixo", "Volta ao preço médio", "Aposta na volta quando o preço se afasta do médio ponderado por volume.", 1.5, 2.1, 14),
]


def _media(a):
    return sum(a) / len(a)


def _desvio(a):
    m = sum(a) / len(a)
    return math.sqrt(sum((x - m) ** 2 for x in a) / len(a))


def sinais(velas):
    """Para cada candle fechado: ([lado de cada uma das 12 regras], ATR). Só olha para trás."""
    n = len(velas)
    ab, mx, mn, fe, vo = ([v[k] for v in velas] for k in (1, 2, 3, 4, 5))
    alc = [mx[0] - mn[0]] + [max(mx[i] - mn[i], abs(mx[i] - fe[i - 1]), abs(mn[i] - fe[i - 1])) for i in range(1, n)]
    e8 = e22 = e34 = fe[0] if n else 0
    out = []
    for i in range(n):
        c = fe[i]
        e8 += 2 / 9 * (c - e8)
        e22 += 2 / 23 * (c - e22)
        e34 += 2 / 35 * (c - e34)
        if i < AQUECE - 1:
            out.append(None)
            continue
        o, h, l, ant = ab[i], mx[i], mn[i], fe[i - 1]
        atr = max(_media(alc[i - 13:i + 1]), c * 1e-4)
        amp = h - l
        dif = [fe[k] - fe[k - 1] for k in range(i - 11, i + 1)]
        sobe, desce = sum(x for x in dif if x > 0), -sum(x for x in dif if x < 0)
        rsi = 100 * sobe / (sobe + desce) if sobe + desce else 50
        j20 = fe[i - 19:i + 1]
        m20, d20 = _media(j20), _desvio(j20)
        a14, b14 = max(mx[i - 13:i + 1]), min(mn[i - 13:i + 1])
        k14 = 100 * (c - b14) / max(1e-12, a14 - b14)
        a18, b18, a6, b6 = max(mx[i - 18:i]), min(mn[i - 18:i]), max(mx[i - 6:i]), min(mn[i - 6:i])
        roc = c / fe[i - 6] - 1
        forte = vo[i] > 1.3 * _media(vo[i - 16:i]) and amp > 1.2 * _media(alc[i - 10:i])
        aperto = _desvio(fe[i - 8:i]) < 0.78 * _desvio(fe[i - 24:i])
        vol = sum(vo[i - 19:i + 1])
        pmv = sum((mx[k] + mn[k] + fe[k]) / 3 * vo[k] for k in range(i - 19, i + 1)) / vol if vol else c
        o1, c1 = ab[i - 1], ant
        pares = (
            (e8 > e22 + .18 * atr and c > e8, e8 < e22 - .18 * atr and c < e8),
            (c > a18, c < b18),
            (roc > 1.25 * atr / c and c > ant, roc < -1.25 * atr / c and c < ant),
            (rsi < 32, rsi > 68),
            (c < m20 - 1.65 * d20, c > m20 + 1.65 * d20),
            (k14 < 24 and c > o, k14 > 76 and c < o),
            (forte and c > o + .45 * amp, forte and c < o - .45 * amp),
            (e8 > e34 and l <= e8 and c > e8 and c > o, e8 < e34 and h >= e8 and c < e8 and c < o),
            (aperto and c > a6, aperto and c < b6),
            (l < b6 and c > b6 and c > o, h > a6 and c < a6 and c < o),
            (c1 < o1 and o <= c1 and c >= o1 and c - o > .35 * atr, c1 > o1 and o >= c1 and c <= o1 and o - c > .35 * atr),
            (vol > 0 and c < pmv - 1.25 * atr and c > ant, vol > 0 and c > pmv + 1.25 * atr and c < ant),
        )
        out.append(([1 if a else -1 if b else 0 for a, b in pares], atr))
    return out


def simular(base, i, lado, dist, razao, t_fim, c=C):
    """Entra na abertura da hora i. Sai no stop, no alvo ou na abertura da hora `t_fim`.

    A decisão usa o candle da regra (até 1 dia), mas stop e alvo são conferidos hora a hora.
    """
    e = base[i][1] * (1 + lado * c.escorregao)
    stop, alvo = e - lado * dist, e + lado * dist * razao
    qtd = min(c.capital * c.risco / dist, c.capital / e)
    t = dict(lado=lado, entrada=e, stop=stop, alvo=alvo, qtd=qtd, desde=base[i][0])
    for j in range(i, len(base)):
        ts, o, h, l = base[j][:4]
        if t_fim is not None and ts >= t_fim:
            x, motivo = o * (1 - lado * c.escorregao), "prazo"
        elif lado * (o - stop) <= 0 and j > i:                       # abriu além do stop: sai no preço pior
            x, motivo = o * (1 - lado * c.escorregao_stop), "stop"
        elif (l if lado > 0 else h) * lado <= stop * lado:           # stop e alvo na mesma hora: vale o stop
            x, motivo = stop * (1 - lado * c.escorregao_stop), "stop"
        elif (h if lado > 0 else l) * lado >= alvo * lado:
            x, motivo = alvo, "alvo"
        else:
            continue
        custo = qtd * (e + x) * c.taxa
        t.update(saida=x, ate=ts, fim=ts + (0 if motivo == "prazo" else H1), motivo=motivo, custo=custo, res=qtd * lado * (x - e) - custo)
        return t
    return t                                                         # continua aberta


def operar(velas, sin, r, passo, inicio, base=None, c=C, travar=True, rotulo=""):
    """A vida de um robô desde `inicio`. Devolve operações, gêmeas sorteadas, posição e situação."""
    _, _, _, m_stop, m_alvo, prazo = REGRAS[r]
    base = velas if base is None else base
    onde = {v[0]: k for k, v in enumerate(base)}
    n, ops, gem, tempos = len(velas), [], [], [v[0] for v in velas]
    pos = pend = None
    soma = topo = 0.0
    recusas, ultima_recusa, estado, saindo = 0, None, "procurando", False
    i = max(AQUECE - 1, bisect.bisect_left(tempos, inicio - passo))
    while i < n:
        s, atr = sin[i][0][r], sin[i][1]
        if travar and soma - topo <= -c.trava_total * c.capital:
            estado = "oficina"
            break
        if not s:
            i += 1
            continue
        p = velas[i][4]
        dist = max(atr * m_stop, p * c.stop_min)
        if 2 * c.taxa * p > c.custo_max * dist:
            recusas, ultima_recusa = recusas + 1, i
            i += 1
            continue
        k0 = onde.get(tempos[i] + passo)
        if k0 is None:
            if i + 1 >= n:
                pend = dict(lado=s, dist=dist, alvo=dist * m_alvo / m_stop)
                break
            i += 1                                                   # falha na sequência de preços
            continue
        t_fim = next((tempos[k] + passo for k in range(i + 1, min(n, i + 1 + prazo)) if sin[k][0][r] == -s or k - i >= prazo), None)
        t, o = (simular(base, k0, x, dist, m_alvo / m_stop, t_fim, c) for x in (s, -s))
        gem.append(t if sorteio(f"{rotulo}{REGRAS[r][0]}|{tempos[i]}") < .5 else o)
        t["oposto"] = o.get("res")
        if "res" not in t:
            pos, saindo = t, t_fim is not None
            break
        ops.append(t)
        soma += t["res"]
        topo = max(topo, soma)
        i = bisect.bisect_right(tempos, t["ate"]) - 1 + c.pausa
        if t["ate"] >= tempos[-1] + passo:                           # saiu dentro do candle que ainda está aberto
            i = n + 1
    if estado != "oficina":
        estado = ("saindo" if saindo else "comprado" if pos["lado"] > 0 else "vendido") if pos else "entrando" if pend \
            else "pausa" if ops and i > n else "segurou" if ultima_recusa == n - 1 else "procurando"
    return dict(ops=ops, gemeas=gem, pos=pos, pend=pend, estado=estado, recusas=recusas)


# ---------- pesquisa: critério escrito antes de ver qualquer resultado ----------
PERIODOS = [("estudo", "2022-01-01", "2025-01-01"), ("conferencia", "2025-01-01", "2026-01-01")]
VENCE_ESTUDO, VENCE_CONFERENCIA = .95, .80


def medir(ops, de, ate):
    """Resultado do período e a parte dos sorteios que ele venceu.

    O lado é sorteado por semana inteira, igual para as 5 moedas, porque elas andam juntas:
    sortear operação por operação faria uma maré de alta parecer habilidade.
    """
    t = [x for x in ops if de <= x["desde"] < ate and x.get("res") is not None and x["oposto"] is not None]
    semanas = {}
    for x in t:
        s = semanas.setdefault(x["desde"] // (7 * DIA), [0.0, 0.0])
        s[0] += x["res"]
        s[1] += x["oposto"]
    real = sum(x["res"] for x in t)
    esperado = sum((a + b) / 2 for a, b in semanas.values())
    dp = math.sqrt(sum(((a - b) / 2) ** 2 for a, b in semanas.values()))
    vence = .5 * (1 + math.erf((real - esperado) / dp / math.sqrt(2))) if dp else None
    soma = topo = queda = 0.0
    for x in sorted(t, key=lambda x: x["ate"]):
        soma += x["res"]
        topo = max(topo, soma)
        queda = max(queda, topo - soma)
    return dict(resultado=round(real, 2), operacoes=len(t), acerto=round(sum(x["res"] > 0 for x in t) / len(t), 3) if t else None,
                custos=round(sum(x["custo"] for x in t), 2), queda=round(queda, 2), vence=round(vence, 3) if vence is not None else None)


def escolher(tempos):
    """O tempo de candle sai só do estudo, pelo lucro. A conferência não participa da escolha.

    A primeira rodada (29/12/2026) escolhia pela parte dos sorteios vencidos e pegava tempos que perdiam
    dinheiro. O critério de aprovação abaixo é o mesmo de antes; naquela rodada nenhuma regra passou.
    """
    return max(tempos, key=lambda k: tempos[k]["estudo"]["resultado"])


def aprovado(x):
    e, c = x["estudo"], x["conferencia"]
    return e["resultado"] > 0 and (e["vence"] or 0) >= VENCE_ESTUDO and c["resultado"] > 0 and (c["vence"] or 0) >= VENCE_CONFERENCIA


def agrupar(serie, minutos):
    passo, q, grupos = minutos * 60000, minutos // 60, {}
    for v in serie:
        grupos.setdefault(v[0] - v[0] % passo, []).append(v)
    return [[t, g[0][1], max(v[2] for v in g), min(v[3] for v in g), g[-1][4], sum(v[5] for v in g)]
            for t, g in sorted(grupos.items()) if len(g) == q]


def pesquisar(base, tempos=TEMPOS, periodos=None):
    from rodada import ms
    pr = periodos or [(n, ms(a), ms(b)) for n, a, b in PERIODOS]
    tab = [dict(nome=r[0], tempos={}) for r in REGRAS]
    for nome, minutos in tempos:
        ops = [[] for _ in REGRAS]
        for m, serie in base.items():
            v = agrupar(serie, minutos)
            sin = sinais(v)
            for r in range(len(REGRAS)):
                ops[r] += operar(v, sin, r, minutos * 60000, pr[0][1], serie, travar=False, rotulo=m)["ops"]
        for r in range(len(REGRAS)):
            x = tab[r]["tempos"][str(minutos)] = {n: medir(ops[r], a, b) for n, a, b in pr}
            print(f"{nome:8} {REGRAS[r][0]:10}", " | ".join(f"{n[:5]} {x[n]['resultado']:9.0f} ops {x[n]['operacoes']:5} acerto {x[n]['acerto']} custos {x[n]['custos']:7.0f} vence {x[n]['vence']}" for n, _, _ in pr), flush=True)
    for t in tab:
        t["minutos"] = int(escolher(t["tempos"]))
        t["aprovado"] = aprovado(t["tempos"][str(t["minutos"])])
    return tab


def principal_pesquisa():
    from concurrent.futures import ThreadPoolExecutor
    from pesquisa import ler_com_limite
    from rodada import ms
    de, ate = ms("2021-10-01"), ms(PERIODOS[-1][2])
    with ThreadPoolExecutor(5) as ex:
        base = dict(zip(MOEDAS, ex.map(lambda m: okx.candles(m, de, ate, ler_com_limite, "1H", 0, True), MOEDAS)))
    for m, s in base.items():
        print(m, len(s), "faltam", sum((b[0] - a[0]) // H1 - 1 for a, b in zip(s, s[1:])), flush=True)
    tab = pesquisar(base)
    with open(os.path.join(AQUI, "docs", "orbita_pesquisa.json"), "w", encoding="utf-8") as f:
        json.dump(dict(feito=int(time.time() * 1000), capital=C.capital * len(MOEDAS), criterio=[VENCE_ESTUDO, VENCE_CONFERENCIA], regras=tab), f, ensure_ascii=False)
    print("aprovadas:", [t["nome"] for t in tab if t["aprovado"]] or "nenhuma")


# ---------- ao vivo ----------
def arred(x, n=6):
    return float(f"{x:.{n}g}") if x is not None else None


def curva(listas, precos, inicio, fim):
    """Valor da frota a cada hora: resultado das fechadas mais o das abertas pelo fechamento da hora."""
    n = (fim - inicio) // H1 + 1
    fixo, movel = [0.0] * (n + 1), [0.0] * n
    for m, ts in listas:
        for t in ts:
            a = max(0, (t["desde"] - inicio) // H1)
            b = min(n, (t["ate"] - inicio) // H1) if "res" in t else n
            if "res" in t and b < n:
                fixo[b] += t["res"]
            for k in range(a, b):
                p = precos[m].get(inicio + k * H1)
                if p:
                    movel[k] += t["qtd"] * (t["lado"] * (p - t["entrada"]) - C.taxa * (p + t["entrada"]))
    out, s = [], 0.0
    for k in range(n):
        s += fixo[k]
        out.append(round(s + movel[k], 2))
    return out


def ao_vivo(ler=okx.ler, agora=None):
    from rodada import gravar
    agora = agora or int(time.time() * 1000)
    arq = os.path.join(AQUI, "inicio_orbita.txt")
    if os.path.exists(arq):
        inicio = int(open(arq).read())
    else:
        inicio = agora - agora % H1
        open(arq, "w").write(str(inicio))
    pesq = json.load(open(os.path.join(AQUI, "docs", "orbita_pesquisa.json"), encoding="utf-8"))
    tempos = [t["minutos"] for t in pesq["regras"]]
    base = {}
    for m in MOEDAS:                                          # sem uma moeda, melhor manter a rodada anterior do que mudar o passado
        s = okx.candles(m, inicio - (AQUECE + 5) * max(tempos) * 60000, None, ler, "1H", volume=True)
        if len(s) < AQUECE * max(tempos) // 60 or okx.buracos(s, H1):
            raise RuntimeError(f"{m}: histórico incompleto")
        base[m] = s
    ultimo = min(s[-1][0] for s in base.values())
    base = {m: [v for v in s if v[0] <= ultimo] for m, s in base.items()}
    grupos = {(m, q): agrupar(base[m], q) for m in MOEDAS for q in set(tempos)}
    sin = {k: sinais(v) for k, v in grupos.items()}
    robos, eventos, frota, acaso = [], [], [], []
    for m in MOEDAS:
        p = base[m][-1][4]
        for r, (nome, *_1) in enumerate(REGRAS):
            q = tempos[r]
            passo = q * 60000
            x = operar(grupos[m, q], sin[m, q], r, passo, inicio, base[m], rotulo=m)
            rid = f"{m}{r + 1:02d}"
            res = sum(t["res"] for t in x["ops"])
            pos, pend = x["pos"], x["pend"]
            aberto = pos and pos["qtd"] * (pos["lado"] * (p - pos["entrada"]) - C.taxa * (p + pos["entrada"]))
            robos.append(dict(
                id=rid, moeda=m, regra=r, minutos=q, estado=x["estado"], fechado=round(res, 2), aberto=round(aberto or 0, 2), ops=len(x["ops"]),
                ganhas=sum(t["res"] > 0 for t in x["ops"]), custos=round(sum(t["custo"] for t in x["ops"]), 2), recusas=x["recusas"],
                pos=pos and {k: arred(pos[k]) if k != "desde" else pos[k] for k in ("lado", "entrada", "stop", "alvo", "qtd", "desde")},
                pend=pend and {k: arred(v) for k, v in pend.items()},
                ultimas=[dict(lado=t["lado"], entrada=arred(t["entrada"]), saida=arred(t["saida"]), motivo=t["motivo"], res=round(t["res"], 2), ate=t["fim"]) for t in x["ops"][-6:]]))
            for t in x["ops"] + ([pos] if pos else []):
                eventos.append(dict(t=t["desde"], id=rid, tipo="entrou", lado=t["lado"], preco=arred(t["entrada"])))
                if "res" in t:
                    eventos.append(dict(t=t["fim"], id=rid, tipo="saiu", lado=t["lado"], preco=arred(t["saida"]), motivo=t["motivo"], res=round(t["res"], 2)))
            frota.append((m, x["ops"] + ([pos] if pos else [])))
            acaso.append((m, x["gemeas"]))
    import momento
    esquadrao, novos = momento.ao_vivo(ler, agora)
    eventos += novos
    import ouro
    try:
        cofre, novos = ouro.ao_vivo(ler, agora)
        eventos += novos
    except Exception as e:                                    # sem o preço do ouro, os outros 70 robôs seguem; o ouro fica como estava
        print("Ouro não atualizou:", e)
        try:
            cofre = json.load(open(os.path.join(AQUI, "docs", "orbita.json"), encoding="utf-8")).get("ouro")
        except (OSError, ValueError):
            cofre = None
    precos = {m: {v[0]: v[4] for v in s} for m, s in base.items()}
    prim = inicio - inicio % H1
    cf, ca = (curva(l, precos, prim, ultimo) if ultimo >= prim else [] for l in (frota, acaso))
    horas = [prim + (k + 1) * H1 for k in range(len(cf))]
    salto = max(1, len(cf) // 240)
    idx = [k for k in range(len(cf)) if k % salto == 0 or k == len(cf) - 1]
    gravar("orbita.json", dict(
        atualizado=agora, inicio=inicio, fechou=ultimo + H1, meta_dias=META_DIAS, capital=C.capital, risco=C.risco, trava=C.trava_total, taxa=C.taxa,
        regras=[dict(nome=n, tipo=t, texto=d, stop=a, alvo=b, prazo=z, minutos=tempos[k], aprovado=pesq["regras"][k]["aprovado"]) for k, (n, t, d, a, b, z) in enumerate(REGRAS)],
        moedas=[dict(moeda=m, preco=s[-1][4], var24=round(s[-1][4] / s[-25][4] - 1, 4), velas=[[v[0]] + [arred(x) for x in v[1:5]] for v in s[-36:]]) for m, s in base.items()],
        momento=esquadrao, ouro=cofre, robos=robos, eventos=sorted(eventos, key=lambda e: (e["t"], e["id"]))[-60:], curva=[[horas[k], cf[k], ca[k]] for k in idx]))
    est = {}
    for r in robos:
        est[r["estado"]] = est.get(r["estado"], 0) + 1
    if cofre:
        print("Ouro:", cofre["robo"]["estado"], "1D", cofre["dia"], "4h", cofre["h4"], "resultado", round(cofre["robo"]["fechado"] + cofre["robo"]["aberto"], 2))
    print("Momento:", {r["moeda"]: (r["estado"], r["forca"]) for r in esquadrao["robos"]})
    print("Órbita:", est, "resultado", round(sum(r["fechado"] + r["aberto"] for r in robos), 2), "acaso", ca[-1] if ca else 0)


if __name__ == "__main__":
    principal_pesquisa() if "pesquisa" in sys.argv[1:] else ao_vivo()
