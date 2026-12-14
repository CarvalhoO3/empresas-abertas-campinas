# Do micro-entrepreneurs in Campinas make it to year 3 less often?

[Português](README.md) | English

Anyone serving newly opened businesses in Campinas, São Paulo (accounting firms, banks, small business programs) wants to know whether an MEI, Brazil's simplified micro-entrepreneur regime, lasts less. In the CNPJ data, MEI businesses reach year 3 without a closure on record less often than non-MEI head offices opened in the same year and in the same 2-digit CNAE division: among those opened from 2018 to 2022, 68.6% of MEI reached 3 years without a closure on record, against 82.1% of the others. The gap is **13.6 percentage points, with a 95% interval of 12.6 to 14.5 points**. It grows in the more recent cohorts: 8.6 points for businesses opened in 2019 and 19.2 for those opened in 2022. Businesses flagged as inactive or suspended count as alive; the other limits are in [Where this can mislead](#where-this-can-mislead).

![Three-year survival gap between MEI and non-MEI, with 95% intervals](graficos/mei_ajustado.png)

The interactive dashboard (in Portuguese), with sector and year filters and the ranking of 83 activities, is at [carvalhoo3.github.io/empresas-abertas-campinas](https://carvalhoo3.github.io/empresas-abertas-campinas/painel.html).

Behind it is a data engineering pipeline: `etl.py` reads 19.2 GB of CSV from the Federal Revenue's CNPJ registry in chunks, never above 301 MB of memory, and keeps only the 584,997 establishments located in Campinas as Parquet. `analise.py` builds a SQLite database, runs 10 queries from [`sql/`](sql/), does the statistics and generates the dashboard.

## The query that makes the comparison fair

The raw comparison (every MEI against everyone else) gives a 12.1-point gap, but it mixes different activities and counts branch offices in the non-MEI group. [`sql/09_mei_estratos.sql`](sql/09_mei_estratos.sql) puts each pair of opening year and CNAE division (2-digit activity code) in its own stratum, keeps head offices only (an MEI cannot have branches) and drops strata where one of the groups is missing. Two window functions compute the adjusted gap, for the whole period and for each year:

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

Each stratum is weighted by its share of the MEI. The question answered is: if non-MEI businesses had the same mix of years and activities as the MEI, how different would their survival be? 276 strata went in, with 110,099 MEI (98.2% of MEI head offices opened in the period) and 28,354 non-MEI head offices (92.6%). Python reads the result and computes the interval and the test. Output in [`resultados/11_mei_ajustado.csv`](resultados/11_mei_ajustado.csv):

| Opened in | MEI | Non-MEI | No closure after 3 years, MEI | Non-MEI with the same mix | Gap (points) | 95% interval |
|---|---:|---:|---:|---:|---:|---|
| 2018 to 2022 | 110,099 | 28,354 | 68.6% | 82.1% | -13.6 | -14.5 to -12.6 |
| 2018 | 17,264 | 4,488 | 72.9% | 83.9% | -10.9 | -13.0 to -8.6 |
| 2019 | 21,296 | 5,003 | 73.5% | 82.1% | -8.6 | -10.9 to -6.2 |
| 2020 | 21,768 | 5,033 | 70.4% | 81.1% | -10.7 | -12.8 to -8.6 |
| 2021 | 25,474 | 7,053 | 66.0% | 82.5% | -16.6 | -18.3 to -14.8 |
| 2022 | 24,297 | 6,777 | 62.3% | 81.5% | -19.2 | -21.1 to -17.2 |

The gap is computed before rounding the percentages, which is why 82.1 minus 68.6 shows as 13.6.

### Interval and test

The interval comes from a stratified bootstrap with 10,000 resamples and a fixed seed (`comparacao_justa` in `analise.py`). In each resample, the number of survivors of each group in each stratum is drawn again from a binomial with the observed size and rate, and the adjusted gap is recomputed; the interval runs from the 2.5th to the 97.5th percentile.

To check whether the gap could be chance, I used the Cochran-Mantel-Haenszel test, which compares the two groups inside each stratum before pooling. The statistic was 1,231.5, with a p-value below 0.001. The Mantel-Haenszel odds ratio was 0.47: within the same stratum, an MEI's odds of reaching year 3 without a closure are less than half those of a non-MEI. The raw two-proportion test, without strata, is in [`resultados/10_teste_mei.csv`](resultados/10_teste_mei.csv).

The registry covers every establishment in Campinas, with no sampling. The interval describes how much the result would move if the same conditions produced other cohorts of businesses; it should not be read as a survey margin of error. None of these numbers says why MEI businesses close more.

## From 19.2 GB of CSV to 12.3 MB of Parquet

```
Federal Revenue: 11 zips (5.38 GB)
  -> etl.py: one zip at a time, CSV read from inside the zip in chunks of 500,000 rows
  -> filter on municipality 6291 -> dados/campinas/*.parquet (12.3 MB)
  -> analise.py: dados/campinas.sqlite -> 10 queries in sql/ -> resultados/*.csv
  -> bootstrap and tests -> graficos/, numeros.json, painel.html
```

- [`etl.py`](etl.py) reads only the columns it needs, keeps Campinas, writes Parquet and deletes each zip before the next one. It read 74,373,417 establishment rows and 51,328,896 rows of the Simples table in 65.2 minutes of processing. Every file is logged in [`resultados/etl_log.csv`](resultados/etl_log.csv) with size, rows, time and peak memory.
- [`analise.py`](analise.py) flags MEI, CNAE division and section, builds the database, runs the queries in order and writes every result to `resultados/`. Every number in the dashboard and in this README comes from those files.
- [`sql/00_qualidade.sql`](sql/00_qualidade.sql) runs 7 checks before any analysis, plus a count of the establishments read: no duplicated CNPJ, no empty start date, no CNAE code outside the table. It found 5 establishments with a start date in the future and 2 closed before opening, too few to change any result.

The other queries use CTEs and window functions too: [`sql/02_por_ano.sql`](sql/02_por_ano.sql) builds a running balance with `SUM() OVER (ORDER BY ano)` and [`sql/04_ranking_divisoes.sql`](sql/04_ranking_divisoes.sql) ranks the 83 activities with `RANK()` and `SUM() OVER ()`. From 2021 to 2025 Campinas had 179,604 openings and 93,623 closures, or 52.1 closures for every 100 openings.

## Where this can mislead

- A closure counts in the year it was registered, which can be years after the business actually stopped. In 2015 and 2018 the Revenue closed idle records in bulk (6,964 and 10,361 closures "ex officio"), so those years look worse than they were. In the 2018 to 2022 cohorts, ex officio closures within the first 3 years add up to only 10, so they barely touch the MEI comparison.
- Surviving here means having no closure on record. Businesses flagged as inactive or suspended count as alive. If one group tends to stay idle without closing, the real gap could be larger or smaller.
- "MEI" means the CNPJ has an MEI opt-in date in today's Simples table, so it is or once was an MEI. A business that opened outside the regime and joined later counts as MEI, and so does an MEI that grew out of it.
- The registry is a snapshot from November 2026. Businesses that moved their address to another city drop out of Campinas.
- The 2-digit CNAE division still groups very different businesses; retail trade holds grocery stores, clothing stores and pharmacies alike. Finer strata could change the number.

## Decision log

### Filtering by the Revenue's own city code

The CNPJ municipality table uses its own codes: Campinas is 6291, different from the IBGE code (3509502). I left a comment about it in `etl.py` for anyone adapting the project to another city.

### Reading zips in chunks instead of unzipping

The largest CSV is 7,053.7 MB. Reading it from inside the zip, with `chunksize` and only the needed columns, kept the process peak at 301 MB, measured with `psutil` and written to the log.

### Downloading from Python was the bottleneck

Downloading the first zip alone took 1,259 seconds (recorded in `etl_log.csv`). For most of the others, I left a `curl` script fetching zips while the ETL was processing; `etl.py` checks the file size and reuses a zip already sitting in `dados/brutos/`. The Simples table, with 51 million rows, took 1,508 seconds, only 7 of them downloading.

### Separating ex officio closures

Without that split, 2015 and 2018 look like crisis years. The closure reason field shows that many of those closures were record cleanup by the Revenue, so the yearly series counts who requested each closure (`sql/08_motivos_baixa.sql`).

### Getting the first MEI comparison wrong

The first version had only the raw two-proportion test, and the text hinted at a cause the data does not show. I removed that sentence in review. Later I noticed the comparison was also unfair, since it mixed activities and branch offices, and wrote the stratified query. After the adjustment, the gap went from 12.1 to 13.6 points.

### Bootstrap with a fixed seed

There is a closed formula for the standard error of a weighted difference, but the bootstrap repeats exactly the SQL computation, stratum by stratum. The fixed seed keeps the README and the dashboard in line with any new run.

## Next steps

- Replace the 3-year cutoff with a month-by-month survival curve (Kaplan-Meier) using the exact closure date, to see when MEI businesses start to fall behind.
- Use the MEI opt-in date to separate businesses that opened as MEI from those that joined later.
- Redo the comparison with 3-digit CNAE groups and for other cities in the Campinas region.
- Schedule the ETL monthly, when the Revenue publishes a new file, and keep a series of registry snapshots instead of relying on one.

## Running it

Python 3.10 or newer and about 6 GB of free disk space during the ETL.

```
python -m pip install -r requirements.txt
python -I etl.py        # downloads the Revenue zips one at a time and keeps only Campinas
python -I analise.py    # database, queries, statistics, charts and dashboard
```

Raw files and the Campinas extract (which contains CNPJ numbers) stay in `dados/`, outside Git.

## Source, licenses and privacy

- Data: [CNPJ open data](https://dados.gov.br/dados/conjuntos-dados/cadastro-nacional-da-pessoa-juridica---cnpj) from the Federal Revenue of Brazil, November 2026 files (dated 14/11/2026). CNAE names from the [IBGE CNAE API](https://servicodados.ibge.gov.br/api/docs/cnae).
- Data license: the [dataset page on dados.gov.br](https://dados.gov.br/dados/conjuntos-dados/cadastro-nacional-da-pessoa-juridica---cnpj) states "Creative Commons Attribution" without a version (checked on 14/12/2026); the current version is [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). As federal open data, it also falls under [Decree 8,777/2016](https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2016/decreto/d8777.htm), which allows reuse with attribution. Sources: Federal Revenue of Brazil and IBGE.
- Code license: [MIT](LICENSE).
- Privacy: the ETL never reads names, addresses, phone numbers, e-mails or the partners table. The repository only holds aggregated counts.
