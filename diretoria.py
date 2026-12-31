"""Três agentes que olham todos os robôs juntos: Auditor de risco, Advogado do contra e Relatório das 7h.

Só contam e avisam. Não mudam posição nenhuma: mexer nas regras no meio do teste estragaria a medição.
Cada número sai daqui, em código, a partir do que os robôs publicaram e dos preços diários da OKX.
"""
import json
import math
import os
import time

import okx
from motor import DIA

AQUI = os.path.dirname(os.path.abspath(__file__))
H1 = 3600 * 1000
FUSO = -3 * H1                                                    # Fortaleza
HORA = 7
TAXA = 0.0005
TAXA_OURO = 0.000025                                             # Pepperstone, a mesma de ouro.py
LIMITES = dict(garantia=.15, stops=.03, lado=.80, moeda=.40, apostas=2.0, alavancagem=1.0)
LADO = {1: "comprado", -1: "vendido"}


def ler_json(nome, padrao=None):
    try:
        with open(os.path.join(AQUI, "docs", nome), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return padrao


def dinheiro(x, sinal=False):
    n = f"{abs(x):,.2f}".replace(",", " ").replace(".", ",").replace(" ", ".")
    return ("−" if x < 0 else "+" if sinal and x > 0 else "") + "US$ " + n


def pct(x, d=1, sinal=False):
    return ("−" if x < 0 else "+" if sinal and x > 0 else "") + f"{abs(100 * x):.{d}f}".replace(".", ",") + "%"


def cofre(orb):
    """O robô do ouro, numa lista de um. Vazia se ele ainda não rodou."""
    return [orb["ouro"]["robo"]] if orb.get("ouro") else []


def nome_moeda(m):
    return "ouro" if m == "XAU" else m


def precos(dados, orb):
    p = {r["moeda"]: r["preco"] for r in orb.get("momento", {}).get("robos", []) + cofre(orb)}
    p.update({m["moeda"]: m["preco"] for m in orb["moedas"]})
    return p


def posicoes(dados, orb):
    """Tudo o que está aberto nas equipes. O Acaso fica fora: ele existe só para comparação."""
    p, out = precos(dados, orb), []
    for equipe, robos in (("Órbita", orb["robos"]), ("Momento", orb.get("momento", {}).get("robos", [])), ("Ouro", cofre(orb))):
        for r in robos:
            if q := r["pos"]:
                nome = equipe if equipe != "Órbita" else orb["regras"][r["regra"]]["nome"]
                out.append(dict(robo=nome, regra=r["regra"], equipe=equipe, moeda=r["moeda"], lado=int(q["lado"]), qtd=q["qtd"], entrada=q["entrada"], stop=q["stop"], desde=q["desde"]))
    for a in dados["tendencia"]["abertas"]:
        out.append(dict(robo="Tendência", regra=None, equipe="Tendência", moeda=a["moeda"], lado=int(a["lado"]), qtd=a["posicao"] / a["agora"], entrada=a["entrada"], stop=a["stop"], desde=a["desde"]))
    for x in out:
        x["preco"] = p.get(x["moeda"], x["entrada"])
        x["valor"] = x["qtd"] * x["preco"]
        x["res"] = x["qtd"] * (x["lado"] * (x["preco"] - x["entrada"]) - (TAXA_OURO if x["equipe"] == "Ouro" else TAXA) * (x["preco"] + x["entrada"]))
        x["folga"] = max(0.0, x["lado"] * (x["preco"] - x["stop"]) / x["preco"]) if x["stop"] else None
    return out


def capital(dados, orb):
    return orb["capital"] * (len(orb["robos"]) + len(orb.get("momento", {}).get("robos", [])) + len(cofre(orb))) + dados["capital"]


def resultados(dados, orb):
    p = posicoes(dados, orb)
    aberto = lambda e: sum(x["res"] for x in p if x["equipe"] == e)
    mom = orb.get("momento", {}).get("robos", [])
    out = {"Órbita": round(sum(r["fechado"] for r in orb["robos"]) + aberto("Órbita"), 2),
           "Momento": round(sum(r["fechado"] for r in mom) + aberto("Momento"), 2),
           "Tendência": round(dados["tendencia"]["resultado"], 2)}
    if ouro := cofre(orb):
        out["Ouro"] = round(ouro[0]["fechado"] + aberto("Ouro"), 2)
    if fin := orb.get("financiamento"):                              # só a conta que vale; as outras duas informam
        out["Financiamento"] = round(fin["contas"][fin["vale"]]["total"] - fin["capital"], 2)
    return out


def retornos(diario, dias=60):
    return {m: [math.log(b[4] / a[4]) for a, b in zip(s, s[1:])][-dias:] for m, s in diario.items()}


def correlacao(a, b):
    n = min(len(a), len(b))
    a, b = a[-n:], b[-n:]
    ma, mb = sum(a) / n, sum(b) / n
    sa, sb = (math.sqrt(sum((x - m) ** 2 for x in s)) for s, m in ((a, ma), (b, mb)))
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (sa * sb) if sa and sb else 0.0


def vol(r):
    m = sum(r) / len(r)
    return math.sqrt(sum((x - m) ** 2 for x in r) / len(r))


def choque(pos, d):
    """Resultado se todas as moedas andarem d de uma vez. Quem passa do stop perde só até ele."""
    return sum(-x["valor"] * min(abs(d), x["folga"] if x["folga"] is not None else abs(d)) if x["lado"] * d < 0 else x["valor"] * abs(d) for x in pos)


def auditar(dados, orb, diario, agora):
    pos, cap = posicoes(dados, orb), capital(dados, orb)
    bruto = sum(x["valor"] for x in pos)
    r = retornos(diario)
    liq = {}
    for x in pos:
        liq[x["moeda"]] = liq.get(x["moeda"], 0) + x["lado"] * x["valor"]
    ms = [m for m in liq if m in r and len(r[m]) > 20]
    corr = {(a, b): correlacao(r[a], r[b]) for a in ms for b in ms}
    w = {m: liq[m] * vol(r[m]) for m in ms}
    var = sum(w[a] * w[b] * corr[a, b] for a in ms for b in ms)
    apostas = min(len(ms), sum(map(abs, w.values())) ** 2 / var) if var > 0 else float(len(ms))
    pares = [corr[a, b] for i, a in enumerate(ms) for b in ms[i + 1:]]
    compra = sum(x["valor"] for x in pos if x["lado"] > 0)
    lado = max(compra, bruto - compra) / bruto if bruto else 0
    por = {}
    for x in pos:
        por[x["moeda"]] = por.get(x["moeda"], 0) + x["valor"]
    maior = max(por, key=por.get) if por else None
    stops = sum(x["valor"] * (x["folga"] or 0) + TAXA * x["valor"] for x in pos)
    passou = [x for x in pos if x["stop"] and x["lado"] * (x["preco"] - x["stop"]) <= 0]
    parados = [q["id"] for q in orb["robos"] + orb.get("momento", {}).get("robos", []) + cofre(orb) if q["estado"] == "oficina"] + (["Tendência"] if dados["tendencia"]["parado"] else [])
    velho = max(agora - orb["fechou"], agora - dados["atualizado"] - 4 * H1, *(agora - orb["ouro"]["fechou"] for _ in cofre(orb)))
    qual = "vendidas" if compra < bruto / 2 else "compradas"
    num = lambda x: f"{x:.1f}".replace(".", ",")
    regras = [
        ("Toda posição tem stop", all(x["stop"] for x in pos), f"{len(pos)} de {len(pos)} com stop" if all(x["stop"] for x in pos) else "há posição sem stop"),
        ("Perda se todos os stops baterem", stops <= LIMITES["stops"] * cap, f"{dinheiro(stops)}, {pct(stops / cap, 2)} do capital. Limite: {pct(LIMITES['stops'], 0)}"),
        ("Dinheiro exposto", bruto <= LIMITES["alavancagem"] * cap, f"{dinheiro(bruto)}, {pct(bruto / cap)} do capital. Limite: {pct(LIMITES['alavancagem'], 0)}"),
        ("Todos do mesmo lado", not pos or lado <= LIMITES["lado"], f"{pct(lado, 0)} das posições {qual}. Limite: {pct(LIMITES['lado'], 0)}" if pos else "nada aberto"),
        ("Apostas de verdade", len(por) < 2 or apostas >= LIMITES["apostas"], f"{len(por)} moedas, que valem por {num(apostas)} aposta{'s' if apostas >= 1.95 else ''}. Mínimo: {num(LIMITES['apostas'])}" if ms else "nada aberto"),
        ("Uma moeda só", len(por) < 2 or por[maior] <= LIMITES["moeda"] * bruto, f"{nome_moeda(maior).replace('ouro', 'Ouro')} tem {pct(por[maior] / bruto, 0)} do exposto. Limite: {pct(LIMITES['moeda'], 0)}" if por else "nada aberto"),
        ("Robôs parados por perda", not parados, ", ".join(parados) if parados else "nenhum"),
        ("Dados em dia", velho < 3 * H1, "última rodada em dia" if velho < 3 * H1 else f"último preço tem {velho // H1} horas"),
    ]
    # o robô do financiamento não aposta em preço: fica fora do dinheiro exposto, e o risco dele é a garantia do contrato
    if fin := orb.get("financiamento"):
        folga = min((p["folga"] for p in fin["contas"][fin["vale"]]["pos"]), default=None)
        regras.append(("Garantia do financiamento", folga is None or folga >= LIMITES["garantia"], "nada aberto" if folga is None else f"o preço pode subir {pct(folga, 0)} antes de o contrato ser liquidado. Mínimo: {pct(LIMITES['garantia'], 0)}"))
    if passou:
        regras.insert(1, ("Preço além do stop", False, ", ".join(sorted({f"{nome_moeda(x['moeda'])} ({x['robo']})" for x in passou})) + ": sai na próxima rodada"))
    return dict(posicoes=len(pos), capital=cap, exposto=round(bruto, 2), stops=round(stops, 2), lado=round(lado, 3), quais=qual if pos else None, moedas=len(por), apostas=round(apostas, 2) if ms else None,
                correlacao=round(sum(pares) / len(pares), 2) if pares else None, sobe5=round(choque(pos, .05), 2), cai5=round(choque(pos, -.05), 2),
                regras=[dict(nome=a, ok=bool(b), texto=c) for a, b, c in regras], alertas=sum(not b for _, b, _ in regras))


def rsi(f, n=14):
    d = [b - a for a, b in zip(f[-n - 1:], f[-n:])]
    s, q = sum(max(0, x) for x in d), sum(max(0, -x) for x in d)
    return 100 * s / (s + q) if s + q else 50.0


def contra(dados, orb, diario, fund, pesq):
    """Para cada moeda e lado, os argumentos contra a posição, do mais forte para o mais fraco."""
    pos, grupos = posicoes(dados, orb), {}
    for x in pos:
        grupos.setdefault((x["moeda"], x["lado"]), []).append(x)
    mesmo = {s: {m for m, l in grupos if l == s} for s in (1, -1)}
    vence = {r["nome"]: ((r.get("tempos") or {}).get(str(r["minutos"])) or {}).get("estudo", {}).get("vence") for r in (pesq or {}).get("regras", [])}
    out = []
    for (m, s), xs in grupos.items():
        d, a = diario.get(m) or [], []
        valor, res = sum(x["valor"] for x in xs), sum(x["res"] for x in xs)
        perto = min(xs, key=lambda x: x["folga"] if x["folga"] is not None else 9)
        if len(d) > 28:
            f = [v[4] for v in d]
            m28, forca = f[-1] / f[-29] - 1, rsi(f)
            normal = sum((v[2] - v[3]) / v[4] for v in d[-14:]) / 14
            if s * m28 < 0:
                a.append((3, f"Em 28 dias {'o ouro' if m == 'XAU' else 'a moeda'} {'subiu' if m28 > 0 else 'caiu'} {pct(abs(m28))}. A posição vai contra."))
            if (s < 0 and forca < 30) or (s > 0 and forca > 70):
                a.append((3, f"O RSI diário está em {forca:.0f}: o movimento já foi longe para o mesmo lado."))
            if perto["folga"] is not None and perto["folga"] < normal:
                a.append((4 if perto["folga"] < normal / 2 else 2, f"O stop mais próximo está a {pct(perto['folga'])}, menos que um dia normal {'do ouro' if m == 'XAU' else 'da moeda'} ({pct(normal)})."))
        if res < 0:
            a.append((2, f"Está perdendo {dinheiro(-res)}."))
        if (g := fund.get(m)) is not None and s * g > 0.00005:
            a.append((1, f"Quem está {LADO[s]} paga financiamento: {pct(abs(g), 3)} na última cobrança."))
        if len(mesmo[s]) > 3:
            a.append((2, f"Outras {len(mesmo[s]) - 1} moedas estão {'compradas' if s > 0 else 'vendidas'} também. Se uma virar, a maioria vira junto."))
        fracas = sorted({x["robo"] for x in xs if (v := vence.get(x["robo"])) is not None and v < .6})
        if fracas:
            pior = min(fracas, key=vence.get)
            a.append((1, f"A regra {pior} venceu só {pct(vence[pior], 0)} dos sorteios no estudo, {'pior que' if vence[pior] < .45 else 'quase'} cara ou coroa."))
        a.sort(key=lambda x: -x[0])
        out.append(dict(moeda=m, lado=s, robos=len(xs), nomes=sorted({x["robo"] for x in xs}), valor=round(valor, 2), res=round(res, 2), stop=perto["stop"], folga=round(perto["folga"], 4) if perto["folga"] is not None else None,
                        peso=sum(p for p, _ in a), contra=[t for _, t in a[:4]]))
    return sorted(out, key=lambda x: -x["peso"])


def movimentos(dados, orb, de, ate):
    ab, fe = [], []
    regra = {r["id"]: ("Momento" if r["regra"] is None else orb["regras"][r["regra"]]["nome"], r["moeda"]) for r in orb["robos"] + orb.get("momento", {}).get("robos", [])}
    regra.update({r["id"]: ("Ouro", r["moeda"]) for r in cofre(orb)})
    for e in orb["eventos"]:
        if de < e["t"] <= ate and e["id"] in regra:
            n, m = regra[e["id"]]
            (ab if e["tipo"] == "entrou" else fe).append(dict(t=e["t"], robo=n, moeda=m, lado=int(e["lado"]), motivo=e.get("motivo"), res=e.get("res")))
    t = dados["tendencia"]
    ab += [dict(t=x["desde"], robo="Tendência", moeda=x["moeda"], lado=int(x["lado"]), motivo=None, res=None) for x in t["abertas"] if de < x["desde"] <= ate]
    fe += [dict(t=x["fechou"], robo="Tendência", moeda=x["moeda"], lado=int(x["lado"]), motivo=x["motivo"], res=x["resultado"]) for x in t["ultimas"] if de < x["fechou"] <= ate]
    return sorted(ab, key=lambda x: x["t"]), sorted(fe, key=lambda x: x["t"])


def manha(agora):
    """Início da manhã de hoje (7h de Fortaleza), ou de ontem se ainda não deu 7h."""
    d = (agora + FUSO) // DIA * DIA + HORA * H1 - FUSO
    return d if agora >= d else d - DIA


def relatorio(dados, orb, risco, contras, antes, agora, kronos=None):
    vezes = list((antes or {}).get("manhas", []))
    corte = manha(agora)
    if vezes and vezes[-1]["corte"] >= corte:
        return vezes
    ult = vezes[-1] if vezes else None
    de = ult["gerado"] if ult else orb["inicio"] - 1
    ab, fe = movimentos(dados, orb, de, agora)
    res = resultados(dados, orb)
    var = {k: round(v - (ult["resultado"].get(k, 0) if ult else 0), 2) for k, v in res.items()}
    aprov = [r["nome"] for r in orb["regras"] if r["aprovado"]] + [r["nome"] for r in (kronos or {}).get("regras", []) if r["aprovado"]]
    decide = [f"Regra aprovada nos testes, esperando a sua palavra: {n}" for n in aprov]
    vezes.append(dict(corte=corte, gerado=agora, de=None if not ult else ult["gerado"], resultado=res, variacao=var, total=round(sum(res.values()), 2), dia=round(sum(var.values()), 2),
                      abriu=len(ab), fechou=[dict(x) for x in fe[-12:]], fechadas=len(fe), abertas=risco["posicoes"], alertas=[r for r in risco["regras"] if not r["ok"]],
                      contra=[dict(moeda=c["moeda"], lado=c["lado"], texto=c["contra"][0]) for c in contras[:3] if c["contra"]], decide=decide, momento=orb.get("momento", {}).get("decide")))
    return vezes[-30:]


def principal():
    agora = int(time.time() * 1000)
    dados, orb = ler_json("dados.json"), ler_json("orbita.json")
    orb["financiamento"] = ler_json("financiamento_vivo.json")
    diario = {m: okx.candles(m, agora - 75 * DIA, None, okx.ler, "1Dutc") for m in okx.MOEDAS}
    try:                                                             # sem o diário do ouro, ele só fica fora da conta de apostas
        diario["XAU"] = okx.candles("XAU", agora - 75 * DIA, None, okx.ler, "1Dutc")
    except Exception as e:
        print("diário do ouro", e)
    fund = {}
    for m in {x["moeda"] for x in posicoes(dados, orb)}:
        try:
            fund[m] = float(okx.ler("/api/v5/public/funding-rate-history", instId=okx.contrato(m), limit=1)[0]["fundingRate"])
        except Exception as e:                                       # sem o financiamento, o resto do relatório continua valendo
            print("financiamento", m, e)
    risco = auditar(dados, orb, diario, agora)
    contras = contra(dados, orb, diario, fund, ler_json("orbita_pesquisa.json"))
    antes = ler_json("relatorio.json")
    d = dict(atualizado=agora, risco=risco, contra=contras, resultado=resultados(dados, orb), manhas=relatorio(dados, orb, risco, contras, antes, agora, ler_json("kronos.json")))
    with open(os.path.join(AQUI, "docs", "relatorio.json"), "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, separators=(",", ":"))
    print("Auditor:", risco["alertas"], "alertas;", [r["nome"] for r in risco["regras"] if not r["ok"]], "| manhãs", len(d["manhas"]))


if __name__ == "__main__":
    principal()
