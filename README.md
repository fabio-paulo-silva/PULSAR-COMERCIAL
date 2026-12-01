# PULSAR COMERCIAL

Painel diário do time comercial: % da meta, meta de hoje, onde está a perda (boletos × IPB × preço médio) e as prioridades de ação por loja e consultor.

## Como abrir
Dê dois cliques em **`Abrir PULSAR.bat`**. Ele roda `processar_dados.py` (lê as planilhas e gera `data/pulsar.json`) e abre o painel em http://localhost:8744.

## Pastas e arquivos
| Caminho | O que é |
|---|---|
| `Dados/<Mês>/cupom_venda_*.xlsx` | Vendas exportadas do Retaguarda GB (por cupom ou item a item) |
| `Metas/METAS <MÊS> VAREJO - VD.xlsx` | **Meta mensal** por loja do Canal Varejo (aba `VAREJO`) |
| `Metas/Metas_Canal_Loja.xlsx` | Meta **diarizada**, usada só para dar o formato de cada dia |
| `dCentros/dCentros.xlsx` | Cadastro de lojas e hierarquia (Regional, Praça, GVO) |
| `Plano BM/Plano_BM_2026.xlsx` | BM alvo (aba Acompanhamento), BM do cluster e meta de %B1 |
| `Ciclo/ciclo_atual.json` | Ações e agenda do ciclo vigente (trocar a cada ciclo) |
| `apps-script/` | Script e passo a passo da planilha Google onde ficam as ações registradas |

## Regra das metas
1. **Valor do mês:** vem da aba `VAREJO` do arquivo `METAS <MÊS> VAREJO...xlsx` do mês das vendas (ex.: `METAS OUTUBRO VAREJO - VD.xlsx`). O código `12175.1` (quiosque) soma na loja `12175`.
2. **Distribuição por dia:** a meta do dia = meta mensal × peso do dia na planilha diarizada (`Metas_Canal_Loja.xlsx`). Dias com meta zero na diarizada (loja fechada) continuam zero.
3. **Loja sem diarização** (em outubro: Ceará-Mirim 21270, Baraúna 23820 e Centro 7427): usa o formato médio das lojas da mesma praça.
4. **Sem o arquivo mensal do mês**, o painel usa a meta da própria planilha diarizada.
5. **Meta de hoje:** meta do dia + gap acumulado ÷ dias restantes com meta (contando hoje). Se a loja, ou o conjunto que está sendo visto, está acima do "deveria estar", fica só a meta do dia.

Para um novo mês: salve em `Metas/` o arquivo `METAS <MÊS> VAREJO - VD.xlsx` e mantenha a diarizada com as datas do mês.

## Outras regras de cálculo
- **Boletos de venda:** cupons "Efetivado" com receita ≥ R$ 1. Cupons de brinde (Ação de Fluxo) ficam à parte.
- **Itens:** sem a sacola. **IPB** = itens ÷ boletos; **preço médio** = receita ÷ itens; **BM** = receita ÷ boletos.
- **BM alvo da loja:** média do BM Alvo dos consultores da aba Acompanhamento do Plano BM (ponderada por boletos); sem consultor lá, o BM do cluster. Convertido para boleto de venda pela proporção de brindes da loja em jul–set.
- **Boletos que a meta pede** = meta ÷ BM alvo. **IPB e preço médio alvo** dividem o BM alvo na proporção de jul–set.
- **BT e BP:** % dos boletos com a tag "BOLETO TURBINADO" / "BOLETO PROMOCIONAL" na coluna Campanhas. Saudável: 32% e 30%.

## Painel do início do dia (regras de leitura)
- **Dados D-1:** as vendas vão até ontem; não há parcial do dia.
- **Meta de hoje (ritmo):** meta do dia da planilha + gap acumulado diluído nos dias que faltam (com meta). **Fecha o mês:** média simples por dia que falta para chegar a 100% da meta do mês.
- **Chips de data:** filete verde (≥ 100% da meta do dia), amarelo (90 a 99%), vermelho (< 90%).
- **Meta × realizado por dia:** barras = meta do dia, linha = realizado, rótulo = % de atingimento do dia.
- **Cards de prioridade:** valor em R$ = perda (ou potencial) da loja no período filtrado. Ação de fluxo da própria loja quando um canal (Calçada, VFL, WhatsApp, conversão do brinde) vale ≥ R$ 1 mil contra o cluster no ritmo; senão, a ação do ciclo.
- **Link direto da loja:** `?loja=ID` (ou `?gvo=`, `?praca=`, `?reg=`). O último filtro fica lembrado no navegador. Com uma loja filtrada, a aba Hoje mostra a meta de hoje por consultor (pela participação na receita do período, só quem vendeu nos últimos 7 dias).

