"""Uma rodada: lê os preços, recalcula os dois robôs e grava docs/dados.json para o painel.

  python rodada.py                         conta fantasma ao vivo
  python rodada.py passado 2022-01-01 2025-12-31    teste no passado
"""
import copy
import datetime
import json
import os
import sys
import time
from dataclasses import replace

import okx
from demo_okx import Demo, sincronizar, sincronizar_spot, verificar
from motor import DIA, H4, Config, Conta, resumo, rodar

AQUI = os.path.dirname(os.path.abspath(__file__))
C = Config()
META_DIAS = 90
NOMES = {15: "15 min", 30: "30 min", 60: "1 hora", 120: "2 horas", 240: "4 horas", 1440: "1 dia"}
BARRAS = {15: "15m", 30: "30m", 60: "1H", 120: "2H", 240: "4H", 1440: "1Dutc"}    # 1Dutc: dia que vira à meia-noite UTC


def ms(dia):
    return int(datetime.datetime.fromisoformat(dia).replace(tzinfo=datetime.timezone.utc).timestamp() * 1000)


def coletar(desde, ate=None, ler=okx.ler, minutos=240):
    passo = minutos * 60 * 1000
    series, financ, avisos = {}, {}, []
    for m in okx.MOEDAS:
        try:
            s = okx.candles(m, desde - (C.media + 10) * passo, ate, ler, BARRAS[minutos])
            if len(s) <= C.media:
                raise RuntimeError("histórico curto")
            if okx.buracos(s, passo):
                avisos.append(f"{m}: {okx.buracos(s, passo)} falha(s) na sequência de candles")
            series[m] = s
        except Exception as e:
            avisos.append(f"{m} ficou fora desta rodada: {e}")
            continue
        if not ate:
            try:
                financ[m] = okx.financiamento(m, desde, ler, passo)
            except Exception as e:
                avisos.append(f"{m} sem taxa de financiamento: {e}")
    if not ate and avisos and len(series) < len(okx.MOEDAS):
        # recalcular sem uma moeda mudaria o passado inteiro: melhor manter a rodada anterior
        raise RuntimeError("; ".join(avisos))
    return series, financ, avisos


def proximas(conta, series):
    """O que será aberto agora, já passando pelas travas."""
    t = copy.deepcopy(conta)
    antes = set(t.pos)
    preco = {m: s[-1][4] for m, s in series.items()}
    valor = t.valor(preco)
    ts = max(s[-1][0] for s in series.values()) + H4
    if ts // DIA != t.dia:
        t.travado_dia = False
    for m, (lado, dist) in sorted(t.pend.items()):
        t.abrir(m, lado, preco[m], dist, ts, valor)
    return {m: p for m, p in t.pos.items() if m not in antes}


