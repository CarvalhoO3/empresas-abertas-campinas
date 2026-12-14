-- Retrato de hoje: quantos estabelecimentos de Campinas existem no cadastro, por situação.
SELECT
  CASE situacao WHEN 1 THEN 'Nula' WHEN 2 THEN 'Ativa' WHEN 3 THEN 'Suspensa'
                WHEN 4 THEN 'Inapta' WHEN 8 THEN 'Baixada' END AS situacao,
  COUNT(*) AS estabelecimentos,
  ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS pct,
  SUM(matriz_filial = 1) AS matrizes,
  SUM(mei) AS ja_foram_mei
FROM estab
GROUP BY situacao
ORDER BY estabelecimentos DESC;
