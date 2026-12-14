# Businesses opened and closed in Campinas: which activities open and close the most

[Português](README.md) | English

**Business question:** in Campinas (São Paulo, Brazil), which activities open the most businesses, which close the most, and where is the balance between openings and closures best?

**Result in 30 seconds:**

- From 2021 to 2025, Campinas had **179,604 business establishments opened and 93,623 closed: 52.1 closures for every 100 openings**.
- Office and administrative support services had the best balance (+8,864). Retail opens the most (25,280) and also closes the most (16,924).
- Three years after opening, 68.7% of MEI (Brazil's micro-entrepreneur regime) had not closed, against 80.7% of businesses that were never MEI: a 12.1-point gap, statistically clear.

**[Open the dashboard](https://carvalhoo3.github.io/empresas-abertas-campinas/painel.html)** (in Portuguese; filters by sector and year, ranking of 83 activities with search, survival by opening year)

![Establishments opened and closed in Campinas per year](graficos/aberturas_fechamentos.png)

Data engineering and analysis project: an ETL reads 19.2 GB of CSV from the Federal Revenue's CNPJ registry in chunks, never above 301 MB of memory, keeps only Campinas in Parquet and answers the questions with 9 SQL queries in SQLite and a statistical test in Python.

## SQL highlight

The queries in [`sql/`](sql/) use CTEs and window functions: `SUM() OVER (ORDER BY)` for the running balance by year and `RANK()` with `SUM() OVER ()` for the activity ranking. The Portuguese README shows two of them with their output.

## Statistics

Among establishments opened from 2018 to 2022, 68.7% of MEI had no closure 3 years later, against 80.7% of the others. A two-proportion test gives a 12.1-point gap (95% interval 11.6 to 12.5 points, |z| = 43.4, p < 0.001). The test does not say why the gap exists. Business type, size and how easy it is to close an MEI may matter, and they were not measured here.

## Data

- Federal Revenue of Brazil, [CNPJ open data](https://dados.gov.br/dados/conjuntos-dados/cadastro-nacional-da-pessoa-juridica---cnpj), November 2026 files; CNAE names from the IBGE API.
- License: the dataset page states "Creative Commons Attribution" without a version; the current one is [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); federal open data is also free to reuse citing the source ([Decree 8,777/2016](https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2016/decreto/d8777.htm)).
- Privacy: the ETL never reads names, addresses, contacts or the partners table. The repository only holds aggregated counts.

## How to run

```
python -m pip install -r requirements.txt
python -I etl.py        # downloads the Revenue zips one at a time and keeps only Campinas
python -I analise.py    # builds the database, runs the queries, writes resultados/, graficos/ and painel.html
```

Main caveats: a closure is counted in the year it was registered, which can come years after the real end, mainly in the batch closures the Revenue did in 2015 and 2018; the registry is a snapshot of today, so survival counts any establishment without a registered closure.
