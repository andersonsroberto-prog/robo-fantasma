# Robôs fantasma

Dois robôs de cripto numa conta fictícia, lado a lado:

- **Tendência** compra quando o preço rompe a máxima de cerca de 9 dias acima da média de 33 dias, e vende no caso contrário.
- **Acaso** entra na mesma moeda, na mesma hora e com o mesmo stop, mas escolhe o lado no cara ou coroa.

Se a Tendência não ganhar do Acaso com folga, a regra não tem vantagem.

Os preços vêm da API pública da OKX, em candles de 4 horas. Nenhuma ordem com dinheiro real é possível: o arquivo que fala com a corretora só funciona com a conta demo.

## Travas

| Regra | Valor |
|---|---|
| Risco por operação, já com custos | 0,5% do capital |
| Reforço de posição | nunca |
| Stop | enviado na entrada, só se move a favor |
| Posições do mesmo lado | no máximo 3 |
| Soma das posições na entrada | até 1x o capital |
| Perda no dia | 2%: sem novas entradas até o dia seguinte (UTC) |
| Queda desde o topo | 20%: para de vez |
| Moeda que subiu mais de 30% em 24h | não vende |
| Taxa | 0,05% por ordem, mais 0,02% na entrada e 0,10% no stop de escorregão |

Os valores ficam no começo do `motor.py`. Mudar um deles recalcula o teste desde o início.

## Como roda

- `Robô` (Actions) tenta de 10 em 10 minutos e só trabalha quando fecha um candle novo. O GitHub pode atrasar; as contas não mudam.
- `Teste no passado` (Actions, manual) testa de 2022 a 2025.
- O painel é a pasta `docs`, publicada pelo GitHub Pages.

## Demo da OKX (opcional)

Crie a chave dentro do modo demo da OKX e guarde em Settings > Secrets and variables > Actions, com os nomes `OKX_DEMO_KEY`, `OKX_DEMO_SECRET` e `OKX_DEMO_PASSPHRASE`. Nunca escreva a chave em arquivo ou conversa.

**Para parar a demo:** crie um arquivo chamado `PARAR` na raiz do repositório. Na rodada seguinte o robô fecha as posições da demo e não abre outras. Apague o arquivo para voltar.

## Limites conhecidos

- A conta fantasma confere o stop pelos candles de 4 horas. A demo confere na hora.
- O teste no passado não inclui a taxa de financiamento.
- Se a conta demo só tiver Spot, ela copia apenas as compras. As vendas ficam na conta fantasma.
- `Ensaio da demo` (Actions, manual) compra e vende uns US$ 20 fictícios de bitcoin para conferir a conexão.

## Onde está cada coisa

| Página | O que mostra |
|---|---|
| `docs/central.html` | Central: todos os robôs ao vivo, telas, ferramentas, testes e documentos num lugar só |
| `docs/xrp05.html` | XRP05 Delta: a conta fantasma e o teste da regra |
| `docs/orbita.html` | Órbita 60: estação espacial 3D com os 60 robôs e o Esquadrão Momento |
| `docs/predio.html` | Prédio 3D com a Tendência, o Acaso e o radar das 10 moedas |
| `docs/previsao.html` | Sala de Previsão: o leque de futuros do Kronos em 3D e o placar de acertos |
| `docs/relatorio.html` | Relatório das 7h, Auditor de risco e Advogado do contra |
| `docs/bolhas.html` | Bolhas ao vivo: ordens a mercado, fila de ordens e mapa de calor da liquidez de Bitcoin, Ethereum, Solana e ouro, com um placar que confere se as bolhas acertam |
| `docs/index.html` | Números, pesquisas e regras novas |

