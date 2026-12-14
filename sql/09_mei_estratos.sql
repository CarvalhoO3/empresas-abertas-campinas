-- Comparação justa entre MEI e não MEI: só compara quem abriu no mesmo ano
-- e na mesma atividade (divisão da CNAE). Cada par ano x atividade é um estrato.
-- O peso de cada estrato é a parte dos MEI que estão nele, então a diferença
-- ajustada responde: "se os não MEI tivessem a mesma mistura de ano e atividade
-- dos MEI, quanto a sobrevivência de 3 anos seria diferente?".
-- Estratos sem os dois grupos não têm com quem comparar e ficam fora.
-- Só matrizes: o MEI não pode ter filial, então filial de rede grande
-- não serve de comparação.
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
  SELECT *,
         1.0 * sob_mei / n_mei - 1.0 * sob_nao_mei / n_nao_mei AS dif
  FROM estratos
  WHERE n_mei > 0 AND n_nao_mei > 0
)
SELECT coorte, divisao, n_mei, sob_mei, n_nao_mei, sob_nao_mei,
       ROUND(100.0 * sob_mei / n_mei, 1) AS pct_mei,
       ROUND(100.0 * sob_nao_mei / n_nao_mei, 1) AS pct_nao_mei,
       1.0 * n_mei / SUM(n_mei) OVER () AS peso,
       -- diferença ajustada: média das diferenças dos estratos, pesada pelos MEI
       ROUND(100.0 * SUM(dif * n_mei) OVER () / SUM(n_mei) OVER (), 2) AS dif_ajustada_pp,
       -- a mesma conta dentro de cada ano de abertura
       ROUND(100.0 * SUM(dif * n_mei) OVER (PARTITION BY coorte)
                   / SUM(n_mei) OVER (PARTITION BY coorte), 2) AS dif_ajustada_coorte_pp
FROM comparaveis
ORDER BY coorte, divisao;
