-- Sobrevivência simples por coorte (ano de abertura): dos estabelecimentos abertos
-- no ano, quantos NÃO tinham baixa registrada 1, 3 e 5 anos depois de abrir.
-- Só entra a coorte que já completou o prazo até a data da extração.
-- Limite: inapta ou suspensa conta como "sobrevivente" (não tem baixa).
SELECT ano_abertura AS coorte,
       COUNT(*) AS abertos,
       CASE WHEN ano_abertura + 1 < :ano_extracao THEN
         ROUND(100.0 * SUM(NOT (baixada = 1 AND anos_ate_baixa < 1)) / COUNT(*), 1) END AS pct_sem_baixa_1_ano,
       CASE WHEN ano_abertura + 3 < :ano_extracao THEN
         ROUND(100.0 * SUM(NOT (baixada = 1 AND anos_ate_baixa < 3)) / COUNT(*), 1) END AS pct_sem_baixa_3_anos,
       CASE WHEN ano_abertura + 5 < :ano_extracao THEN
         ROUND(100.0 * SUM(NOT (baixada = 1 AND anos_ate_baixa < 5)) / COUNT(*), 1) END AS pct_sem_baixa_5_anos,
       ROUND(100.0 * SUM(situacao = 2) / COUNT(*), 1) AS pct_ativos_hoje
FROM estab
WHERE situacao <> 1 AND ano_abertura BETWEEN :ano_ini AND :ano_fim
GROUP BY ano_abertura
ORDER BY coorte;
