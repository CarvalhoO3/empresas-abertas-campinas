"""
ETL dos Dados Abertos do CNPJ (Receita Federal): só os estabelecimentos de Campinas.

O que faz, arquivo por arquivo (um de cada vez, para caber em qualquer disco):
1. Baixa o zip do mês escolhido (Estabelecimentos0..9 e Simples) para dados/brutos/.
2. Lê o CSV de dentro do zip em pedaços de 500 mil linhas, sem descompactar
   no disco (latin-1, separador ";", sem cabeçalho), guardando só as colunas usadas.
3. Fica só com o município 6291 da tabela de municípios da Receita (Campinas/SP)
   e grava um Parquet pequeno por arquivo em dados/campinas/.
4. Apaga o zip e registra: tamanho do zip, linhas lidas, linhas de Campinas,
   tempo e pico de memória do processo, em resultados/etl_log.csv.

Nome, endereço, telefone e e-mail das empresas nunca são lidos.
O Simples é filtrado pelos CNPJs básicos que apareceram em Campinas.

Como rodar:  python -I etl.py        (baixa uns 5,5 GB, um zip por vez)
"""
import csv
import sys
import time
import zipfile
from pathlib import Path

import pandas as pd
import psutil
import requests

sys.stdout.reconfigure(encoding="utf-8")

PASTA = Path(__file__).resolve().parent
BRUTOS = PASTA / "dados" / "brutos"
CAMPINAS = PASTA / "dados" / "campinas"
LOG = PASTA / "resultados" / "etl_log.csv"

MES = "2026-11"  # pasta mensal mais recente publicada em dez/2026
# link público oficial de download da Receita (Nextcloud); o TOKEN abaixo é o código público desse link, não é senha
BASE = "https://arquivos.receitafederal.gov.br/public.php/webdav/" + MES + "/"
TOKEN = "YggdBLfdninEJX9"
COD_CAMPINAS = "6291"  # código da Receita (tabela Municipios), não o do IBGE (3509502)
PEDACO = 500_000

# Layout oficial do arquivo de estabelecimentos (posição da coluna, base 0)
COLS_ESTAB = {
    0: "cnpj_basico", 1: "cnpj_ordem", 3: "matriz_filial", 5: "situacao",
    6: "data_situacao", 7: "motivo", 10: "data_inicio", 11: "cnae",
    19: "uf", 20: "municipio",
}
COLS_SIMPLES = {
    0: "cnpj_basico", 1: "opcao_simples", 2: "data_opcao_simples",
    3: "data_exclusao_simples", 4: "opcao_mei", 5: "data_opcao_mei",
    6: "data_exclusao_mei",
}

processo = psutil.Process()
pico_mb = 0.0


def medir_memoria():
    global pico_mb
    pico_mb = max(pico_mb, processo.memory_info().rss / 1024 ** 2)


def baixar(nome):
    destino = BRUTOS / nome
    url = BASE + nome
    with requests.get(url, auth=(TOKEN, ""), stream=True, timeout=120) as r:
        r.raise_for_status()
        total = int(r.headers.get("Content-Length", 0))
        if destino.exists() and destino.stat().st_size == total:
            return destino
        with open(destino, "wb") as f:
            for bloco in r.iter_content(chunk_size=8 * 1024 * 1024):
                f.write(bloco)
    if total and destino.stat().st_size != total:
        raise RuntimeError(f"{nome}: baixou {destino.stat().st_size} de {total} bytes")
    return destino


def ler_em_pedacos(caminho_zip, colunas):
    """Gera pedaços do CSV único de dentro do zip, sem extrair no disco."""
    with zipfile.ZipFile(caminho_zip) as z:
        membro = z.namelist()[0]
        with z.open(membro) as arq:
            leitor = pd.read_csv(
                arq, sep=";", encoding="latin-1", header=None, dtype=str,
                usecols=list(colunas), chunksize=PEDACO, quotechar='"',
                keep_default_na=False,
            )
            for pedaco in leitor:
                medir_memoria()
                yield pedaco.rename(columns=colunas)


