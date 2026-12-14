-- Aberturas e fechamentos por divisão da CNAE (atividade principal) e ano.
-- Base do filtro por ano e por setor do painel.
WITH ab AS (
  SELECT divisao, ano_abertura AS ano, COUNT(*) AS aberturas FROM estab
  WHERE situacao <> 1 AND ano_abertura BETWEEN :ano_ini AND :ano_fim GROUP BY 1, 2
),
fe AS (
  SELECT divisao, ano_situacao AS ano, COUNT(*) AS fechamentos FROM estab
  WHERE baixada = 1 AND ano_situacao BETWEEN :ano_ini AND :ano_fim GROUP BY 1, 2
),
chaves AS (SELECT divisao, ano FROM ab UNION SELECT divisao, ano FROM fe)
SELECT c.divisao, d.divisao_nome, d.secao, d.secao_nome, c.ano,
       COALESCE(ab.aberturas, 0) AS aberturas, COALESCE(fe.fechamentos, 0) AS fechamentos,
       COALESCE(ab.aberturas, 0) - COALESCE(fe.fechamentos, 0) AS saldo
FROM chaves c
JOIN divisoes d USING (divisao)
LEFT JOIN ab USING (divisao, ano)
LEFT JOIN fe USING (divisao, ano)
ORDER BY c.divisao, c.ano;
