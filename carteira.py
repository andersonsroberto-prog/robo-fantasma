"""A carteira do Caçador: quem entra, quem fica de fora e quem passa na frente. O teste do passado e o robô ao vivo usam esta mesma função.

Uma posição por ativo, no máximo `teto` ao mesmo tempo. Na mesma hora, a nota maior entra primeiro; empate, ordem alfabética.
Cada operação precisa de: ativo, nota, desde (abertura do candle em que entra), ate (hora em que a saída ficou conhecida) e aberta.
"""
TETO = 5


def escolher(ops, serve=lambda t: True, teto=TETO):
    """(as que entraram, as recusadas só por falta de vaga). Quem já tem posição no ativo não é recusa: é a mesma aposta."""
    dentro, entrou, recusou = [], [], []
    for t in sorted((t for t in ops if serve(t)), key=lambda t: (t["desde"], -t["nota"], t["ativo"])):
        dentro = [d for d in dentro if d.get("aberta") or d["ate"] > t["desde"]]
        if any(d["ativo"] == t["ativo"] for d in dentro):
            continue
        if len(dentro) < teto:
            dentro.append(t)
            entrou.append(t)
        else:
            recusou.append(t)
    return entrou, recusou
