-- MEI x não MEI nas mesmas coortes: parte das aberturas e sobrevivência de 3 anos.
-- "MEI" = o CNPJ tem data de opção pelo MEI na tabela do Simples (é ou já foi MEI).
SELECT CASE WHEN mei = 1 THEN 'MEI (é ou já foi)' ELSE 'Não MEI' END AS grupo,
       COUNT(*) AS abertos,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS pct_das_aberturas,
       SUM(NOT (baixada = 1 AND anos_ate_baixa < 3)) AS sem_baixa_3_anos,
       ROUND(100.0 * SUM(NOT (baixada = 1 AND anos_ate_baixa < 3)) / COUNT(*), 1) AS pct_sem_baixa_3_anos,
       ROUND(100.0 * SUM(situacao = 2) / COUNT(*), 1) AS pct_ativos_hoje
FROM estab
WHERE situacao <> 1 AND ano_abertura BETWEEN :sob_ini AND :sob_fim
GROUP BY mei
ORDER BY mei DESC;