## Comparação com o ano anterior
- Fonte: o arquivo do mesmo mês do ano anterior em `Dados/` (ex.: `Dados/Outubro 2025/cupom_venda_2025-10-01_a_2025-10-31.xlsx`). Sem arquivo, a comparação some do painel.
- Mesmas regras de cupom do mês atual (só efetivados, brinde fora, sacola descontada; em 2025 não havia a campanha da sacola nem a sacola como item).
- Mesmo dia do calendário (12/10 com 12/10) e só lojas com venda nos dois anos.
- Variação da receita = efeito boletos ((boletos 2026 − boletos 2025) × BM 2025) + efeito boleto médio (boletos 2026 × diferença de BM).

## Boletos contra o cluster
O indicador de boletos é **% dos boletos que a meta pede**: boletos de venda ÷ (meta do período ÷ BM alvo de venda). Compara lojas de tamanhos diferentes; a referência é a mediana das lojas do mesmo cluster no ritmo.
- **Onde está a perda:** cada caixa mostra se o indicador está maior ou menor que o mesmo período do ano passado e quanto isso vale em R$ (boletos + IPB + preço médio somam a variação da receita).
- **Cards do topo:** % da meta mostra a variação contra o ano passado até ontem; Projeção mostra onde o mês fecha se repetir a curva do ano passado; Meta de hoje mostra quanto as mesmas lojas venderam no mesmo dia do ano passado.
- **Gatilho "Caindo vs ano passado":** receita da loja 5% ou mais abaixo do ano passado nos mesmos dias (crítico ≤ −15%, alto ≤ −8%). A ação vai para o indicador que mais tirou receita (boletos, IPB ou preço médio) e a meta do dia é superar a venda do mesmo dia do ano passado.

## Aba Hoje: uma decisão por loja
- **Régua única:** a meta. Cluster e ano passado aparecem só como evidência ("Por quê").
- **R$ em risco hoje** (ranking de todas as visões) = meta de hoje − venda esperada se a loja repetir o ritmo dos últimos 7 dias (realizado ÷ meta do dia). Loja sem risco contra a meta, mas 8% ou mais abaixo do ano passado: em risco = venda do mesmo dia do ano passado − esperada.
- **Garantir (o número de hoje):** base = boletos do mesmo dia da semana da mesma semana do ano passado (364 dias antes: 14/10/2026, quarta = 15/10/2025, quarta). Boletos que a meta pede = meta de hoje ÷ BM alvo.
  - Se a meta pede até **+30%** de boletos sobre essa base: garantir esses boletos (no mínimo o mesmo do ano passado). Ação de fluxo: canal da loja ou item do ciclo.
  - Se pede mais de +30%: boletos ficam em +30% e o resto vem do **boleto médio** (BM = meta de hoje ÷ boletos com +30%, dividido entre IPB e PM na proporção atual). Ação: BT e BP no fechamento, combos presenteáveis e sarrafos do Compre e Ganhe do ciclo.
  - **Boleto médio máximo = o maior BM do cluster** (BM de venda no mês, entre as lojas do mesmo cluster com 200+ boletos; QDB fora): se o BM necessário passar disso, a meta é distribuída em mais boletos (além dos +30%) até o BM ficar nesse máximo. Vale também para os boletos e o BM necessários do card Meta de hoje e da hoje.html.
  - Sem base do ano passado (loja nova ou fim do mês): o indicador abaixo do alvo que mais tira receita.
- **Como (cards da aba Hoje):** listas fixas e diretas (`ACOES_BOL` e `ACOES_IPB` no index.html). Boletos: Potencializar Calçada Perfumada · Ativação de clientes via WhatsApp · Prospecção de vendas in company · Potencialização da Sacola Premiada na rua. IPB: Grande foco em BP e BT · Diminuição do % de B1 · Potencialização Boti Outlet · Revisar todas as alavancas do ciclo · Confecção de combos. Card que pede boletos e boleto médio mostra as duas.
- **Registro:** a ação registrada pelo card leva o indicador (coluna gatilho) e a meta ("Meta: 82 boletos hoje" na descrição). O **placar de ontem** compara essa meta com o que a loja (ou o consultor) fez no dia.
- **A tela se adapta ao filtro:** com loja = visão do gerente (1 decisão, meta por consultor, ações da loja); com GVO = as lojas do GVO; sem loja nem GVO = rede, regional ou praça, com a tabela de GVOs fora do trilho.
- **Aba Entender:** árvore da perda, comparação com o ano passado, meta × realizado por dia, ciclo × lojas e ações do mês.