| Arquivo | O que faz |
|---|---|
| `motor.py`, `rodada.py` | Tendência e Acaso |
| `orbita.py` | Os 60 robôs: 12 regras em 5 moedas, uma conta de US$ 1.000 fictícios cada |
| `momento.py` | Esquadrão Momento: 10 robôs ao vivo com a regra de 28 dias, um por moeda |
| `ouro.py`, `repique_vivo.py` | Robô do ouro ao vivo: só compra no recuo, regra congelada em 30/12/2026, e a mesma regra no passado |
| `cacador.py`, `cacador_vivo.py`, `cacador_teste.py` | Caçador: nota de 0 a 10 para cada entrada, varredura de hora em hora em 42 ativos e o teste da nota |
| `cenarios.py`, `cenarios_vivo.py`, `kronos_cenarios.py`, `kronos_raiox.py` | Cenários do Caçador: Kronos e replay dizem a chance de bater no alvo antes do stop, o teste e o raio-x do viés do Kronos |
| `ajuste.py` | Ordem no ajuste do dia anterior, regra do vídeo de investidor.tubiare |
| `pesquisa.py` | A regra da Tendência em seis tempos de candle |
| `pesquisa_nova.py` | As 9 regras lentas e a prova única de 2026 |
| `repique.py`, `repique_limite.py`, `repique_ouro.py`, `repique_stop.py` | Venda no repique: a mercado, com ordem limite, o ouro contra horas sorteadas e o tamanho do stop |
| `virada.py` | Virada do estocástico com IFR, com e sem parcial no alvo |
| `diretoria.py` | Auditor de risco, Advogado do contra e Relatório das 7h |
| `kronos_motor.py`, `kronos_vivo.py` | Kronos (modelo de IA para candles, licença MIT) rodando ao vivo a cada 4 horas; os leques ficam no ramo `previsoes` |
| `docs/laboratorio.html` | Laboratório em 3D: os 42 ativos por força e, acima, o DNA da regra com os seis agentes |
| `priceaction.py`, `priceaction_vivo.py` | Price action: 12 figuras como regra exata, o teste delas e o radar de 4 em 4 horas nos 42 ativos |
| `docs/priceaction.html` | As 12 figuras em 3D, num caso real do Bitcoin, com o placar do teste e o radar |
| `metade.py` | Desafio 1 do Anderson: preço parado, saída e compra na metade da subida, no 4 horas |
| `sma20.py` | Desafio 2 do Anderson: acima da média de 20 comprado, abaixo vendido, no 1 hora |
| `duas_medias.py` | Desafio 3 do Anderson: duas SMAs, 138 combinações, períodos escolhidos com o passado e provados no ano seguinte |
| `lateral.py` | Filtro de mercado lateral (ADX de 14 abaixo de 25 não abre posição) na SMA de 20 e nas duas SMAs |
| `vwap9.py` | Regra de um vídeo: cruzamento da VWAP da sessão com a EMA de 9, candles de 3 minutos, no S&P 500, no ouro e em 20 criptos |
| `doze.py` | As estratégias de um post: EMA 20/50, Bollinger, IFR de 2, pares, rotação dos 3 melhores, abertura de 30 minutos, grade, formador de mercado e arbitragem |
| `rotacao_final.py` | Prova final da rotação dos 3 melhores em 2025 e 2026, com o desconto do Bitcoin |
| `conferidor_dados.py` | Retornos mês a mês da rotação, em `docs/quant.json`, para o conferidor de estratégia do Quant Trading Math |
| `xrp05.py` | XRP05 Delta, o robô que liderava a mesa do Anderson: conta fantasma ao vivo e teste de 2021 a 2025 |
| `mercados.py`, `mercados_final.py` | 4 regras em 32 mercados no diário (índices, matérias-primas e moedas, preços do Yahoo) e a prova final da única candidata |
| `mercados_hora.py`, `cacador_mundo.py`, `ouro_confere.py`, `dukas.py` | Robô do ouro e Caçador em ouro, índices e 22 mercados no gráfico de 1 hora, com o histórico da Dukascopy lido devagar e guardado só no cache |
| `docs/mundo.html` | Globo em 3D com o resultado de cada regra em cada mercado |
| `financiamento_vivo.py` | Robô do financiamento ao vivo, em conta fantasma: três contas de US$ 1.000 na OKX, com a mesma classe do teste. Vale a conta "sempre" |
| `docs/financiamento.html` | O robô do financiamento em 3D: a gangorra de cada moeda, o cofre das taxas e a prova de 90 dias |
| `financiamento.py` | Comprar a moeda e vender o futuro para receber a taxa de financiamento: 3 regras em 83 moedas, contra a renda fixa em dólar |
| `erros.py` | O inverso de todas as regras, a autópsia de 61.650 operações e o Professor, que tenta aprender com elas |
| `corrigida.py` | A regra corrigida pelos erros, um passo de cada vez |
| `carteira.py` | Quem entra, quem fica de fora e quem passa na frente. O teste do passado e o Caçador ao vivo usam a mesma função |
| `atraso.py` | O Caçador de 2021 a 2025 refeito com o preço real de 1 minuto, de 5 a 60 minutos depois da abertura |
| `docs/erros.html` | Inverso, autópsia, regra corrigida, Professor e financiamento em 3D |
| `aprendiz.py`, `aprendiz_vivo.py` | Crítico, Evolutor e Juiz: aprender com as operações fechadas. As respostas do Anderson ficam em `aprovacoes.json` |
| `forca_teste.py` | Entrar só nos ativos mais fortes ou mais fracos: teste como filtro do Caçador |
| `pepper.py`, `pepper_ouro.py` | Ponte com a conta demo da Pepperstone (cTrader Open API) e o robô do ouro nela, espelhando a decisão da estação |
| `agitacao.py`, `kronos_agitacao.py` | Kronos contra ATR: quem prevê melhor o tamanho do movimento |
| `kronos_prever.py`, `kronos_teste.py`, `kronos_certeza.py` | O teste do Kronos com a nossa régua, de 07/2024 a 12/2025, e só com quase certeza |
| `demo_okx.py` | Ligação com a demo da OKX |
| `cacador_novas.py` | O Caçador, sem mudar a regra, nas moedas de janeiro de 2021 em que ele nunca foi testado, com o financiamento que foi pago de fato |
| `taxas.py` | Mede na OKX o financiamento real de 3 meses e a distância entre compra e venda |
| `balanco.py` | Ações do S&P 500 depois do balanço: seguir a surpresa por até 20 pregões, com a data e a hora da SEC |

## Diário do projeto

**Critério de aprovação, escrito antes de cada pesquisa:** lucro no período de estudo e no ano de conferência, mais de 95% dos sorteios vencidos no estudo e pelo menos 80% na conferência. Quem passa faz uma única prova num ano guardado.

**28/12/2026**

- Tendência e Acaso começaram às 13h de Fortaleza, com meta de 90 dias. Os 60 da Órbita contam da mesma hora.
- Mesma regra em seis tempos (15 min a 1 dia): nenhum passou. Os tempos curtos perdem para a taxa.

**29/12/2026**

