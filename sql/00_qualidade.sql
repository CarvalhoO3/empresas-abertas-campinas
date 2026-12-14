-- Conferência da base de Campinas antes das contas.
-- Cada linha é um teste: quantos registros caem nele (o esperado é 0 ou poucos).
SELECT 'estabelecimentos lidos' AS teste, COUNT(*) AS registros FROM estab
UNION ALL
SELECT 'CNPJ repetido (básico + ordem)', COUNT(*) - COUNT(DISTINCT cnpj_basico || cnpj_ordem) FROM estab
UNION ALL
SELECT 'data de início vazia ou inválida', SUM(ano_abertura IS NULL) FROM estab
UNION ALL
SELECT 'data de início no futuro', SUM(data_inicio > :data_extracao) FROM estab
UNION ALL
SELECT 'baixada sem data de situação', SUM(baixada = 1 AND ano_situacao IS NULL) FROM estab
UNION ALL
SELECT 'baixada antes de abrir', SUM(baixada = 1 AND data_situacao < data_inicio) FROM estab
UNION ALL
SELECT 'CNAE fora da tabela do IBGE', SUM(secao IS NULL) FROM estab
UNION ALL
SELECT 'situação fora do dicionário', SUM(situacao NOT IN (1, 2, 3, 4, 8)) FROM estab;