## Penetração de BT e BP
- **BT** = boletos com a tag Boleto Turbinado ÷ boletos com item pago (o brinde da Ação de Fluxo sem compra fica fora). Saudável: 32%.
- **BP** = boletos com a tag Boleto Promocional ÷ boletos elegíveis, a partir de R$ 120 (sarrafo). Saudável: 30%. O `processar_dados.py` grava os elegíveis por dia em `bpe`.

## Cards do topo
- **% da meta:** atingimento do mês, balão "Deveria estar" (verde acima, vermelho abaixo), meta do mês e variação contra o ano anterior.
- **Projeção:** % de fechamento e se fecha acima ou abaixo.
- **Meta de hoje = meta diarizada + gap**, com os boletos, BM e IPB necessários (mesma regra do "Garantir": boletos até +30% sobre o mesmo dia da semana do ano passado) e BT/BP necessários (32% e 30%) contra o atual.
- **BT e BP são sempre comparados com a meta de penetração** (32% e 30%), nunca com o cluster: card da loja, tabela de alavancas da loja e coluna "Maior oportunidade" da aba Lojas. Valor de chegar à meta = boletos que faltam × preço médio do item de BT ou BP do ciclo.
- **%B1 contra o melhor do cluster:** referência = menor %B1 entre as lojas do mesmo cluster com pelo menos 200 boletos no período (QDB fora). Valor de chegar lá = boletos de 1 item que viram 2 com o BT × preço do item de BT do ciclo. Aparece no "Por quê" e no "Como" do card da loja, na coluna %B1 e na comparação da loja (aba Lojas) e na linha de BT/BP dos consultores.

## Acompanhamento do dia (hoje.html)
- **Fonte:** o export de cupons de hoje, salvo em `Dados/Hoje` (pode ser trocado ao longo do dia). `processar_hoje.py` (ou `Atualizar hoje.bat`) grava `data/hoje.json`. A pasta `Dados/Hoje` fica fora do fechamento D-1 do `processar_dados.py`.
- **Meta de hoje** = meta diarizada + gap até ontem ÷ dias que faltam (a mesma do painel do mês); por isso o `data/pulsar.json` precisa estar fechado até ontem.
- **Esperado até agora** = meta de hoje × parte do dia que costuma estar vendida até a hora do último cupom. A curva por hora vem dos cupons do mês no mesmo dia da semana (metade a curva da loja, metade a da rede).
- **Ritmo agora** = vendido ÷ esperado (verde ≥ 100%, amarelo ≥ 90%, vermelho abaixo). **Projeção do dia** = vendido ÷ parte do dia já passada, comparada com o mesmo dia da semana do ano passado.
- **Boletos, BM, IPB e PM necessários:** regra do "Garantir" (boletos até +30% sobre o mesmo dia da semana do ano passado). BT e BP com as mesmas regras de elegibilidade do painel.
- **Consultores:** meta individual = meta de hoje da loja ÷ nº de consultores do time, em partes iguais (mesma regra da "Meta de hoje por consultor" do painel do mês). Time = quem vendeu nos últimos 7 dias e tem receita no mês de pelo menos 20% da mediana dos colegas da loja; abaixo disso é venda pontual (digital, apoio de outra loja) e o consultor aparece como "fora do time".
- A página busca o `data/hoje.json` de novo a cada 5 minutos. Filtros e `?loja=ID` iguais aos do painel do mês.

## Consultores digitais (WhatsApp)
- Lista em `processar_dados.py` (`DIGITAIS`, pelo código do Retaguarda): Allana Santos (1130) e João Barros (1413), de São Luís; Wanessa Menezes (1282) e Emilly Silva (795, Emilly Kailany Vicente da Silva), de Natal.
- No painel, cada digital é uma pessoa só, somando a venda de todas as lojas em que atende. É comparado com a média do grupo digital, fica fora do time da loja (média do time, meta por consultor, "puxam para baixo") e aparece em uma tabela própria na aba Consultores.
- Na hoje.html, os digitais aparecem como "digital (WhatsApp)", sem meta individual.