- Órbita 60: motor próprio, conferido contra o original em 9.414 de 9.420 decisões. Nenhuma das 12 regras passou. A mais perto foi a Pulso de 1 dia (93% no estudo, 94% em 2025), que não se confirmou em 5 moedas novas (72%).
- Regras lentas: das 9, só o Momento de 28 dias passou no estudo e em 2025. Na prova de 2026 fez +0,6% e venceu 48% dos sorteios. Reprovada.
- 2026 já foi usado nessa prova. Daqui em diante, o teste limpo é o preço que ainda vai acontecer.
- Bybit Demo: recusa os servidores do GitHub e do ChatGPT. Funcionaria num computador ligado o tempo todo, numa rede que ela aceite.
- Esquadrão Momento no ar às 11h38 de Fortaleza: 10 robôs, um por moeda, com a mesma regra do teste e sem ajuste. Conta fantasma, 90 dias, comparado com uma frota que entra nas mesmas horas e sorteia o lado.

- Kronos (IA de candles): 16.390 previsões em 10 moedas, de 07/2024 a 12/2025. Acertou a direção em 51,1% (24 horas), 51,6% (3 dias) e 49,1% (7 dias). A faixa dele, que deveria conter 80% dos preços, conteve 31%, 38% e 45%; a do replay, que é só sorteio, conteve 82%, 80% e 80%. As 6 regras perderam no estudo. Reprovado, e 2026 não foi usado. Fica na Sala de Previsão como desenho, com o placar à vista.
- Kronos só com quase certeza (ideia do Anderson: entrar quando 95% ou mais dos futuros apontam para o mesmo lado): com 99% de certeza, acertou 51,6% de 2.065 previsões de 24 horas; no XRP, 45,6% de 206. As 3 regras perderam nos dois períodos ou empataram. Reprovado.
- Auditor de risco, Advogado do contra e Relatório das 7h no ar.
- Virada do estocástico com IFR (inspirada nas entrevistas de José Mograbi; os parâmetros são nossos). Semanal: +3,4% de 2021 a 2024 e −0,6% em 2025, venceu 94% dos sorteios. Diário: +5,3% e +0,9%, mas venceu só 3%. Nenhuma das 4 versões passou, e 2026 não foi usado. O que ficou: vender metade em 2 vezes o risco e subir o stop para a entrada cortou a pior queda de 2021 a 2024 em 41% (semanal) e 53% (diário), abrindo mão de 23% e 18% do lucro. Testar essa gestão nas próximas regras.
- Venda no repique (desenho que o Anderson marcou no ouro): 1D e 4h em baixa, subida até a MA28 de 1h, falha. A regra reconheceu as quedas de 29 e 30/12 no ouro. Em 10 criptos com alvo de 2 para 1: 37,8% de 537 vendas em 2021 a 2024 (−0,5%) e 32,8% de 119 em 2025 (−1,2%). No ouro: 4 de 14 desde 04/2025, com a taxa comendo 31% do risco de cada operação, porque o stop fica muito perto. As 2 saídas foram reprovadas, e 2026 não foi usado nas criptos.
- Repique com ordem limite na MA28 de 1h, stop de 1 ATR de 4h e alvo de 2 para 1. Criptos: −21,1% de 2021 a 2024 e −6,9% em 2025, reprovada. No ouro (XAUT, desde 07/2022, custo da Pepperstone), as vendas acertaram 22,6% de 93 (−US$ 209 em conta de US$ 1.000) e as compras, 43,7% de 197 (+US$ 217). O custo caiu de 31% para algo entre 4% e 10% do risco (vendas). As compras vencem 99,5% (XAUT) e 98,6% (contrato XAU) dos sorteios em horas quaisquer, mas só 82% e 29% dos sorteios em horas da mesma tendência. A primeira versão desta linha dizia 97,5% e 52%: o sorteio descartava operações que se cruzavam, sobravam as curtas e a regra parecia melhor. Corrigido e conferido em 100 mundos de sorte pura, com teste em `testes/test_repique_ouro.py`. A ideia nasceu depois de ver o resultado, então não está aprovada. Confirmar com o ouro de antes de 2022, no histórico do MetaTrader, que ninguém olhou ainda.
- Stop mais largo (pergunta do Anderson), risco sempre de 1%. Compras no XAUT: com o alvo parado, o acerto sobe de 44% para 52% com stop 1,5 vez maior e o lucro fica igual (+217 e +222). Com o alvo andando junto, 48% e +394; com 2 vezes, 52% e +416. Contra horas da mesma tendência, o stop de 1,5 vence 94,5% no XAUT e 67% no contrato XAU, sem chegar a 95%. As vendas perdem em todos os tamanhos, no ouro e nas criptos. São 24 combinações olhadas em dados já vistos, então o melhor número não está aprovado. Tabela em `docs/repique_stop.json`.

- 30/12/2026: entra no ar o robô do ouro (`ouro.py`), no cofre da estação. Compra limite na MA28 de 1h com 1D e 4h em alta, stop de 1,5 ATR de 4h, alvo em 2 vezes o risco, custos da Pepperstone, preço do contrato XAU-USDT da OKX. No passado a regra exata fez +152,90 em 56 operações no contrato (desde 04/2025) e +394,40 em 157 no XAUT (desde 07/2022). Ao lado roda "sem esperar o recuo", que compra na hora: no passado ganhou mais no total (+273,60 e +495,10), com o dobro de operações e queda maior (88 contra 40 e 130 contra 88). Se a espera não ganhar dela ao vivo, o que presta é a tendência. O preço que ainda vai acontecer é o teste limpo.