def processar(nome, colunas, filtro):
    inicio = time.time()
    zip_path = baixar(nome)
    t_download = time.time() - inicio
    tamanho = zip_path.stat().st_size
    with zipfile.ZipFile(zip_path) as z:
        tamanho_csv = z.infolist()[0].file_size
    lidas, partes = 0, []
    for pedaco in ler_em_pedacos(zip_path, colunas):
        lidas += len(pedaco)
        partes.append(filtro(pedaco))
    saida = pd.concat(partes, ignore_index=True)
    saida.to_parquet(CAMPINAS / nome.replace(".zip", ".parquet"), index=False)
    medir_memoria()
    zip_path.unlink()  # libera o disco antes do próximo arquivo
    tempo = time.time() - inicio
    linha = {
        "arquivo": nome, "zip_mb": round(tamanho / 1024 ** 2, 1),
        "csv_mb": round(tamanho_csv / 1024 ** 2, 1), "linhas_lidas": lidas,
        "linhas_campinas": len(saida), "segundos_download": round(t_download),
        "segundos_total": round(tempo), "pico_memoria_mb": round(pico_mb),
    }
    print(linha, flush=True)
    return linha


def baixar_divisoes_cnae():
    """Nomes das 87 divisões e 21 seções da CNAE 2.x pela API de CNAE do IBGE.
    A tabela Cnaes da Receita só traz a subclasse (7 dígitos); os 2 primeiros
    dígitos são a divisão."""
    destino = PASTA / "apoio" / "cnae_divisoes.csv"
    destino.parent.mkdir(exist_ok=True)
    r = requests.get("https://servicodados.ibge.gov.br/api/v2/cnae/divisoes", timeout=60)
    r.raise_for_status()
    linhas = [{"divisao": d["id"], "divisao_nome": d["descricao"],
               "secao": d["secao"]["id"], "secao_nome": d["secao"]["descricao"]}
              for d in r.json()]
    pd.DataFrame(linhas).sort_values("divisao").to_csv(destino, index=False, encoding="utf-8")
    print(f"apoio/cnae_divisoes.csv: {len(linhas)} divisões")


def main():
    baixar_divisoes_cnae()
    BRUTOS.mkdir(parents=True, exist_ok=True)
    CAMPINAS.mkdir(parents=True, exist_ok=True)
    LOG.parent.mkdir(exist_ok=True)

    # tabelas de apoio (pequenas): ficam em dados/brutos
    for nome in ["Cnaes.zip", "Municipios.zip", "Motivos.zip"]:
        baixar(nome)

    feitos = set()
    if LOG.exists():
        feitos = {l["arquivo"] for l in csv.DictReader(open(LOG, encoding="utf-8"))}

    def so_campinas(p):
        return p[(p["municipio"] == COD_CAMPINAS) & (p["uf"] == "SP")]

    novos = []
    for i in range(10):
        nome = f"Estabelecimentos{i}.zip"
        if nome not in feitos:
            novos.append(processar(nome, COLS_ESTAB, so_campinas))
            gravar_log(novos)

    if "Simples.zip" not in feitos:
        basicos = set(pd.read_parquet(CAMPINAS, columns=["cnpj_basico"],
                                      filters=None)["cnpj_basico"])
        novos.append(processar("Simples.zip", COLS_SIMPLES,
                               lambda p: p[p["cnpj_basico"].isin(basicos)]))
        gravar_log(novos)


def gravar_log(novos):
    """Acrescenta ao log as linhas novas (permite retomar se a conexão cair)."""
    existe = LOG.exists()
    with open(LOG, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(novos[-1].keys()))
        if not existe:
            w.writeheader()
        w.writerow(novos[-1])


if __name__ == "__main__":
    main()