## Aba Consultores
Primeiro a tabela dos consultores de loja e a dos digitais, com receita/dia, boletos/dia, IPB, preço médio e %B1 contra o time (ou o grupo digital) e BT e BP contra a meta. Verde = no nível ou acima, amarelo = até 10% abaixo, vermelho = abaixo disso (no %B1, ao contrário). Embaixo, o card de cada consultor. Os botões de perfil filtram as tabelas e os cards.

## Qualidade do boleto e R$ em jogo (consultores)
- **Grupo de comparação:** consultores do mesmo cluster (shopping, rua, galeria, supermercado); QDB só com QDB; digitais só entre si.
- **Qualidade (0 a 100):** cada indicador vira percentil no grupo (0 = pior, 100 = melhor) e entra na média com os pesos **IPB 4**, **%B1 3** (menor é melhor), **BT + BP contra a meta 2** e **preço médio 1**. Quem tem menos de 100 boletos no período é puxado para a média do grupo na proporção do volume. Faixas: < 25 Crítica, 25–50 Abaixo, 50–75 Boa, ≥ 75 Ótima.
- **R$ em jogo por dia:** quanto o consultor perde, com os mesmos boletos/dia, por estar abaixo do grupo no IPB e no preço médio. Preço médio alto não compensa IPB baixo; IPB alto compensa preço médio baixo. É a ordem padrão da tabela.
- **Perfil = volume × qualidade:** receita/dia ≥ 95% do time e qualidade ≥ 50 → No nível do time (ou Destaque, se ≥ 115%); volume alto e qualidade < 50 → **Vende muito, boleto fraco** (1:1 de BT no boleto de 1 item); volume baixo e qualidade ≥ 50 → **Poucos boletos**; volume baixo e qualidade < 50 → **Crítico: volume e boleto**. "Sem venda nos últimos 3 dias" continua à parte.
- A tabela traz todos os consultores do filtro com rolagem (até 15 linhas, limitada a 80% da tela) e a linha "Total do filtro" fixa no rodapé, com o R$ em jogo somado e a qualidade média.
- Tabela de consultores enxuta: R$ em jogo, qualidade, boletos/dia, IPB, %B1, BT · BP, preço médio e boleto médio. A cor de cada indicador vem do percentil no grupo; a referência do grupo, o detalhe do R$ em jogo e o perfil ficam na dica ao passar o mouse.

## Uso do painel (quem acessa)
- **Identificação:** na primeira visita, o painel do mês e a hoje.html pedem o nome, com busca (todos os nomes distintos de GVO, GCVO/GPVO e GRVO do dCentros, o "TIME IAF" ou "Outro nome"). O TIME IAF (`USUARIOS_EXTRAS` em processar_dados.py) aparece na aba Uso como time interno, fora dos indicadores de gestores. Fica salvo no navegador; o selo "Usuário" no topo permite trocar. O autor do registro de ação vem preenchido com esse nome.
- **Registro (`uso.js`):** cada página, aba ou filtro aberto grava um acesso na aba `acessos` da planilha (data e hora, nome, papel, aparelho, página, aba, regional, praça, GVO, loja, ambiente). A mesma tela não é gravada de novo antes de 30 minutos. No computador local (localhost) nada é gravado.
- **Beauty Week:** a página `beauty.html` também identifica quem acessa e grava na mesma aba `acessos`, com página `beauty` e aba `Acompanhamento Beauty Week · <aba aberta>` (com ` · dia dd/mm` quando não é o dia mais recente).
- **Aba Uso:** "Telas mais usadas" (acessos e pessoas por página e aba) e "Últimos acessos" (hora, quem, tela e filtro; clique num gestor para ver só os dele). Por gestor, se acessou hoje, último acesso, dias com acesso no mês, acessos, uso do painel do mês e do acompanhamento do dia, lojas filtradas e ações registradas. Com filtro, mostra os gestores com loja no filtro.
- **Requer** o `apps-script/Codigo.gs` atualizado (op `acesso` e `?tipo=acessos`): republicar em Implantar > Gerenciar implantações > editar > Nova versão.
- A identificação é declarada pela própria pessoa (não há login).