- Ordem no ajuste do dia anterior (vídeo de investidor.tubiare, mini índice, alvo e stop de 0,5%), levada para o ouro, BTC e ETH: reprovada. Ouro em token desde 07/2022: 668 operações, −277 em US$ 1.000 com custo da Pepperstone e −109 sem custo. BTC −1.181 e ETH −1.018 de 2021 a 2025, quase tudo custo (+34 e +154 sem custo). O mini índice do vídeo não foi conferido: faltam os preços da B3.
- **Caçador** (ideia do Anderson: só entradas perfeitas). Nota escrita antes do teste, 20 criptos. Entradas de nota 9 ou 10: 230 de 2021 a 2024, 39,1% de acerto, +234,36, vence 95,2% dos sorteios; 60 em 2025, 40,0%, +81,71, vence 75,2%. **Não aprovada por pouco:** a conferência pedia 80%. Foi a única faixa com lucro nos dois períodos (por entrada, sem fila: nota 3 a 6, −0,06 e −0,42 risco; 7 e 8, −0,06 e −0,12; 9 e 10, +0,13 e +0,15). As de nota alta vencem 96,5% e 96,9% das escolhas ao acaso entre as mesmas entradas. Pior queda no estudo: 231, quase igual ao lucro. A marca "lado certo da média de 4 horas" saiu sempre verdadeira na confirmação e não separa nada; a que mais separou foi o candle de confirmação forte. A nota fica congelada assim. Ao vivo desde 30/12/2026 em `docs/cacador.html`, com uma conta para as notas 9 e 10 e outra para o resto. A prova de 2026 das criptos não foi usada.

- Cenários no Caçador (ideia do Anderson): 300 futuros do Kronos e 300 do replay para cada uma de 806 entradas em 20 criptos, de 07/2024 a 12/2025. **Nenhum dos dois ajudou a escolher**, então não entram na nota. Certeza de que as aprovadas rendem mais: Kronos 13,9% e 27,9%, replay 77,9% e 1,6% (pedia 95% e 80%). Chance dita de bater no alvo antes do stop contra a real: Kronos 4% e 32%, replay 38% e 32%. Raio-x em 48 entradas: o Kronos prevê sempre a volta à média dos últimos 78 dias. Nas compras (ativo em alta) o fim médio dos futuros dele fica 10 riscos abaixo do preço, e nas vendas, 12 acima. Como o Caçador segue a tendência, os dois quase sempre discordam. Entram na página como informação, com esse histórico ao lado, e cada entrada confirmada ao vivo fica registrada em `docs/cenarios_vivo.json`.
- Achado no mesmo teste: as 54 entradas de nota 9 e 10 de 07/2024 a 06/2025 perderam juntas uns 15 riscos, e as 40 de 07 a 12/2025 ganharam uns 5. O lucro da nota alta não é constante.

- Kronos contra ATR: ele sabe quanto o preço vai balançar? Mais de 16 mil previsões, 10 moedas, de 10/2024 a 12/2025, 24 horas, 3 dias e 7 dias. **Reprovado nos três prazos**, pelas duas medidas (a faixa dos finais e o balanço dentro do caminho): errou de 8% a 48% mais que o ATR nos dois períodos. Somado a uma conta simples de agitação passada, também não passou. A segunda medida foi escrita depois de ver a primeira perder. Tabela em `docs/agitacao.json`.
- Achado no mesmo teste: a conta simples (agitação de 24 horas, 7 e 28 dias juntas) erra 7% menos que o ATR para as próximas 24 horas, nos dois períodos (certeza de 99,8% e 99,1%). Em 3 e 7 dias não passou. Prevê melhor, mas ainda não provou que melhora o resultado de robô nenhum.
- Pepperstone demo: a cTrader aceita os servidores do GitHub (a Bybit não aceitava). Pedido de acesso "Robo Fantasma" enviado em 30/12/2026, esperando aprovação da Spotware. O robô do ouro para a demo está escrito e conferido contra uma corretora de mentira e contra as definições oficiais das mensagens, mas **desligado**. Para ligar: 1) aprovação; 2) `CTRADER_ID`, `CTRADER_SECRET` e `CTRADER_TOKEN` nos Secrets, liberando só a conta demo na hora de gerar o token; 3) rodar "ver" e depois "ensaio"; 4) variável `PEPPER_LIGADA` = `sim`. O token vence em 30 dias.

- **Crítico e Evolutor** (post de matheushunoff que o Anderson mandou, com prova antes de mudar). 3.452 entradas do Caçador, de todas as notas, em 20 criptos de 2021 a 2025, vividas na ordem em que aconteceram. Regra fixa: −0,10 risco por operação em 3.086. Método do post, que troca a cada revisão pelo melhor backtest: 11 mudanças empilhadas, sobraram 86 operações, −0,04, 63% de certeza de que ajudou. O nosso, uma mudança por vez e só com prova em operações novas: 1 mudança em 5 anos ("só com candle de confirmação forte"), −0,06 em 2.192, 91,5% de certeza. A régua pedia 95%: **aprender com os erros não está provado**, e nenhum dos três deu lucro.
- A pista do candle forte foi bem de 2021 a 2023 (+0,08, +0,24 e +0,29 risco por operação) e mal em 2024 e 2025 (−0,29 e −0,02). Entrou como primeiro desafiante ao vivo, do zero, desde 30/12/2026. Primeira revisão em 30/03/2027. Nada muda sem o Anderson aprovar.
- Força relativa de 7 dias como filtro do Caçador (vídeo de arwazaz_): **reprovada**. Os líderes renderam mais que os outros com 91,4% de certeza no estudo e 60% em 2025 (pedia 95% e 80%), e perderam nos dois períodos. Fica só como desenho no Laboratório.

