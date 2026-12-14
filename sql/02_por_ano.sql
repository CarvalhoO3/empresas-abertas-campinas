-- Aberturas (ano da data de início da atividade) e fechamentos (situação baixada,
-- ano da data da situação) de cada ano, com o saldo e o saldo acumulado.
-- Fechamento = data em que a baixa foi registrada, que pode vir depois do fim real.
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
       a.aberturas_mei, COALESCE(f.fechamentos_mei, 0) AS fechamentos_mei,
       ROUND(100.0 * a.aberturas_mei / a.aberturas, 1) AS pct_aberturas_mei,
       COALESCE(f.fechamentos_a_pedido, 0) AS fechamentos_a_pedido,
       COALESCE(f.fechamentos_de_oficio, 0) AS fechamentos_de_oficio
FROM aberturas a LEFT JOIN fechamentos f USING (ano)
WHERE a.ano BETWEEN :ano_ini AND :ano_fim
ORDER BY a.ano;
