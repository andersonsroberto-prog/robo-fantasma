"""Agente Pesquisador: a mesma regra em vários tempos de candle, com custos.

Para não premiar a sorte:
  - a lista de tempos é fixa e curta, escolhida antes de ver qualquer resultado
  - a escolha é feita em 2022-2024 e conferida em 2025, que não participa da escolha
  - 2026 não é usado aqui: continua guardado para a prova final
  - ele só relata. Quem muda o robô ao vivo é uma pessoa.
"""
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import okx
from motor import DIA, Config, resumo, rodar
from rodada import AQUI, ms

M15 = 15 * 60 * 1000
TEMPOS = [("15 min", 15), ("30 min", 30), ("1 hora", 60), ("2 horas", 120), ("4 horas", 240), ("1 dia", 1440)]
PERIODOS = [("estudo", "2022-01-01", "2025-01-01"), ("conferencia", "2025-01-01", "2026-01-01")]

_trava, _proximo = threading.Lock(), [0.0]


def ler_com_limite(caminho, **par):
    """No máximo 8 pedidos por segundo, somando todas as moedas (a OKX aceita 10)."""
    with _trava:
        espera = _proximo[0] - time.monotonic()
        _proximo[0] = max(_proximo[0], time.monotonic()) + 0.125
    if espera > 0:
        time.sleep(espera)
    return okx.ler(caminho, **par)


def agrupar(serie, minutos):
    """Junta candles de 15 min em candles maiores. Grupo incompleto é descartado."""
    passo, n = minutos * 60 * 1000, minutos // 15
    grupos = {}
    for v in serie:
        grupos.setdefault(v[0] - v[0] % passo, []).append(v)
    return [[t, g[0][1], max(v[2] for v in g), min(v[3] for v in g), g[-1][4]]
            for t, g in sorted(grupos.items()) if len(g) == n]


def avaliar(series, minutos, de, ate):
    c = Config(por_dia=1440 // minutos)
    s = {m: [v for v in x if v[0] < ate] for m, x in series.items()}
    s = {m: x for m, x in s.items() if len(x) > c.media}
    x = rodar(s, c, de)
    out = {}
    for k in ("tendencia", "acaso"):
        r = resumo(x[k])
        out[k] = {a: r[a] for a in ("resultado", "operacoes", "acerto", "custos", "maior_queda", "parado")}
        if r["parado"]:
            topo = 0
            for t, v in x[k].curva:
                topo = max(topo, v)
                if v <= topo * (1 - c.trava_total):
                    out[k]["parou_em"] = t
                    break
    out["recusou_taxa"] = x["tendencia"].recusas.get("taxa alta demais para o movimento", 0)
    out["sorte"] = x["sorte"]
    return out


def aprovado(linha):
    """Regra escrita antes de ver os resultados: vale nos dois períodos, ou não vale."""
    return all(linha[p]["tendencia"]["resultado"] > 0 and not linha[p]["tendencia"]["parado"]
               and (linha[p]["sorte"]["vence"] or 0) > .5 for p, _, _ in PERIODOS)


def principal():
    t0 = time.time()
    de, ate = ms("2021-06-01"), ms(PERIODOS[-1][2])
    with ThreadPoolExecutor(5) as ex:
        base = dict(zip(okx.MOEDAS, ex.map(lambda m: okx.candles(m, de, ate, ler_com_limite, "15m", 0), okx.MOEDAS)))
    print(f"baixou {sum(map(len, base.values())):,} candles em {(time.time() - t0) / 60:.0f} min", flush=True)
    for m, s in base.items():
        falta = sum((b[0] - a[0]) // M15 - 1 for a, b in zip(s, s[1:]))
        print(m, len(s), "desde", time.strftime("%Y-%m-%d", time.gmtime(s[0][0] / 1000)), "faltam", falta, flush=True)
    linhas = []
    for nome, minutos in TEMPOS:
        series = {m: agrupar(s, minutos) for m, s in base.items()}
        linha = dict(nome=nome, minutos=minutos)
        for p, a, b in PERIODOS:
            linha[p] = avaliar(series, minutos, ms(a), ms(b))
            t, s = linha[p]["tendencia"], linha[p]["sorte"]
            print(f"{nome:8} {p:12} resultado {t['resultado']:9.2f} | ops {t['operacoes']:5} | custos {t['custos']:8.2f} | queda {t['maior_queda']:.1%}"
                  f" | parou {t['parado']} | sorteios {s['vence']} em {s['sinais']} | recusou por taxa {linha[p]['recusou_taxa']}", flush=True)
        linha["aprovado"] = aprovado(linha)
        linhas.append(linha)
    with open(os.path.join(AQUI, "docs", "pesquisa.json"), "w", encoding="utf-8") as f:
        json.dump(dict(feito=int(time.time() * 1000), capital=Config().capital, linhas=linhas), f, ensure_ascii=False)
    print(f"total {(time.time() - t0) / 60:.0f} min")


if __name__ == "__main__":
    principal()
