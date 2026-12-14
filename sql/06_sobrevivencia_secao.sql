-- Sobrevivência de 3 anos por seção da CNAE, juntando as coortes que já completaram
-- 3 anos (abertas de :sob_ini a :sob_fim). Seções com menos de 500 aberturas ficam fora.
WITH secoes AS (SELECT DISTINCT secao, secao_nome FROM divisoes)
SELECT e.secao, s.secao_nome,
       COUNT(*) AS abertos,
       ROUND(100.0 * SUM(NOT (baixada = 1 AND anos_ate_baixa < 3)) / COUNT(*), 1) AS pct_sem_baixa_3_anos,
       ROUND(100.0 * SUM(mei) / COUNT(*), 1) AS pct_mei
FROM estab e
JOIN secoes s USING (secao)
WHERE situacao <> 1 AND ano_abertura BETWEEN :sob_ini AND :sob_fim
GROUP BY e.secao
HAVING COUNT(*) >= 500
ORDER BY pct_sem_baixa_3_anos DESC;