- **Price action** (pedido do Anderson: procurar documentação na web, implementar e testar). 12 figuras escritas como regra antes do resultado: pin bar, engolfo e estrela em zona de suporte ou resistência, inside bar, segunda entrada de Al Brooks, rompeu e retestou, rompimento falso (Turtle Soup), fair value gap, order block, rompimento de 20 candles, fundo e topo duplo e NR7. Gráficos de 4 horas e 1 dia, alvo de 2 vezes o risco, 20 criptos, 61.845 operações de 2021 a 2025. **Nenhuma das 24 passou.** Mais perto: rompimento de 20 candles no diário (+0,115 risco por operação em 969 e 95,6% de certeza no estudo; −0,008 em 190 e 65,7% em 2025) e fundo ou topo duplo no diário (lucro nos dois períodos, +0,129 e +0,093, mas só 70,7% e 63,9% de certeza).
- Achado no mesmo teste, agrupado depois de ver o resultado (pista, não prova): as três figuras de rompimento renderam 0,07 risco a mais que entrar em outra hora da mesma tendência, nos 5 anos, com 99,8% de certeza, e mesmo assim terminam em −0,008, porque a taxa leva a vantagem. Reversão (pin bar, engolfo, estrela, rompimento falso) e continuação não ganharam da comparação. Estar numa zona de suporte ou resistência quase não mudou o pin bar e o engolfo no 4 horas. Combina com testes publicados na web, que também acharam rompimento melhor que repique em zona.
- Exigir uma dessas figuras nas 24 horas antes da entrada não melhorou o Caçador: 80,1% e 16,2% de certeza.
- Conferência em mercado inventado antes dos preços reais: a primeira versão da comparação sorteava entre os candles em que a tendência continuou e dava vantagem falsa ao inside bar e ao NR7. Corrigida. Em 60 mercados de pura sorte, 15% deram alguma falsa "candidata" e 7% alguma falsa "aprovada", o esperado para 24 tentativas.
- Radar em `docs/priceaction.html`: só leitura, não abre operação nem fantasma. 2026 continua guardado.

- **Outros mercados** (pedido do Anderson: índices etc.). As regras que chegaram mais perto nas criptos, sem ajuste, em 12 índices, 10 matérias-primas e 10 moedas, candles diários de 2005 a 2024. **11 de 12 reprovadas.** A pista dos rompimentos de 30/12 não se confirmou fora das criptos (−0,09 risco por operação em 8 mil; 48% de certeza juntando tudo). Stop móvel (Canal de 20 dias): −0,11. Momento de 28 dias: −0,08. Vender índice foi o pior de tudo: −0,21 a −0,76 por operação.
- Momento de 12 meses em matérias-primas virou candidata (98,5% e 80,8%) e foi para a prova final em 2025 e 2026, com critério escrito antes: +7,8 riscos em 49 operações, mas 54% de certeza, e pedia 80%. **Não passou.** Sem as 5 maiores operações, 2005 a 2024 dá prejuízo, e com 9, 15 e 18 meses a regra perde. Os preços de 2025 e 2026 das matérias-primas estão gastos; os de índices e moedas seguem guardados.
- Erro corrigido no caminho: a primeira rodada perdia as segundas-feiras de verão nos futuros e moedas (12% dos dias). A regra não mudou, só a leitura da data.
- **O robô do ouro não se confirma no ouro à vista.** Dukascopy, 1 hora, de 01/2010 a 12/2026: 347 operações, 36% de acerto, −5,6 riscos. No mesmo período em que o token XAUT da OKX dava +59 riscos em 157 operações, o ouro à vista deu cerca de +4 em 113. A diferença é o preço da OKX, que negocia no fim de semana e muda médias e oscilações; trocar o dia de Nova York por UTC não altera. **Os números anteriores do ouro (+152,90 e +394,40) valem para a OKX, não para a Pepperstone.** O robô segue ao vivo até o fim dos 90 dias, sem mudar.
- **Caçador (notas 9 e 10) em mercado novo: reprovado.** Em Nasdaq, S&P e DAX ficou positivo (+0,16 em 65 operações, 42% de acerto), então a pergunta foi para 22 mercados que ele nunca viu, escrita antes: 340 operações de 2012 a 2024, 32% de acerto, −0,15 por operação, 27% e 54% de certeza. Índices −0,08, matérias-primas −0,09, moedas −0,22. O bom resultado nos 3 índices era amostra pequena. Nas criptos ele segue como o que chegou mais perto, sem aprovação.
- Resumo do dia: as regras de gráfico que quase passaram nas criptos não ganham em nenhum outro mercado. Página em `docs/mundo.html`.
**31/12/2026**

