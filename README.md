# O MEI de Campinas chega menos aos 3 anos de vida?

Português | [English](README.en.md)

Quem atende negócio recém-aberto em Campinas (escritório de contabilidade, banco, programa de apoio ao empreendedor) quer saber se o MEI dura menos. Nos dados do CNPJ, o MEI chega menos vezes aos 3 anos sem baixa registrada do que uma matriz não MEI aberta no mesmo ano e na mesma divisão da CNAE (2 dígitos): dos abertos de 2018 a 2022, 68,6% dos MEI chegaram aos 3 anos sem baixa, contra 82,1% dos demais. A distância é de **13,6 pontos, com intervalo de 95% de 12,6 a 14,5 pontos**. Ela cresce nas aberturas mais recentes: 8,6 pontos para quem abriu em 2019 e 19,2 para quem abriu em 2022. Empresa inapta ou suspensa conta como viva, e os outros limites estão em [Onde esta conta pode enganar](#onde-esta-conta-pode-enganar).

![Diferença de sobrevivência de 3 anos entre MEI e não MEI, com intervalo de 95%](graficos/mei_ajustado.png)

O painel interativo, com filtro por setor e ano e o ranking das 83 atividades, está em [carvalhoo3.github.io/empresas-abertas-campinas](https://carvalhoo3.github.io/empresas-abertas-campinas/painel.html).

Por trás disso há um pipeline de engenharia de dados: o `etl.py` lê 19,2 GB de CSV do CNPJ da Receita Federal em pedaços, sem passar de 301 MB de memória, e guarda só os 584.997 estabelecimentos de Campinas em Parquet. O `analise.py` monta um banco SQLite, roda 10 consultas da pasta [`sql/`](sql/), faz a estatística e gera o painel.

## A consulta que deixa a comparação justa

A conta bruta (todos os MEI contra todos os outros) dá 12,1 pontos de diferença, mas mistura atividades diferentes e põe filiais no grupo "não MEI". A consulta [`sql/09_mei_estratos.sql`](sql/09_mei_estratos.sql) separa cada par de ano de abertura e divisão da CNAE num estrato, deixa só matrizes (o MEI não pode ter filial) e descarta estratos sem os dois grupos. Duas funções de janela calculam a diferença ajustada, para o período todo e para cada ano:

```sql
WITH abertos AS (
  SELECT ano_abertura AS coorte, divisao, mei,
         NOT (baixada = 1 AND anos_ate_baixa < 3) AS sem_baixa_3_anos
  FROM estab
  WHERE situacao <> 1 AND matriz_filial = 1
    AND ano_abertura BETWEEN :sob_ini AND :sob_fim
),
estratos AS (
  SELECT coorte, divisao,
         SUM(mei = 1) AS n_mei,
         SUM(CASE WHEN mei = 1 THEN sem_baixa_3_anos END) AS sob_mei,
         SUM(mei = 0) AS n_nao_mei,
         SUM(CASE WHEN mei = 0 THEN sem_baixa_3_anos END) AS sob_nao_mei
  FROM abertos
  GROUP BY coorte, divisao
),
comparaveis AS (
  SELECT *, 1.0 * sob_mei / n_mei - 1.0 * sob_nao_mei / n_nao_mei AS dif
  FROM estratos
  WHERE n_mei > 0 AND n_nao_mei > 0
)
SELECT coorte, divisao, n_mei, sob_mei, n_nao_mei, sob_nao_mei,
       1.0 * n_mei / SUM(n_mei) OVER () AS peso,
       ROUND(100.0 * SUM(dif * n_mei) OVER () / SUM(n_mei) OVER (), 2) AS dif_ajustada_pp,
       ROUND(100.0 * SUM(dif * n_mei) OVER (PARTITION BY coorte)
                   / SUM(n_mei) OVER (PARTITION BY coorte), 2) AS dif_ajustada_coorte_pp
FROM comparaveis
ORDER BY coorte, divisao;
```

O peso de cada estrato é a parte dos MEI que estão nele. A pergunta respondida é: se os não MEI tivessem a mesma mistura de ano e atividade dos MEI, quanto a sobrevivência deles seria diferente? Entraram 276 estratos, com 110.099 MEI (98,2% das matrizes MEI abertas no período) e 28.354 matrizes não MEI (92,6%). O Python lê o resultado e calcula o intervalo e o teste. Saída em [`resultados/11_mei_ajustado.csv`](resultados/11_mei_ajustado.csv):

| Abertos em | MEI | Não MEI | Sem baixa em 3 anos, MEI | Não MEI com a mesma mistura | Diferença (pontos) | Intervalo de 95% |
|---|---:|---:|---:|---:|---:|---|
| 2018 a 2022 | 110.099 | 28.354 | 68,6% | 82,1% | -13,6 | -14,5 a -12,6 |
| 2018 | 17.264 | 4.488 | 72,9% | 83,9% | -10,9 | -13,0 a -8,6 |
| 2019 | 21.296 | 5.003 | 73,5% | 82,1% | -8,6 | -10,9 a -6,2 |
| 2020 | 21.768 | 5.033 | 70,4% | 81,1% | -10,7 | -12,8 a -8,6 |
| 2021 | 25.474 | 7.053 | 66,0% | 82,5% | -16,6 | -18,3 a -14,8 |
| 2022 | 24.297 | 6.777 | 62,3% | 81,5% | -19,2 | -21,1 a -17,2 |

A diferença é calculada antes de arredondar as porcentagens, por isso 82,1 menos 68,6 aparece como 13,6.

### Como saíram o intervalo e o teste

O intervalo vem de um bootstrap estratificado com 10.000 repetições e semente fixa (função `comparacao_justa` no `analise.py`). Em cada repetição, o número de sobreviventes de cada grupo, em cada estrato, é sorteado de novo com o tamanho e a taxa observados, e a diferença ajustada é refeita. O intervalo vai do percentil 2,5 ao 97,5.

Para testar se a distância poderia ser acaso, usei o teste de Cochran-Mantel-Haenszel, que compara os dois grupos dentro de cada estrato antes de somar. A estatística deu 1.231,5, com valor-p abaixo de 0,001. A razão de chances (odds) de Mantel-Haenszel ficou em 0,47. A odds compara quem chegou aos 3 anos sem baixa com quem não chegou: dentro do mesmo estrato, essa relação no MEI é 0,47 vez a do não MEI. Ela não se lê como probabilidade, que é a conta dos 68,6% e 82,1% acima. O teste bruto de duas proporções, sem estratos, está em [`resultados/10_teste_mei.csv`](resultados/10_teste_mei.csv).

O cadastro cobre todos os estabelecimentos de Campinas, sem amostragem. O intervalo mede quanto o resultado mudaria se as mesmas condições gerassem outras turmas de negócios; ele não deve ser lido como margem de erro de pesquisa. E nenhum desses números diz por que o MEI fecha mais.

## De 19,2 GB de CSV a 12,3 MB de Parquet

```
Receita Federal: 11 zips (5,38 GB)
  -> etl.py: um zip por vez, CSV lido de dentro do zip em pedaços de 500 mil linhas
  -> filtro pelo município 6291 -> dados/campinas/*.parquet (12,3 MB)
  -> analise.py: dados/campinas.sqlite -> 10 consultas em sql/ -> resultados/*.csv
  -> bootstrap e testes -> graficos/, numeros.json, painel.html e o bloco de conclusões abaixo
```

- [`etl.py`](etl.py) lê só as colunas usadas, fica com Campinas, grava Parquet e apaga o zip antes do próximo. Foram 74.373.417 linhas de estabelecimentos e 51.328.896 do Simples, em 65,2 minutos de processamento. Cada arquivo fica registrado em [`resultados/etl_log.csv`](resultados/etl_log.csv), com tamanho, linhas, tempo e pico de memória.
- [`analise.py`](analise.py) marca MEI, divisão e seção da CNAE, cria o banco, roda as consultas em ordem e grava cada resultado em `resultados/`. Todo número do painel e deste README sai desses arquivos.
- [`sql/00_qualidade.sql`](sql/00_qualidade.sql) roda antes das contas, com 7 testes e a contagem de estabelecimentos lidos: nenhum CNPJ repetido, nenhuma data de início vazia, nenhuma CNAE fora da tabela. Ele achou 5 estabelecimentos com início no futuro e 2 baixados antes de abrir, poucos para mudar alguma conta.

As outras consultas também usam CTE e janela. A [`sql/02_por_ano.sql`](sql/02_por_ano.sql) soma o saldo acumulado com `SUM() OVER (ORDER BY ano)`, e a [`sql/04_ranking_divisoes.sql`](sql/04_ranking_divisoes.sql) ordena as 83 atividades com `RANK()` e calcula a parte de cada uma com `SUM() OVER ()`. Trecho de `resultados/02_por_ano.csv`:

| Ano | Aberturas | Baixas | Saldo | Saldo acumulado desde 2010 | Baixas de ofício |
|---:|---:|---:|---:|---:|---:|
| 2015 | 15.488 | 12.399 | 3.089 | 58.103 | 6.964 |
| 2018 | 22.720 | 19.738 | 2.982 | 81.408 | 10.361 |
| 2023 | 33.390 | 18.837 | 14.553 | 170.394 | 0 |
| 2024 | 37.612 | 21.702 | 15.910 | 186.304 | 1 |
| 2025 | 41.575 | 23.647 | 17.928 | 204.232 | 1 |

## O que mais o cadastro mostra

<!-- CONCLUSOES:INICIO -->
1. Saldo: de 2010 a 2025, Campinas registrou 382.532 aberturas de estabelecimentos e 178.300 baixas, saldo de 204.232. Em 2025 foram 41.575 aberturas e 23.647 baixas (saldo 17.928), contra 11.852 aberturas em 2010. Nenhum ano do período teve saldo negativo.
2. Nos últimos 5 anos (2021 a 2025), para cada 100 aberturas houve 52,1 baixas. 74,2% das aberturas e 75,6% das baixas foram de CNPJs que são ou já foram MEI. 0,1% das baixas do período foram feitas de ofício pela Receita (cadastro omisso, inapto ou sem atividade), sem pedido da empresa.
3. Quem mais abre: Comércio varejista, com 25.280 aberturas em 2021 a 2025 (14,1% do total). Quem mais fecha: Comércio varejista, com 16.924 baixas.
4. Melhor saldo: Serviços de escritório, de apoio administrativo e outros serviços prestados principalmente às empresas, com 8.864 (16.832 aberturas e 7.968 baixas). As 5 atividades de maior saldo somam 41,0% do saldo da cidade. Pior saldo: Atividades de organizações associativas (-377); 8 de 83 atividades fecharam mais do que abriram.
5. Entre as atividades com 1.000 aberturas ou mais, a que menos fecha para cada abertura é Atividades de atenção à saúde humana (19,1 baixas por 100 aberturas) e a que mais fecha é Atividades de organizações associativas (125,5).
6. Sobrevivência: dos estabelecimentos abertos de 2018 a 2022, em média 71,9% não tinham baixa 3 anos depois. Por setor, vai de 64,1% (Educação) a 90,5% (Atividades imobiliárias). MEI: 68,7%, contra 80,7% de quem nunca foi MEI.
7. Comparação justa: entre matrizes abertas no mesmo ano e na mesma atividade, o MEI teve 13,6 pontos a menos de sobrevivência de 3 anos (68,6% contra 82,1%), com intervalo de 95% de 12,6 a 14,5 pontos (10.000 repetições de bootstrap). Sem o ajuste, a diferença era de 12,1 pontos. Por ano de abertura, vai de 8,6 pontos (2019) a 19,2 (2022).
<!-- CONCLUSOES:FIM -->

Este bloco é reescrito pelo `analise.py` a cada execução.

## Onde esta conta pode enganar

- A baixa entra no ano em que foi registrada, que pode vir anos depois do fechamento real. Em 2015 e 2018 a Receita baixou cadastros parados em lote (6.964 e 10.361 baixas de ofício), e por isso esses anos parecem piores do que foram. Nas turmas de 2018 a 2022, as baixas de ofício nos 3 primeiros anos somam só 10, então elas quase não mexem na comparação do MEI.
- Sobreviver aqui quer dizer não ter baixa registrada. Empresa inapta ou suspensa conta como viva. Se um dos grupos tende a ficar parado sem pedir baixa, a distância real pode ser maior ou menor do que a medida.
- "MEI" quer dizer que o CNPJ tem data de opção pelo MEI na tabela do Simples de hoje: é ou já foi MEI. Um negócio que abriu fora do MEI e entrou depois conta como MEI, e um MEI que cresceu e saiu do regime também.
- O cadastro é uma foto de novembro de 2026. Quem mudou o endereço para outra cidade sai da conta de Campinas.
- A divisão da CNAE (2 dígitos) ainda junta negócios bem diferentes: dentro de "comércio varejista" estão mercadinho, loja de roupa e farmácia. Estratos mais finos poderiam mudar o número.
- A unidade é o estabelecimento (matriz ou filial). Na comparação justa entram só matrizes.

## Diário de decisões

### Filtrei pelo código da Receita

A tabela de municípios do CNPJ usa código próprio: Campinas é 6291, diferente do código do IBGE (3509502). Deixei isso comentado no `etl.py` para quem for adaptar a outra cidade.

### Li os zips em pedaços em vez de descompactar

O maior CSV tem 7.053,7 MB. Lendo de dentro do zip, com `chunksize` e só as colunas usadas, o pico de memória do processo ficou em 301 MB, medido com `psutil` e gravado no log.

### O download pelo Python foi o gargalo

Só baixar o primeiro zip levou 1.259 segundos (está em `etl_log.csv`). Para a maior parte dos outros, deixei um script de `curl` baixando os zips enquanto o ETL processava; o `etl.py` confere o tamanho e reaproveita um zip que já está em `dados/brutos/`. O Simples, com 51 milhões de linhas, levou 1.508 segundos, dos quais 7 de download: ali o tempo foi de leitura.

### Separei as baixas de ofício

Sem essa separação, 2015 e 2018 parecem anos de crise. O motivo da situação cadastral mostra que boa parte daquelas baixas foi limpeza de cadastro feita pela Receita, então a série conta quem pediu cada baixa (`sql/08_motivos_baixa.sql`).

### Errei no tom da primeira comparação do MEI

A primeira versão só tinha o teste bruto de duas proporções, e o texto sugeria uma causa que os dados não mostram. Na revisão tirei a frase de causa. Depois percebi que a comparação também era injusta, porque misturava atividades e filiais, e escrevi a consulta por estratos. Com o ajuste, a distância subiu de 12,1 para 13,6 pontos.

### Escolhi bootstrap com semente fixa

Existe fórmula fechada para o erro padrão de uma diferença ponderada, mas o bootstrap refaz exatamente a conta do SQL, estrato por estrato. A semente fixa garante que o README e o painel batam com qualquer nova execução.

## Próximos passos

- Trocar o corte de 3 anos por uma curva de sobrevivência mês a mês (Kaplan-Meier), usando a data exata da baixa, para ver em que momento o MEI se afasta.
- Usar a data de opção pelo MEI para separar quem abriu como MEI de quem virou MEI depois.
- Refazer a comparação com a CNAE em 3 dígitos e para outras cidades da região de Campinas.
- Agendar o ETL todo mês, quando a Receita publica um arquivo novo, e guardar uma série de fotos do cadastro em vez de depender de uma só.

## Rodar de novo

Precisa de Python 3.10 ou mais novo e de uns 6 GB livres em disco durante o ETL.

```
python -m pip install -r requirements.txt
python -I etl.py        # baixa os zips da Receita, um por vez, e guarda só Campinas
python -I analise.py    # banco, consultas, estatística, gráficos e painel
```

Para outro mês, troque `MES` no `etl.py` e `DATA_EXTRACAO` no `analise.py`, apague `dados/` e `resultados/etl_log.csv` e rode os dois de novo. Os dados brutos e a base de Campinas (que tem o número do CNPJ) ficam em `dados/`, fora do Git.

## Fonte, licenças e privacidade

- Dados: [Cadastro Nacional da Pessoa Jurídica (CNPJ)](https://dados.gov.br/dados/conjuntos-dados/cadastro-nacional-da-pessoa-juridica---cnpj), dados abertos da Receita Federal, arquivos de novembro de 2026 (data nos nomes: 14/11/2026): os 10 de estabelecimentos, o do Simples e as tabelas de CNAE, municípios e motivos. Nomes das divisões e seções da CNAE pela [API de CNAE do IBGE](https://servicodados.ibge.gov.br/api/docs/cnae).
- Licença dos dados: a [página do conjunto no dados.gov.br](https://dados.gov.br/dados/conjuntos-dados/cadastro-nacional-da-pessoa-juridica---cnpj) informa "Licença: Creative Commons Attribution", sem dizer a versão (conferido em 14/12/2026); a versão atual é a [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Por ser dado aberto federal, vale também o [Decreto 8.777/2016](https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2016/decreto/d8777.htm), que permite o reuso citando a fonte. Fontes citadas: Receita Federal e IBGE.
- Licença do código: [MIT](LICENSE).
- Privacidade: o CNPJ traz nome de sócio e, no MEI, o nome do dono pode estar na razão social. O ETL nunca lê nome, endereço, telefone, e-mail nem a tabela de sócios, e o repositório só guarda contagens.

Python (pandas, NumPy, pyarrow, matplotlib, requests, psutil), SQLite, Parquet e HTML, CSS e JavaScript sem biblioteca de gráficos.
