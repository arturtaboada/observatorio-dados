"""Etapa 2 — coleta e tratamento: lê a planilha de respostas do Forms, limpa, padroniza e pseudonimiza.

Entrada : dados/bruto/*.csv  (exportação da planilha de respostas; contém dados pessoais — NÃO versionar)
Saída   : dados/tratado/registros.csv  (um registro por linha, sem identificadores diretos nem texto livre)
          + contadores de qualidade devolvidos para o relatório.
"""
import csv
import hashlib
import os
import re
import secrets

import pandas as pd

from .fichas import CAMPOS, COLUNAS_BRUTAS, DOMINIOS, TIPO_REGISTRO_FICHA, VARIAVEIS, NS
from .referencia import DADOS, UFS, carregar_municipios, ler_cbo, ler_cnae, normalizar, unidade_de

CLASSES_REMOVIDAS = {"ID", "EQUIPE", "LIVRE"}
DATAS = [c["variavel"] for c in CAMPOS if c["tipo"] == "data"]
MULTI = {c["variavel"]: DOMINIOS[c["dominio"]] for c in CAMPOS if c["tipo"] == "multi"}


def _sal():
    """Segredo usado no pseudônimo. Fica fora da pasta de dados publicáveis; quem não tem o sal não refaz o vínculo."""
    if os.environ.get("CT_SAL"):
        return os.environ["CT_SAL"]
    arq = DADOS / "segredo" / "sal.txt"
    if not arq.exists():
        arq.parent.mkdir(parents=True, exist_ok=True)
        arq.write_text(secrets.token_hex(32), encoding="utf-8")
    return arq.read_text(encoding="utf-8").strip()


def ler_bruto(caminho):
    """Lê por POSIÇÃO de coluna (o Forms repete títulos como 'CPF do/da trabalhador(a)' em várias fichas)."""
    with open(caminho, encoding="utf-8-sig", newline="") as f:
        linhas = list(csv.reader(f))
    cab, corpo = linhas[0], linhas[1:]
    avisos = []
    if len(cab) != len(COLUNAS_BRUTAS):
        raise ValueError(f"A planilha tem {len(cab)} colunas; a especificação das fichas espera {len(COLUNAS_BRUTAS)}. "
                         "O formulário mudou? Atualize pipeline/fichas.py antes de continuar.")
    for i, (real, esperado) in enumerate(zip(cab, COLUNAS_BRUTAS)):
        if normalizar(real)[:40] != normalizar(esperado)[:40]:
            avisos.append(f"coluna {i + 1}: esperado '{esperado[:50]}', veio '{real[:50]}'")
    df = pd.DataFrame(corpo, columns=["carimbo"] + VARIAVEIS).apply(lambda s: s.str.strip())
    return df, avisos


def _multi(valor, opcoes):
    """Caixas de seleção chegam separadas por vírgula, mas há opções que contêm vírgula: casa pelas opções conhecidas."""
    achadas = [o for o in opcoes if o and o in valor]
    return "|".join(achadas)


