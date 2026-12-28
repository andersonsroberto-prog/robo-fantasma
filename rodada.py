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

import okx
from demo_okx import Demo, sincronizar, sincronizar_spot, verificar
from motor import DIA, H4, Config, Conta, resumo, rodar

AQUI = os.path.dirname(os.path.abspath(__file__))
C = Config()
META_DIAS = 90


def ms(dia):
    return int(datetime.datetime.fromisoformat(dia).replace(tzinfo=datetime.timezone.utc).timestamp() * 1000)


def coletar(desde, ate=None, ler=okx.ler):
    series, financ, avisos = {}, {}, []
    for m in okx.MOEDAS:
        try:
            s = okx.candles(m, desde - (C.media + 10) * H4, ate, ler)
            if len(s) <= C.media:
                raise RuntimeError("histórico curto")
            if okx.buracos(s):
                avisos.append(f"{m}: {okx.buracos(s)} falha(s) na sequência de candles")
            series[m] = s
        except Exception as e:
            avisos.append(f"{m} ficou fora desta rodada: {e}")
            continue
        if not ate:
            try:
                financ[m] = okx.financiamento(m, desde, ler)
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
    demo = Demo.do_ambiente()
    parar = os.path.exists(os.path.join(AQUI, "PARAR"))
    if demo:
        t = x["tendencia"]
        novas = proximas(t, series) if t.pend else {}
        try:
            tipo, pares, rel = verificar(demo)
            rel += sincronizar_spot(demo, pares, t.pos, novas, parar) if tipo == "spot" else sincronizar(demo, t.pos, novas, parar)
        except Exception as e:
            rel = [f"ERRO na demo: {e}"]
        d["demo"] = dict(ligada=True, parada=parar, relato=rel)
        print("\n".join(rel) or "demo: nada a fazer")
    else:
        d["demo"] = dict(ligada=False, parada=parar, relato=[])
    gravar("dados.json", d)
    print("Tendência", d["tendencia"]["valor"], "| Acaso", d["acaso"]["valor"], "| sinais", d["sorte"]["sinais"])


if __name__ == "__main__":
    principal(sys.argv[1:])