- Financiamento (comprar a moeda, vender o futuro, receber a taxa), Bitcoin e Ethereum sempre ligados: 7,7% ao ano de 2021 a 2023 e 5,9% de 2024 a 2025, contra 2,4% e 4,6% da renda fixa em dólar. Certeza de 87% e 84%; precisava de 95% e 80%. Em 2025 rendeu 3,1%, menos que a renda fixa. As outras duas versões também reprovaram. É a primeira ideia com lucro nos dois períodos. O teste não mede corretora quebrando nem futuro fechado à força. 2026 continua guardado.
- O inverso de todas as regras: 69 inversos (50 nas criptos, 15 no diário de outros mercados, 4 no gráfico de 1 hora), nenhum passou. Nas criptos, a cada $100 arriscados: regra −$7, lado contrário −$7, stop trocado por alvo −$4.
- Autópsia de 61.650 operações, a cada $100: a direção rendeu +$1 antes da taxa, e a taxa levou $8,50. 31% dos stops foram violinada; 23% das perdas já tinham andado 1 risco a favor; 36% quase não andaram.
- Valeram no estudo e em 2025: stop mais largo, candle de sinal grande e cheio, volume acima do normal. Mudaram de lado em 2025: Bitcoin na mesma tendência, já vir andando a favor e estar na ponta da faixa.
- Professor (aprende com 28 informações quando seguir, inverter ou ficar fora): +$52 no que já tinha visto e −$3 nos quatro anos que não viu. 2025 sozinho deu +$7, com 88% de certeza. Reprovado.
- Regra corrigida (rompimento e fundo ou topo duplo, com volume, stop de 1,5 oscilação e ordem limite): +$3 no estudo (75%) e −$3 em 2025 (38%). Antes das correções era +$2 e −$4. Reprovada, e 2026 não foi usado. Página em `docs/erros.html`.

- Análise de fora, trazida pelo Anderson, conferida linha por linha. Os números batem: com o teto de 5 vagas, o Caçador de 2025 cai de +8,17 para +6,19 riscos. O teto recusou uma única operação em 5 anos, essa de 2025.
- O sinal aparece ao vivo de 3 a 57 minutos depois da abertura (19 no meio, em 17 horas). Teste com o preço de 1 minuto: nas 289 operações de nota 9 ou 10, média de +0,105 risco na abertura e +0,115 vinte minutos depois. Em todas as 3.400 entradas, esperar 20 minutos mudou +0,013 por operação, com erro de 0,011: nada. O atraso não é o problema. O que falta é número: a certeza de lucro está em 87%, e com essa margem seriam precisas umas 500 operações para chegar a 95%.
- Caçador ao vivo passou a gravar a hora e a cotação do momento em que viu cada sinal, com uma conta ao lado nesse preço. Sinal visto mais de uma hora depois é "replay" e fica fora dela. O painel mostra também as recusadas por falta de vaga. A regra e as duas contas não mudaram.
- Evolutor mostra o efeito na conta de nota 9 ou 10. No passado, exigir candle forte mudou 35 de 289 decisões em 5 anos: evitou 24,9 riscos de perda, custou 17,7 de ganho, e quem entrou na vaga perdeu 3,3. Saldo de +3,95. Revisão sem dado suficiente fica no diário como inconclusiva.
- Ponte da Pepperstone, ainda desligada: a trava de 20% passou a contar a posição aberta, e cada ordem entra num livro com o preço da OKX, a cotação da Pepperstone e o preço executado, ou "não entrou".

- Robô do financiamento no ar às 8h55 de Fortaleza, em conta fantasma, a pedido do Anderson. Antes de ligar, o programa ao vivo foi comparado com o do teste em quatro mercados inventados: mesmas operações, diferença menor que 0,0002%. Vale a conta "sempre" (Bitcoin e Ethereum ligados o tempo todo), com revisão em 31/03/2027: render mais que o título de 3 meses dos Estados Unidos, queda de no máximo 2% e nenhuma liquidação. As contas "paga" e "varre" só informam.
- Começou numa fase fraca: na média de 7 dias, o Bitcoin paga 3,1% ao ano na OKX e o Ethereum 2,3%, o que dá 1,8% sobre a conta, contra 4,3% da renda fixa. A entrada custou US$ 1,04.
- A OKX não publica os fechamentos forçados, então a página acompanha o fundo de proteção dela, que encolhe antes deles.

- Ações depois do balanço (`balanco.py`), aprovado pelo Anderson: regra e régua publicadas antes de rodar. Em mercados inventados, a pura sorte passou 0 de 40 vezes e a vantagem plantada, 10 de 10. As datas vêm da SEC, com o e-mail de contato no Secret `SEC_CONTATO`; o Yahoo não traz as datas dos balanços.
- Resultado: **reprovado.** 451 das 500 empresas do S&P 500 de janeiro de 2021 (46 não têm mais código na bolsa e 3 ficaram sem preço), 11.429 balanços. Seguir a surpresa perdeu $8 a cada $100 arriscados de 2021 a 2024 (2.025 operações, 43% de acerto) e $12 em 2025 (411 operações), com prejuízo nos cinco anos. Sem custo nenhum seria +$2 e −$3: não há vantagem para a taxa comer. Só compras: zero no estudo e −$18 em 2025. Só vendas: −$15 e −$8. Lado contrário: −$17 e −$13.
- Com os 5.000 do plano, 3% por operação: desligaria em 16/12/2022 com 3.218, e em 2025 terminaria com 4.076. 2026 não foi usado. A regra não foi ajustada depois do resultado.
- **Erro na taxa, achado porque o Anderson desconfiou.** Os testes cobravam 0,03% por dia de financiamento, estimado, e quase todos dos dois lados. O real, medido na OKX em 3 meses (`taxas.py`): perto de zero em 60 ações e 0,006% por dia no meio das 30 criptos, e um lado paga ao outro. Nas ações, a distância entre compra e venda é que é grande: 0,2% no meio, medida antes da abertura da bolsa. A taxa de negociação usada (0,055%) também estava um pouco acima da OKX (0,05%). Os números antigos do diário ficam como foram escritos; a correção muda pouco nas regras de poucos dias.
- Balanço com o custo medido: −$4 no estudo e −$9 em 2025, no lugar de −$8 e −$12. Segue reprovado, e sem custo nenhum também perde em 2025.
- **Caçador em 66 moedas novas** (`cacador_novas.py`), regra congelada, com cada pagamento de financiamento da época: **reprovado.** −$8 a cada $100 no estudo (720 operações, 33% de acerto) e −$15 em 2025 (133). Sem custo nenhum: −$1 e −$7. Compras: −$26 e −$53. Vendas: +$8 e −$2, com 68% de certeza nos 5 anos, só informação.
- Nas 20 moedas antigas, com os preços da Binance, a margem é de +$8 (78% de certeza), e a correção da taxa muda menos de $1. As 80 juntas, com o limite de 5 posições: −$3 em 1.050 operações. O lucro das 20 antigas não se repetiu.
- Com os 5.000 do plano, o Caçador nas moedas novas desligaria em 21/04/2021 com 2.995, ou, começando em 2025, em 07/11/2025 com 2.878. 2026 não foi usado. Os robôs ao vivo não mudaram.
- As moedas recém-listadas saíram do plano: entre os cerca de 100 contratos novos que a conta da OKX Austrália mostra, só 2 são criptos.