## Avaliação das ações (aba Lojas)
- **Dias avaliados (2):** ação cadastrada **antes das 14h** do dia da ação → o próprio dia e o seguinte; cadastrada **a partir das 14h** → os 2 dias seguintes. O horário vem do `criado_em` da planilha (ou do cadastro no navegador). Ação cadastrada depois do dia da ação conta a partir do próprio dia.
- **Base:** cada dia avaliado contra o mesmo dia da semana das 3 semanas anteriores (ex.: sex 06 e sáb 07 × as 3 sextas e os 3 sábados antes). No começo do mês a base usa o fim do mês anterior (`ant`: últimos 21 dias, gravado pelo processamento). No último dia do mês fechado, vale só o dia do mês.
- **Indicadores:** IPB, preço médio e boleto médio dos 2 dias contra a base, da loja ou do consultor (ação para consultor). **Deu certo** = 2 dos 3 subiram; **Não deu certo** = 2 dos 3 caíram; **Neutro** = o resto. "Aguardando dd/mm" até o 2º dia fechar.
- Aparece no painel "Ação em análise" (veredito, "N de 3 indicadores subiram", período e os 3 indicadores antes → depois), na lista de ações da loja, na coluna Ação da tabela de lojas e nas ações do mês (aba Entender). O gráfico da loja destaca os 2 dias avaliados.

## Metas por consultor
- Pasta `Metas/Consultores` (fica só no computador, como as outras planilhas). O arquivo com o nome do mês (ex.: `METAS NOVEMBRO CONSULTORES.xlsx`) traz uma linha por consultor e loja: loja (PDV), consultor (código/matrícula do Retaguarda), nome (opcional) e a meta do mês (coluna com "META" no nome). O LEIA-ME da pasta descreve o formato.
- **Diarização:** meta do dia do consultor = meta do mês do consultor × (meta do dia da loja ÷ meta do mês da loja), ou seja, a mesma diarização da loja. Consultor com meta e ainda sem venda também entra no painel.
- **Meta de hoje do consultor** = meta diarizada de hoje + gap do consultor até ontem ÷ dias que faltam (mesma regra da loja). Usada na "Meta de hoje por consultor" (painel do mês, com loja filtrada) e na hoje.html. Loja sem metas por consultor continua com a meta da loja dividida em partes iguais entre o time.

## Meses (filtro de mês)
- O `processar_dados.py` processa cada mês com vendas em `Dados/` e meta no `Metas_Canal_Loja.xlsx` e grava `data/pulsar_AAAA-MM.json`; `data/pulsar.json` é o mês mais recente e `data/meses.json` lista os meses. Cada mês usa os 3 meses anteriores como referência e o mesmo mês do ano anterior (ex.: `Dados/NOVEMBRO 2025`).
- O painel abre no mês atual (visão de hoje com o resultado até ontem). O filtro **Mês** abre um mês anterior para consulta; nele as abas de hoje mostram que o mês já fechou.
- Meta mensal de loja (`METAS <MÊS> VAREJO…xlsx`, aba VAREJO): o código da loja é reconhecido pelo conteúdo da coluna, mesmo com o título trocado.
- Metas por consultor sem código: ligadas pelo **nome** às vendas (nome completo na mesma loja; em qualquer loja; nome cortado pelo começo; primeiro e último nome; nome abreviado com todas as palavras contidas no nome das vendas; nome muito parecido na mesma loja, para erros de digitação). Quem não for encontrado aparece só com a meta e é listado no processamento.

## Hoje · Consultor
- Aba com o desafio de cada consultor hoje: vender R$ X (meta própria diarizada como a loja + o gap dele ÷ dias que faltam), garantir N boletos com o BM alvo da loja (limitado ao maior BM do cluster), IPB alvo da loja, BT 32% e BP 30%, comparados com a média dos últimos 7 dias com venda dele.
- Ordem: R$ em risco hoje (meta de hoje − venda média por dia recente). A aba de lojas passou a se chamar **Hoje · Lojas**.
- O maior BM do cluster (teto do "Garantir") usa o mês somado aos 3 meses de referência.

## Acompanhamento Meta Desafio
- Campo **Meta** nos filtros (painel do mês e hoje.html): **Oficial** ou **Desafio (+5%)**. No desafio, todas as metas de loja e de consultor são multiplicadas por 1,05 (`FATOR_DESAFIO`) antes de qualquer cálculo: % da meta, deveria estar, gap, meta de hoje, boletos e BM necessários, "Garantir", consultores e avaliações.
- O selo "Meta Desafio · +5%" aparece no topo. A escolha fica lembrada no navegador; o link com `?meta=desafio` abre direto no desafio. Na aba Uso, os acessos aparecem como "… · desafio".

