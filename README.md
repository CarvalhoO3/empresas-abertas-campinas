# Empresas abertas e fechadas em Campinas: quais atividades mais abrem e mais fecham

Português | [English](README.en.md)

**Pergunta de negócio:** em Campinas, quais atividades mais abrem empresas, quais mais fecham e onde o saldo entre aberturas e baixas é melhor?

**Resultado em 30 segundos:**

- De 2021 a 2025, Campinas teve **179.604 aberturas de estabelecimentos e 93.623 baixas: 52,1 baixas para cada 100 aberturas**.
- O melhor saldo foi de serviços de escritório e apoio administrativo (+8.864). O comércio varejista é o que mais abre (25.280) e também o que mais fecha (16.924).
- Três anos depois de abrir, 68,7% dos MEI seguiam sem baixa, contra 80,7% de quem nunca foi MEI: 12,1 pontos de diferença, estatisticamente clara.

**[Ver o painel interativo](https://carvalhoo3.github.io/empresas-abertas-campinas/painel.html)** (filtro por setor e por ano, ranking das 83 atividades com busca, sobrevivência por ano de abertura)

![Aberturas e baixas de estabelecimentos em Campinas por ano](graficos/aberturas_fechamentos.png)

Projeto de portfólio de **engenharia e análise de dados**: um ETL lê 19,2 GB de CSV do CNPJ da Receita Federal em pedaços, sem nunca passar de 301 MB de memória, guarda só Campinas em Parquet e responde as perguntas com 9 consultas SQL em SQLite e um teste estatístico em Python.

## O que a análise mostrou

Números gerados pelo `analise.py` (também em `resultados/conclusoes.md`):

<!-- CONCLUSOES:INICIO -->
1. Saldo: de 2010 a 2025, Campinas registrou 382.532 aberturas de estabelecimentos e 178.300 baixas, saldo de 204.232. Em 2025 foram 41.575 aberturas e 23.647 baixas (saldo 17.928), contra 11.852 aberturas em 2010. Nenhum ano do período teve saldo negativo.
2. Nos últimos 5 anos (2021 a 2025), para cada 100 aberturas houve 52,1 baixas. 74,2% das aberturas e 75,6% das baixas foram de CNPJs que são ou já foram MEI. 0,1% das baixas do período foram feitas de ofício pela Receita (cadastro omisso, inapto ou sem atividade), sem pedido da empresa.
3. Quem mais abre: Comércio varejista, com 25.280 aberturas em 2021 a 2025 (14,1% do total). Quem mais fecha: Comércio varejista, com 16.924 baixas.
4. Melhor saldo: Serviços de escritório, de apoio administrativo e outros serviços prestados principalmente às empresas, com 8.864 (16.832 aberturas e 7.968 baixas). As 5 atividades de maior saldo somam 41,0% do saldo da cidade. Pior saldo: Atividades de organizações associativas (-377); 8 de 83 atividades fecharam mais do que abriram.
5. Entre as atividades com 1.000 aberturas ou mais, a que menos fecha para cada abertura é Atividades de atenção à saúde humana (19,1 baixas por 100 aberturas) e a que mais fecha é Atividades de organizações associativas (125,5).
6. Sobrevivência: dos estabelecimentos abertos de 2018 a 2022, em média 71,9% não tinham baixa 3 anos depois. Por setor, vai de 64,1% (Educação) a 90,5% (Atividades imobiliárias). MEI: 68,7%, contra 80,7% de quem nunca foi MEI.
<!-- CONCLUSOES:FIM -->

## SQL em destaque

Duas consultas da pasta [`sql/`](sql/), com CTE (`WITH`) e funções de janela. As duas rodam no `analise.py`, que grava o resultado em `resultados/`.

### 1. Saldo do ano e saldo acumulado: CTE com `SUM() OVER`

[`sql/02_por_ano.sql`](sql/02_por_ano.sql). Duas CTEs contam aberturas (pelo ano de início da atividade) e baixas (pelo ano da baixa); a janela ordenada por ano soma o saldo acumulado.

```sql
WITH aberturas AS (
  SELECT ano_abertura AS ano, COUNT(*) AS aberturas, SUM(mei) AS aberturas_mei
  FROM estab WHERE situacao <> 1 GROUP BY ano_abertura
),
fechamentos AS (
  SELECT ano_situacao AS ano, COUNT(*) AS fechamentos, SUM(mei) AS fechamentos_mei,
         SUM(motivo_grupo = 'Pedido da empresa') AS fechamentos_a_pedido,
         SUM(motivo_grupo = 'De ofício pela Receita') AS fechamentos_de_oficio
  FROM estab WHERE baixada = 1 GROUP BY ano_situacao
)
SELECT a.ano, a.aberturas, COALESCE(f.fechamentos, 0) AS fechamentos,
       a.aberturas - COALESCE(f.fechamentos, 0) AS saldo,
       SUM(a.aberturas - COALESCE(f.fechamentos, 0)) OVER (ORDER BY a.ano) AS saldo_acumulado,
       ...
FROM aberturas a LEFT JOIN fechamentos f USING (ano)
WHERE a.ano BETWEEN :ano_ini AND :ano_fim
ORDER BY a.ano;
```

Resultado (anos selecionados, de `resultados/02_por_ano.csv`):

| Ano | Aberturas | Baixas | Saldo | Saldo acumulado desde 2010 | Baixas de ofício |
|---:|---:|---:|---:|---:|---:|
| 2015 | 15.488 | 12.399 | 3.089 | 58.103 | 6.964 |
| 2018 | 22.720 | 19.738 | 2.982 | 81.408 | 10.361 |
| 2023 | 33.390 | 18.837 | 14.553 | 170.394 | 0 |
| 2024 | 37.612 | 21.702 | 15.910 | 186.304 | 1 |
| 2025 | 41.575 | 23.647 | 17.928 | 204.232 | 1 |

A coluna de baixas de ofício explica os dois anos fracos: em 2015 e 2018 a Receita baixou em lote cadastros parados. Sem ela, 2018 pareceria um ano de crise.

### 2. Ranking das atividades: CTE com `RANK()` e `SUM() OVER ()`

[`sql/04_ranking_divisoes.sql`](sql/04_ranking_divisoes.sql). A CTE soma 2021 a 2025 por divisão da CNAE; três `RANK()` dão a posição em aberturas, baixas e saldo, e `SUM() OVER ()` dá a parte de cada atividade no total.

```sql
WITH base AS (
  SELECT divisao, divisao_nome, secao, secao_nome,
         SUM(aberturas) AS aberturas, SUM(fechamentos) AS fechamentos, SUM(saldo) AS saldo
  FROM divisao_ano
  WHERE ano BETWEEN :rec_ini AND :ano_fim
  GROUP BY divisao
)
SELECT *,
       ROUND(100.0 * fechamentos / NULLIF(aberturas, 0), 1) AS fechamentos_por_100_aberturas,
       ROUND(100.0 * aberturas / SUM(aberturas) OVER (), 1) AS pct_das_aberturas,
       RANK() OVER (ORDER BY aberturas DESC) AS pos_aberturas,
       RANK() OVER (ORDER BY fechamentos DESC) AS pos_fechamentos,
       RANK() OVER (ORDER BY saldo DESC) AS pos_saldo
FROM base
ORDER BY saldo DESC;
```

Resultado (as 5 de maior saldo, de `resultados/04_ranking_divisoes.csv`):

| Posição no saldo | Atividade (divisão CNAE) | Aberturas | Baixas | Saldo | Baixas por 100 aberturas | Posição em aberturas |
|---:|---|---:|---:|---:|---:|---:|
| 1 | Serviços de escritório e apoio administrativo | 16.832 | 7.968 | 8.864 | 47,3 | 2 |
| 2 | Comércio varejista | 25.280 | 16.924 | 8.356 | 66,9 | 1 |
| 3 | Transporte terrestre | 13.438 | 6.180 | 7.258 | 46,0 | 3 |
| 4 | Serviços especializados para construção | 10.117 | 4.482 | 5.635 | 44,3 | 7 |
| 5 | Publicidade e pesquisa de mercado | 11.010 | 5.896 | 5.114 | 53,6 | 5 |

O varejo abre mais que todo mundo, mas fecha 66,9 para cada 100 que abre e fica em 2º no saldo.

### Todas as consultas

| Arquivo | O que responde | Recursos de SQL |
|---|---|---|
| `00_qualidade.sql` | 8 testes de conferência da base antes das contas | `UNION ALL`, agregação condicional |
| `01_visao_geral.sql` | quantos estabelecimentos existem hoje, por situação | `SUM(COUNT(*)) OVER ()` |
| `02_por_ano.sql` | aberturas, baixas, saldo e saldo acumulado por ano | CTE, `SUM() OVER (ORDER BY)` |
| `03_divisao_ano.sql` | aberturas e baixas por atividade e ano (base do painel) | 3 CTEs, `UNION` |
| `04_ranking_divisoes.sql` | ranking das 83 atividades em 2021 a 2025 | CTE, `RANK()`, `SUM() OVER ()` |
| `05_sobrevivencia_coorte.sql` | % sem baixa 1, 3 e 5 anos depois de abrir, por ano de abertura | agregação condicional |
| `06_sobrevivencia_secao.sql` | sobrevivência de 3 anos por setor | CTE, `HAVING` |
| `07_mei.sql` | MEI e não MEI: parte das aberturas e sobrevivência | `SUM(COUNT(*)) OVER ()` |
| `08_motivos_baixa.sql` | baixa pedida pela empresa ou feita de ofício pela Receita | agrupamento |

## Estatística: o MEI fecha mais?

Peguei os estabelecimentos abertos de 2018 a 2022 (os que já completaram 3 anos) e separei em dois grupos: CNPJs que são ou já foram MEI (112.269) e os que nunca foram (34.529). Três anos depois de abrir, 68,7% dos MEI não tinham baixa, contra 80,7% dos outros.

Para saber se essa diferença pode ser sorte, usei um **teste de duas proporções** (`teste_mei` no `analise.py`). A diferença é de 12,1 pontos, com intervalo de 95% de 11,6 a 12,5 pontos, e a estatística z deu 43,4 (em módulo). Em palavras simples: com grupos desse tamanho, uma diferença assim quase nunca apareceria por acaso (valor-p menor que 0,001). Resultado em `resultados/09_teste_mei.csv`.

O teste não diz por que a diferença existe. Podem pesar o tipo de negócio, o porte e a facilidade de fechar um MEI, que não foram medidos aqui.

## Dados

- **Fonte:** [Cadastro Nacional da Pessoa Jurídica (CNPJ)](https://dados.gov.br/dados/conjuntos-dados/cadastro-nacional-da-pessoa-juridica---cnpj), dados abertos da Receita Federal. Arquivos de novembro de 2026 (data no nome dos arquivos: 14/11/2026): os 10 de estabelecimentos, o do Simples/MEI e as tabelas de CNAE, municípios e motivos. Nomes das divisões e seções da CNAE pela [API de CNAE do IBGE](https://servicodados.ibge.gov.br/api/docs/cnae).
- **Licença:** a [página do conjunto no dados.gov.br](https://dados.gov.br/dados/conjuntos-dados/cadastro-nacional-da-pessoa-juridica---cnpj) informa "Licença: Creative Commons Attribution" (conferido em 14/12/2026), sem dizer a versão; a atual é a [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Por ser dado aberto federal, vale também o [Decreto 8.777/2016](https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2016/decreto/d8777.htm): reuso livre citando a fonte. Fonte citada: Receita Federal e IBGE.
- **Recorte:** município 6291 da tabela de municípios da Receita (Campinas/SP; o código do IBGE é outro). A unidade é o estabelecimento (matriz e filiais), não a empresa.
- **Período:** aberturas e baixas de 2010 a 2025, os anos completos. 2026 fica fora porque a base é de novembro.
- **Privacidade:** o CNPJ tem nome de sócio e, no caso do MEI, o nome do dono pode estar na razão social. O ETL nunca lê nome, endereço, telefone, e-mail nem a tabela de sócios. A base de Campinas (que tem o número do CNPJ) fica em `dados/`, fora do Git. O repositório só guarda contagens.

## Engenharia de dados: como 19,2 GB viraram 12,3 MB

```
Receita Federal (11 zips, 5,38 GB) ──> lidos um por vez, em pedaços de 500 mil linhas, sem descompactar no disco
                                   ──> filtro município 6291 ──> dados/campinas/*.parquet (12,3 MB)
                                   ──> dados/campinas.sqlite ──> 9 consultas em sql/ ──> resultados/*.csv
                                   ──> gráficos, numeros.json, painel.html e o bloco de conclusões deste README
```

- [`etl.py`](etl.py): baixa cada zip, lê o CSV de dentro dele com `pandas.read_csv(chunksize=500_000)` só com as colunas usadas, fica com Campinas, grava em Parquet e apaga o zip antes do próximo. Foram 74,4 milhões de linhas de estabelecimentos e 51,3 milhões do Simples lidas; ficaram 584.997 estabelecimentos. O pico de memória medido foi 301 MB. Cada arquivo fica registrado em `resultados/etl_log.csv`, e o ETL retoma de onde parou se a conexão cair.
- [`analise.py`](analise.py): marca MEI, divisão e seção da CNAE, monta o banco SQLite, roda as consultas e o teste, gera os gráficos e monta o painel a partir de [`painel_modelo.html`](painel_modelo.html).
- A conferência (`00_qualidade.sql`) roda antes das contas: nenhum CNPJ repetido, nenhuma data de início vazia, nenhuma CNAE fora da tabela. Achou 5 estabelecimentos com início no futuro e 2 baixados antes de abrir, poucos demais para mudar alguma conta.

## Cuidados nas contas

- **Abertura** é o ano da data de início da atividade; cadastros anulados ficam fora. **Baixa** é a situação "baixada", no ano da data da situação, que é quando a baixa foi registrada. Nas baixas de ofício, isso pode vir anos depois do fechamento real.
- **A base é uma foto de hoje.** Cada estabelecimento aparece com a situação atual. Quem mudou de endereço para fora de Campinas sai da conta da cidade.
- **Sobrevivência simples:** conta quem não tem baixa registrada. Inapta ou suspensa conta como "sobrevivente", então o número real tende a ser menor. Só entra o ano de abertura que já completou o prazo.
- **Lotes de baixa de ofício e sobrevivência:** o lote de 2018 quase não entra na sobrevivência de 3 anos das coortes de 2018 a 2022. Nessas coortes, as baixas de ofício nos 3 primeiros anos foram 10 no total, no máximo 3 por ano de abertura.
- **MEI** = CNPJ com data de opção pelo MEI na tabela do Simples (é ou já foi MEI).

## O que eu faria com isso (recomendação de negócio)

1. Para quem vende para empresas novas em Campinas (contabilidade, banco, software de gestão), os alvos de volume são comércio varejista e serviços de escritório e apoio administrativo, as duas atividades que mais abrem. No varejo, a carteira gira rápido: para cada 100 aberturas houve 66,9 baixas no mesmo período.
2. Para medir a saúde dos negócios da cidade, separar as baixas de ofício. Sem essa separação, 2015 e 2018 parecem anos de crise, quando foram limpeza de cadastro pela Receita.
3. Tratar MEI e não MEI como públicos diferentes. Os MEI são 76,5% das aberturas de 2018 a 2022 e têm sobrevivência de 3 anos 12,1 pontos menor. Um produto ou programa de apoio para quem está começando deveria acompanhar os dois grupos em separado.

## Como rodar

Precisa de Python 3.10 ou mais novo e uns 6 GB livres em disco durante o ETL:

```
python -m pip install -r requirements.txt
python -I etl.py        # baixa os zips da Receita, um por vez, e guarda só Campinas (demora: lê 19 GB de CSV)
python -I analise.py    # monta o banco, roda as consultas e gera resultados/, graficos/ e painel.html
```

O `-I` faz o Python ignorar pacotes instalados só para o seu usuário; se aparecer "No module named pandas", use um ambiente virtual. Para atualizar com um mês novo, troque `MES` no `etl.py` e `DATA_EXTRACAO` no `analise.py`, apague `dados/` e `resultados/etl_log.csv` e rode os dois de novo.

## Ferramentas

Python (pandas, pyarrow, matplotlib, requests, psutil), SQL (SQLite: CTE e funções de janela), Parquet, HTML/CSS/JavaScript (painel sem biblioteca de gráficos).
