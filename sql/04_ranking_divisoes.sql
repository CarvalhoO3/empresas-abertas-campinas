-- Ranking das atividades (divisões CNAE) nos últimos anos completos:
-- quem mais abre, quem mais fecha e o saldo, com a posição de cada uma (funções de janela).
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