def competir(ler=okx.ler):
    """Roda, na conta fantasma, os outros tempos de candle aprovados pelo Pesquisador.

    Cada um começa no dia em que entrou em competidores.json e usa as mesmas regras.
    Como tudo é recalculado candle a candle, rodar de 4 em 4 horas dá o mesmo
    resultado que rodar a cada candle.
    """
    out = []
    for e in lista_competidores():
        minutos, inicio = e["minutos"], e["inicio"]
        try:
            series, financ, _ = coletar(inicio, None, ler, minutos)
            x = rodar(series, replace(C, por_dia=1440 // minutos), inicio, financ)
            t, a = resumo(x["tendencia"]), resumo(x["acaso"])
            out.append(dict(nome=NOMES[minutos], minutos=minutos, inicio=inicio, resultado=t["resultado"], acaso=a["resultado"],
                            operacoes=t["operacoes"], maior_queda=t["maior_queda"], custos=t["custos"], parado=t["parado"],
                            abertas=len(x["tendencia"].pos), sorte=x["sorte"]))
        except Exception as erro:
            out.append(dict(nome=NOMES[minutos], minutos=minutos, inicio=inicio, erro=str(erro)))
    return out


def lista_competidores():
    arq = os.path.join(AQUI, "competidores.json")
    return json.load(open(arq)) if os.path.exists(arq) else []


def anterior():
    try:
        return json.load(open(os.path.join(AQUI, "docs", "dados.json"), encoding="utf-8"))
    except Exception:
        return {}


def pacote(x, series, inicio, tipo, avisos, agora=None):
    agora = agora or int(time.time() * 1000)
    preco = {m: s[-1][4] for m, s in series.items()}
    curva = [[a[0], a[1], b[1]] for a, b in zip(x["tendencia"].curva, x["acaso"].curva)]
    passo = max(1, len(curva) // 400)
    out = dict(tipo=tipo, atualizado=agora, inicio=inicio, meta_dias=META_DIAS, capital=C.capital,
               moedas=list(series), avisos=avisos, sorte=x["sorte"],
               curva=curva[::-1][::passo][::-1],
               regras=dict(risco=C.risco, trava_dia=C.trava_dia, trava_total=C.trava_total, teto=C.teto_posicao, taxa=C.taxa))
    for k in ("tendencia", "acaso"):
        conta = x[k]
        r = resumo(conta)
        r["dia"] = round(conta.valor(preco) - conta.ini_dia, 2)
        r["abertas"] = [dict(moeda=m, lado=p["lado"], entrada=p["entrada"], agora=preco.get(m), stop=p["stop"], desde=p["ts"],
                             posicao=round(p["qtd"] * p["ult"], 2),
                             resultado=round(p["lado"] * p["qtd"] * (preco.get(m, p["ult"]) - p["entrada"]) - p["taxas"] - p["financ"], 2))
                        for m, p in sorted(conta.pos.items())]
        r["proximas"] = [dict(moeda=m, lado=p["lado"], stop=p["stop"], posicao=round(p["qtd"] * p["entrada"], 2))
                         for m, p in sorted(proximas(conta, series).items())] if conta.pend else []
        r["ultimas"] = [dict(moeda=o["moeda"], lado=o["lado"], abriu=o["abriu"], fechou=o["fechou"], motivo=o["motivo"],
                             custos=round(o["custos"], 2), resultado=round(o["resultado"], 2)) for o in conta.ops[-30:][::-1]]
        out[k] = r
    return out


def radar(series):
    """Quanto falta para cada moeda dar sinal de compra ou de venda no próximo candle."""
    out = []
    for m, s in series.items():
        if len(s) < C.media:
            continue
        p, janela = s[-1][4], s[-C.canal:]
        media = sum(v[4] for v in s[-C.media:]) / C.media
        compra, venda = max(media, *(v[2] for v in janela)), min(media, *(v[3] for v in janela))
        out.append(dict(moeda=m, preco=p, var24=round(p / s[-1 - C.por_dia][4] - 1, 4), compra=compra, venda=venda,
                        falta_compra=round(compra / p - 1, 4), falta_venda=round(1 - venda / p, 4)))
    return out


def gravar(nome, d):
    with open(os.path.join(AQUI, "docs", nome), "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, separators=(",", ":"))


def principal(arg):
    if arg[:1] == ["passado"]:
        de, ate = ms(arg[1]), ms(arg[2]) + DIA
        series, _, avisos = coletar(de, ate)
        x = rodar({m: [v for v in s if v[0] < ate] for m, s in series.items()}, C, de)
        avisos.append("Teste no passado: não inclui a taxa de financiamento.")
        d = pacote(x, series, de, "passado", avisos)
        gravar("passado.json", d)
        for k in ("tendencia", "acaso"):
            print(k, {a: d[k][a] for a in ("resultado", "operacoes", "acerto", "custos", "maior_queda", "parado")})
        print("sorte", d["sorte"])
        return
    arq = os.path.join(AQUI, "inicio.txt")
    if not os.path.exists(arq):
        agora = int(time.time() * 1000)
        open(arq, "w").write(str(agora - agora % H4))
    inicio = int(open(arq).read())
    series, financ, avisos = coletar(inicio)
    x = rodar(series, C, inicio, financ)
    d = pacote(x, series, inicio, "aovivo", avisos)
    d["competidores"] = competir()
    d["radar"] = radar(series)
    demo = Demo.do_ambiente()
    janela = max(s[-1][0] for s in series.values())
    ja = (anterior().get("demo") or {}).get("compradas") or {}
    compradas = {m: j for m, j in ja.items() if j == janela}      # já comprou neste candle: não recompra se o stop bater
    parar = os.path.exists(os.path.join(AQUI, "PARAR"))
    if demo:
        t = x["tendencia"]
        novas = {m: n for m, n in (proximas(t, series) if t.pend else {}).items() if m not in compradas}
        try:
            tipo, pares, rel = verificar(demo)
            rel += sincronizar_spot(demo, pares, t.pos, novas, parar) if tipo == "spot" else sincronizar(demo, t.pos, novas, parar)
        except Exception as e:
            rel = [f"ERRO na demo: {e}"]
        compradas.update({m: janela for m in novas if f"comprou {m}" in rel})
        d["demo"] = dict(ligada=True, parada=parar, relato=rel, compradas=compradas)
        print("\n".join(rel) or "demo: nada a fazer")
    else:
        d["demo"] = dict(ligada=False, parada=parar, relato=[])
    gravar("dados.json", d)
    print("Tendência", d["tendencia"]["valor"], "| Acaso", d["acaso"]["valor"], "| sinais", d["sorte"]["sinais"])


if __name__ == "__main__":
    principal(sys.argv[1:])