def tratar(caminho_bruto):
    q = {}  # contadores de qualidade
    df, q["avisos_layout"] = ler_bruto(caminho_bruto)
    q["registros_lidos"] = len(df)

    # 1. duplicados: mesmo conteúdo enviado mais de uma vez -> fica o último envio
    df["carimbo"] = pd.to_datetime(df["carimbo"], format="%d/%m/%Y %H:%M:%S", errors="coerce")
    df = df.sort_values("carimbo").drop_duplicates(subset=VARIAVEIS, keep="last").reset_index(drop=True)
    q["duplicados_removidos"] = q["registros_lidos"] - len(df)

    # 2. tipos e domínios
    df["ficha"] = df["tipo_registro"].map(TIPO_REGISTRO_FICHA)
    q["tipo_registro_desconhecido"] = int(df["ficha"].isna().sum())
    df = df[df["ficha"].notna()].copy()
    for v in DATAS:
        df[v] = pd.to_datetime(df[v], format="%d/%m/%Y", errors="coerce")
    q["data_registro_invalida"] = int(df["data_registro"].isna().sum())
    df["data_registro"] = df["data_registro"].fillna(df["carimbo"].dt.normalize())
    for v, opcoes in MULTI.items():
        df[v] = df[v].map(lambda x, o=opcoes: _multi(x, o))
    fora = {}
    for c in CAMPOS:
        if c["tipo"] in ("escolha", "lista") and c["dominio"]:
            n = int((~df[c["variavel"]].isin(DOMINIOS[c["dominio"]] + [""])).sum())
            if n:
                fora[c["variavel"]] = n
    q["valores_fora_do_dominio"] = fora

    # 3. unidade, território, CNAE e CBO
    df["unidade"] = df["universidade"].map(unidade_de)
    q["unidade_nao_mapeada"] = int(df["unidade"].isna().sum())
    por_nome, _ = carregar_municipios()
    df["uf"] = df["uf_trabalho"].map(lambda x: UFS.get(x, (None, None))[1])
    df["municipio"] = [por_nome.get((uf, normalizar(cid))) if uf else None for uf, cid in zip(df["uf"], df["cidade_trabalho"])]
    tri = df["ficha"] == "T"
    q["triagens"] = int(tri.sum())
    q["triagens_sem_uf"] = int((tri & df["uf"].isna()).sum())
    q["triagens_sem_municipio_reconhecido"] = int((tri & df["municipio"].isna()).sum())
    cnae = df["cnae"].map(ler_cnae)
    df["cnae_codigo"], df["cnae_secao"], df["cnae_situacao"] = zip(*cnae)
    cbo = df["cbo"].map(ler_cbo)
    df["cbo_codigo"], df["cbo_grupo"], df["cbo_situacao"] = zip(*cbo)
    q["cnae"] = df["cnae_situacao"].value_counts().to_dict()
    q["cbo"] = df["cbo_situacao"].value_counts().to_dict()

    # 4. vinculação: uma pessoa = um pseudônimo em todas as fichas
    df["_nome"] = df[["t_nome", "a_nome", "s_nome", "r_nome", "m_nome"]].replace("", pd.NA).bfill(axis=1).iloc[:, 0].map(normalizar)
    cpf = df[["a_cpf", "s_cpf", "r_cpf", "m_cpf"]].replace("", pd.NA).bfill(axis=1).iloc[:, 0].fillna("")
    df["_cpf"] = cpf.map(lambda x: re.sub(r"\D", "", x))
    cpf_ok = df["_cpf"].str.len() == 11
    q["registros_com_cpf_invalido"] = int((~tri & ~cpf_ok).sum())
    # a triagem não pede CPF: procura o CPF usado pela mesma pessoa (nome + unidade) nas outras fichas
    com_cpf = df[cpf_ok].groupby(["_nome", "unidade"])["_cpf"].agg(lambda s: s.unique().tolist())
    unico = {k: v[0] for k, v in com_cpf.items() if len(v) == 1}
    q["homonimos_na_mesma_unidade"] = int(sum(len(v) > 1 for v in com_cpf))

    def chave(nome, unidade, c, ok):
        if ok:
            return "CPF:" + c
        achado = unico.get((nome, unidade))
        return "CPF:" + achado if achado else f"NOME:{nome}|{unidade}"

    chaves = [chave(n, u, c, ok) for n, u, c, ok in zip(df["_nome"], df["unidade"], df["_cpf"], cpf_ok)]
    sal = _sal()
    df["id_pessoa"] = [hashlib.sha256((sal + k).encode()).hexdigest()[:16] for k in chaves]
    df["vinculo_por"] = ["cpf" if k.startswith("CPF:") else "nome" for k in chaves]

    # 5. minimização: tira identificadores diretos, nomes da equipe e todo texto livre
    remover = [c["variavel"] for c in CAMPOS if c["classe"] in CLASSES_REMOVIDAS] + ["_nome", "_cpf", "cidade_trabalho", "cnae", "cbo"]
    df = df.drop(columns=remover)
    q["colunas_removidas"] = len(remover)
    q["registros_tratados"] = len(df)
    q["registros_por_ficha"] = df["ficha"].value_counts().to_dict()

    destino = DADOS / "tratado" / "registros.csv"
    destino.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(destino, index=False, encoding="utf-8", date_format="%Y-%m-%d")
    return df, q