## Filtro de dia
- Um filtro só, com os dias do mês. O dia escolhido vira o "hoje" do painel: resultado até a véspera, meta do dia + gap ÷ dias que faltam.
- **Dia anterior:** mostra os objetivos que o dia tinha naquela manhã e o que foi feito (realizado do dia e % do objetivo, no card da meta e em cada loja).
- **Dia futuro:** meta do dia + a parte do gap de hoje (gap até ontem ÷ dias que faltam a partir de hoje); o resultado continua até ontem.
- **Mês fechado:** opção "Mês inteiro" (padrão) para Consultores, Lojas e Entender; escolher um dia mostra os objetivos daquele dia.
- Consultores, Lojas e Entender usam o mês até a véspera do dia escolhido.

## Constância (aba Hoje · Lojas)
- Mede se a loja bate a meta todo dia ou só no dia de sorte: últimos 30 dias com meta até a véspera do dia escolhido (atravessa o mês anterior, que vem no bloco `pm` de cada loja gerado pelo `processar_dados.py`). Fica na aba Hoje · Lojas, junto do gráfico de atingimento da meta por dia.
- **Dia ruim** = venda abaixo de 70% da meta do dia.
- **Constante**: bate em 50% dos dias ou mais e tem até 20% de dias ruins. **Inconstante**: bate em menos de 25% dos dias ou tem 40% ou mais de dias ruins. **Oscila**: o resto.
- Sem filtro de loja: tabela das lojas (dias batidos, dias ruins, boletos vs ano passado, IPB, %B1, BM) e o que as constantes da rede têm contra as inconstantes (mediana).
- Com loja: dia que bate × dia que não bate (boletos/dia, IPB, BM) e a loja constante para copiar (mesmo cluster, de preferência da mesma praça, a que mais bate).

## Ranking (aba Ranking)
- Ranking de atingimento do mês por GR (GRVO), GVO e loja, dentro do filtro.
- Atingimento diarizado = realizado até a véspera do dia escolhido ÷ meta diarizada até a véspera.
- Medalhas (sobre o % arredondado a 1 casa): **Diamante** ≥ 100% · **Ouro** ≥ 99% · **Prata** ≥ 98% · **Bronze** ≥ 97%.

## Domingo sem meta (Rua e Galeria)
- Lojas dos clusters **Rua** e **Galeria** (coluna CLUSTER do dCentros) não abrem aos domingos: a meta do domingo é zerada e redistribuída nos outros dias do mês, na proporção da diarização. O total do mês não muda.
- A meta dos consultores dessas lojas segue a mesma diarização (também sem domingo).
- Exceções (loja desses clusters que abre no domingo): código da loja em `LOJAS_ABREM_DOMINGO`, no `processar_dados.py`.

## Acompanhamento Diário (beauty.html)
- Desde 30/11/2026 o link da Beauty Week mostra o acompanhamento diário de Varejo, VD e Total canais, com a mesma tela (velocímetro, big numbers, gráficos, praças, tabelas, ranking e comunicação) e o seletor **Visão: Dia | Mês**.
- Fechamento automático do painel do mês: a cada rodada da tarefa, o arquivo de cupons de um dia já encerrado (últimos 7 dias) em `Acompanhamento Beauty Week/REALIZADOS/VAREJO`, se for mais novo que o do painel, é copiado para `Dados/<Mês>`; aí roda o `processar_dados.py` e publica `data/pulsar*.json` e `data/meses.json`. Dia já coberto por um arquivo de vários dias em `Dados/` não é copiado.
- Processamento: `processar_dia.py` grava `data/dia_AAAA-MM.json` (um por mês, lista em `data/dia_meses.json`; filtro **Mês** na página) e `data/dia.json` com o mês atual; nos 3 primeiros dias do mês refaz também o mês anterior; `python processar_dia.py 2026-11` refaz um mês (regras no topo do arquivo). A tarefa agendada (`beauty_auto.py --uma-vez`) roda esse script e publica o `data/dia.json`.
- Metas: Varejo = meta diarizada do painel do mês (Metas_Canal_Loja + meta mensal "METAS <MÊS> VAREJO"); VD = meta mensal da aba VD do mesmo arquivo, distribuída pelo formato de `Metas/Diarização_VD.xlsx` (mesmo layout da Metas_Canal_Loja); dia do VD sem arquivo de pedidos fica sem meta. Por cima, valem as linhas de `Acompanhamento Beauty Week/METAS/METAS DIA.xlsx`, abas VD e HUB (uma linha por PDV e dia). ER ou HUB sem meta aparece com o realizado e fica fora do % e do GAP.
- Realizado: arquivos de `Acompanhamento Beauty Week/REALIZADOS` (extração automática); dias do Varejo sem arquivo usam o fechamento do painel do mês (`data/pulsar_AAAA-MM.json`).
- Visão mês: meta do mês inteiro, realizado do dia 1 até o dia escolhido; projeção do mês = dias anteriores + projeção do dia + meta dos dias que faltam × atingimento do mês até a véspera.

