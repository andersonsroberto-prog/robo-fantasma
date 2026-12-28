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

- `Robô` (Actions) roda sozinho depois de cada candle de 4 horas e atualiza o painel.
- `Teste no passado` (Actions, manual) testa de 2022 a 2025. O ano de 2026 fica guardado para uma única prova final.
- O painel é a pasta `docs`, publicada pelo GitHub Pages.

## Demo da OKX (opcional)

Crie a chave dentro do modo demo da OKX e guarde em Settings > Secrets and variables > Actions, com os nomes `OKX_DEMO_KEY`, `OKX_DEMO_SECRET` e `OKX_DEMO_PASSPHRASE`. Nunca escreva a chave em arquivo ou conversa.

**Para parar a demo:** crie um arquivo chamado `PARAR` na raiz do repositório. Na rodada seguinte o robô fecha as posições da demo e não abre outras. Apague o arquivo para voltar.

## Limites conhecidos

- A conta fantasma confere o stop pelos candles de 4 horas. A demo confere na hora.
- O teste no passado não inclui a taxa de financiamento.
- Se a conta demo só tiver Spot, ela copia apenas as compras. As vendas ficam na conta fantasma.
- `Ensaio da demo` (Actions, manual) compra e vende uns US$ 20 fictícios de bitcoin para conferir a conexão.