**02/01/2027**

- **XRP05 Delta** (`xrp05.py`, pedido do Anderson): volta à média no XRP de 1 hora, o robô que liderava a mesa da Órbita com +121,92 em 6 operações. Regra e régua publicadas antes de rodar. **Reprovado.** 3.149 operações de 2021 a 2024 (44,1% de acerto, −0,16% da posição por operação) e 799 em 2025 (41,7%, −0,21%), com prejuízo nos cinco anos. Certeza de lucro menor que 1% nos dois períodos. 5.000 viram 4.210 no tamanho da mesa e 68 com até 1% de risco. Sem custo nenhum também perde (−0,07%). Bitcoin, Ethereum, Solana e Litecoin com a mesma regra: prejuízo nos dois períodos.
- Conferência com a mesa: com o preço da OKX, de 29/12 às 19h de 01/01, o programa fez 9 operações e 6 acertos, que somam 114,76 em posições de 2.500; a mesa dizia 6, 5 e 121,92. A perda seguinte também apareceu (−38,20; a mesa caiu 39,62). O número de operações não bate, provavelmente porque a mesa descansa entre uma e outra. Com pausa de 2 candles a regra também reprova.
- Cinco acertos em seis seguidas aparecem em 5% das janelas da própria regra, que no fim perde. Com 60 robôs competindo, alguém sempre mostra isso.
- XRP05 no ar em conta fantasma desde as 11h de Fortaleza, 90 dias, nos dois tamanhos. Central no ar em `docs/central.html`.

**Próximo passo:** acompanhar os 90 dias ao vivo. A regra não muda no meio do caminho.

**Combinado para quando houver um PC ligado o tempo todo:**

1. Central de comando em tela cheia: estação, Sala de Previsão e Relatório das 7h, com os robôs rodando no próprio PC.
2. MetaTrader 5 em conta demo da Pepperstone, com a estação lendo a conta direto da corretora.
3. ~~Testar a compra no recuo com o ouro de antes de 2022.~~ Feito em 30/12/2026 com a Dukascopy: não passou.
4. Treinar o Kronos com cripto só se aparecer um motivo novo: ele já perdeu na direção, na escolha das entradas e no tamanho do movimento, e quem treinou relata que a direção quase não melhora. Dá para treinar de graça no Kaggle, sem comprar placa.
5. Conferir a ordem no ajuste no mini índice, com os preços da B3 pelo MetaTrader de uma corretora brasileira.
6. Risco de no máximo 1% por operação e stop gravado na corretora.

**Dinheiro de verdade:** só entra em discussão se uma regra passar no critério e também ganhar com folga ao vivo.