## Beauty Week (beauty.html, até 29/11/2026; dados em data/beauty.json)
- Página de acompanhamento da Beauty Week: **Total canais**, **Varejo** e **VD**, com ranking por regional, praça e GVO, e a lista de lojas/ERs.
- Bases (pasta `Acompanhamento Beauty Week`, fora do GitHub): `METAS/METAS DIA.xlsx` (abas VAREJO e VD: PDV, praça, GVO, META, DIA) e os realizados em `REALIZADOS/VAREJO` (cupons) e `REALIZADOS/VD` (pedidos com NF emitida).
- **Varejo:** só cupons Efetivados; realizado = soma de "Receita liquida (-) trocas".
- **VD:** sem os pedidos "Cancelado Pelo Usuário" (DetalheSituaçãoComercial); loja = código da EstruturaPai (sem estrutura pai, como o Omnichannel, usa o CanalDistribuicao); realizado = soma do ValorPedido; dia = DataFaturamento.
- **Ritmo (horaização):** realizado ÷ esperado até a hora do último cupom/pedido. Varejo: curva de venda por hora do mês, no mesmo dia da semana, separada em shopping (até 22h) e demais (rua, galeria, hipermercado e cash & carry, até 19h). VD (ERs): uniforme das 8h às 19h. Projeção do dia = realizado ÷ parte do dia já passada.
- Regional pela praça (dCentros). Venda de loja/ER sem meta da Beauty Week aparece só no rodapé, fora do ranking.
- **HUBs** (aba HUB das metas): realizado da base do VD pelo código do **CanalDistribuicao**, sem os cancelados, somando o ValorPedido. HUB sem DIA vale para o dia mais recente; HUB sem META aparece como "sem meta" (sem % e sem GAP). Fica fora do Total canais e do Ranking, porque esses pedidos já contam nas ERs.
- Atualização automática: dê dois cliques em `Beauty Week - atualizar sozinho.bat`. A janela vigia `REALIZADOS/VAREJO` e `REALIZADOS/VD` e, a cada arquivo novo, processa e publica nas branches main e develop. Feche a janela para parar. Registro em `Acompanhamento Beauty Week/atualizacao_automatica.log`. Para rodar de hora em hora pelo Agendador de Tarefas do Windows: `pythonw beauty_auto.py --uma-vez` (só publica se um arquivo de realizado ou a planilha de metas mudou).
- Códigos somados em outro PDV (`SOMAR_EM` no `processar_beauty.py`): o realizado da estrutura 25047 entra na Santa Luzia (20933).
- Aba Detalhe VD: pedido médio e itens/pedido por segmentação (coluna Papel) e pedidos por faixa de valor (`FAIXAS_VD` no `processar_beauty.py`), respeitando dia, regional, praça e GVO.
- Projeção do dia: curva por hora do dia equivalente da Black Friday de 2025 (Varejo: `Dados/NOVEMBRO 2025`; VD: `Acompanhamento Beauty Week/BASE 2025/VD`, ou a média dos dias fechados da campanha enquanto não houver base) e mistura com o atingimento dos dias já fechados, pesada pela parte do dia que já passou. Detalhes no topo do `processar_beauty.py`.
- Varejo: o processamento também lê o export de cupons de `Dados/Hoje` (o mesmo do acompanhamento do dia) e, para cada dia, usa o arquivo salvo por último.
- Atualizar: salve os arquivos novos nas pastas e rode **Atualizar Beauty Week.bat** (ou `python processar_beauty.py`); depois publique o `data/beauty.json`.