- **Desafio 1 do Anderson, `metade.py`: reprovado.** Preço parado 1 dia no 4 horas, saída forte, compra na metade da subida, alvo de 2 para 1 (a venda é o espelho). 86 moedas, 13.717 operações. A cada $100 arriscados: +$5 de 2021 a 2024 (39% de acerto, certeza de 81%, pedia 95%) e −$11 em 2025 (33%). Bitcoin sozinho: −$22 em 172. Esperar a metade foi melhor que entrar já na saída (+$2 contra −$2 nos 5 anos), pista e não prova. Ter outro fundo na mesma região não ajudou. A comparação com outros momentos saiu em branco por um defeito, já corrigido no programa e não rodado de novo; não muda o veredito.
- **Desafio 2, `sma20.py`: reprovado.** Acima da média de 20 comprado, abaixo vendido, 1 hora, sempre posicionado. Bitcoin: 5.463 operações em 5 anos, 20% de acerto, 5.000 viram 3; sem custo, 7.100. Ouro à vista: 3.537 operações, 5.000 viram 1.504; sem custo, 6.273. 86 criptos: −0,19% por operação.
- **Desafio 3, `duas_medias.py`: reprovado.** 138 combinações de duas médias, escolha feita só com o passado e provada no ano seguinte, de 2022 a 2025. Com 5.000: criptos 4.174, Bitcoin 4.468, ouro 5.739, mas no ouro todo o lucro é uma única compra em 2025. A melhor combinação olhando tudo de uma vez mostraria 20.738 nas criptos e 22.398 no Bitcoin: é o overfitting. Em preço sorteado a mesma busca "acha" 24% ao ano e entrega −0,7% no ano seguinte.
- Ressalva do ouro: o financiamento de 0,03% por dia é estimado e pode estar alto. Mesmo com custo zero a escolha ano a ano não passa: 87% de certeza de 2022 a 2024, e pedia 95%. 2026 não foi usado para escolher nem para julgar.
- **Filtro de mercado lateral, `lateral.py`: não aprovado.** ADX de 14 abaixo de 25 não abre posição nova. Bloqueia perto de metade do tempo. Na SMA de 20: Bitcoin de 5.000 para 34 (sem filtro, 3), ouro 2.388 (sem filtro, 1.504). Melhora só por operar menos: o mesmo filtro atrasado 90 dias, errado de propósito, fez 69 e 2.126, e o acerto por operação sem custo não melhorou.
- Nas duas SMAs, escolha ano a ano de 2022 a 2025: ouro piorou (5.739 para 3.475), Bitcoin piorou (4.468 para 3.036), criptos melhoraram (4.174 para 6.683, contra 2.566 do filtro errado). Nas criptos a escolha foi a mesma nos quatro anos: cruzamento 50/300 no 4 horas. Lucro nos dois períodos, mas 75% e 77% de certeza (pedia 95% e 80%) e queda de 52% no caminho. É a pista mais forte do dia, entre oito comparações, e não é prova.
- Nos dias marcados, de 22 a 31/12/2026, o filtro piorou a SMA de 20 no Bitcoin: 15 operações e −10,0%, contra 30 e −4,2%. O ADX só avisa depois que o movimento andou.

- **VWAP e EMA de 9, `vwap9.py`: reprovado no S&P 500 e nas criptos.** Regra de um vídeo, candles de 3 minutos, 2021 a 2025. S&P 500 no pregão: 4.376 operações, 31% de acerto, −0,0085% por operação; 5.000 viram 3.419, e 5.296 sem custo nenhum. Só empataria com custo de 0,0008% por ponta; o usado foi 0,005%. 20 criptos: 287.144 operações, +0,003% sem custo e −0,14% com custo. Bitcoin: 5.000 viram zero.
- O S&P da Dukascopy está sem alguns dias por recusa do servidor (13/11/2025 pelo menos). O ouro parou em janeiro de 2024 pelo mesmo motivo e foi posto para rodar de novo, mais devagar, com a mesma regra. O stop de −30% do vídeo é do preço da opção e não foi testado.
- **VWAP e EMA de 9 no ouro à vista: reprovado.** 10.571 operações de 2021 a 2025, 22% de acerto com custo, −0,026% por operação nos dois períodos; 5.000 viram 307. Sem custo nenhum também perde: 4.313. Falta o dia 04/11/2025, recusado pelo servidor. Com isso a regra do vídeo está reprovada nos três mercados.

- **As estratégias do post de arwazaz_, `doze.py`: 18 de 19 tentativas reprovadas.** Com 5.000. Mercados de 2005 a 2024: EMA 20/50 em índices 5.112, Bollinger em índices 8.266, IFR de 2 em índices 6.263 (68% de acerto e 89% de certeza, a mais perto delas), pares 3.017. Índices parados, sem custo, 21.210. De 2021 a 2025: abertura de 30 minutos no S&P 5.880 (perdeu em 2025), grade em Bitcoin e Ethereum 8.815 com lotes fixos (7.423 reinvestindo todo dia) (100% dos lotes vendidos com lucro e queda de 54%, contra 19.975 parado), formador de mercado zero, mesmo sem taxa, arbitragem 5.338 com só 107 chances em 5 anos.
- **Rotação dos 3 melhores: passou na régua (95,0% e 99,4%; 99,7% no total), a primeira do projeto, e passou na prova final de 2025 e 2026**, com critério escrito antes: 5.000 viram 6.278, contra 5.561 dos 7 em partes iguais e 5.261 da mistura parada com os mesmos pesos médios; certeza de 81,9% e 86,2%, pedia 80%.
- O que pesa contra a rotação: a régua original favorece listas com um ativo que disparou (em mundo inventado, sem vantagem nenhuma, aprovaria 22 de 40). Contra a mistura parada, de 2005 a 2024, a certeza cai de 99,7% para 93,2%. Sem o Bitcoin perde da mistura parada (7.628 contra 9.506). Nos 32 mercados, sem ninguém escolher a lista, também perde (5.633 contra 7.500). Em 2026 perdeu 12,7%, com queda de 33%. Situação: candidata, só para conta fantasma.
- **Segunda opinião sobre a rotação, `conferidor_dados.py`:** 264 meses, de 2005 a 2026, no `check_strategy` do Quant Trading Math (github.com/51bodila/quant-trading-math). Sozinha, 99,9% de certeza e Sharpe 0,66. Com o desconto de umas 90 ideias testadas no projeto, 73%, abaixo dos 97,5% que ele pede. Rotação menos a mistura parada: 95,5% antes do desconto e 22% depois. Sem o Bitcoin: 92% e 14%. Continua candidata, só para conta fantasma. Com os preços lidos de novo, a prova de 2025 e 2026 dá 6.374, não 6.278; 2025 não mudou, e 2026 foi de 4.367 para 4.434. As comparações subiram na mesma proporção, e o veredito é o mesmo.
