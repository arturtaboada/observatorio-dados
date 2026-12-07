"""Etapa 3 — integração: junta as cinco fichas em UMA linha por pessoa e deriva as dimensões de análise.

Saída: dados/integrado/pessoas.csv (microdado pseudonimizado: uso restrito à equipe, nunca publicar).

Atenção às APROXIMAÇÕES (o Forms não tem campo próprio para elas; ver README, "Lacunas"):
  tipoOcorrencia  derivado das famílias de CID da ficha médica e de "alega acidente ou doença"
  vinculo         derivado de "carteira não assinada" (direitos reclamados) e da seção CNAE
  uf / municipio  local de TRABALHO informado na triagem (o Forms não tem município de residência estruturado)
"""
import pandas as pd

from .referencia import DADOS

FAIXAS = [(18, 29, "18-29"), (30, 39, "30-39"), (40, 49, "40-49"), (50, 59, "50-59"), (60, 200, "60+")]


def _faixa(idade):
    if pd.isna(idade):
        return "nao_informado"
    for a, b, rot in FAIXAS:
        if a <= idade <= b:
            return rot
    return "nao_informado"


def _tipo_ocorrencia(alega, tem_m, cids):
    cids = cids if isinstance(cids, str) else ""
    if tem_m and cids:
        fams = cids.split("|")
        if any(f.startswith(("S00", "V01")) for f in fams):
            return "acidente"
        if all(f.startswith("F00") for f in fams):
            return "transtorno_mental"
        return "outra_doenca"
    return "agravo_sem_avaliacao" if alega == "Sim" else "outra_demanda"


def _vinculo(direitos, secao):
    if isinstance(direitos, str) and "carteira não assinada" in direitos:
        return "sem_carteira"
    if secao == "O":
        return "setor_publico"
    return "demais"


def integrar(reg: pd.DataFrame):
    q = {}
    reg = reg.sort_values("data_registro")
    por = {f: reg[reg["ficha"] == f] for f in "TASRM"}
    primeiro = lambda d: d.groupby("id_pessoa").first()   # triagem: vale o primeiro contato
    ultimo = lambda d: d.groupby("id_pessoa").last()      # demais fichas: vale o registro mais recente

    base = reg.groupby("id_pessoa").agg(primeiro_registro=("data_registro", "min"), vinculo_por=("vinculo_por", "first"))
    t = primeiro(por["T"])[["data_registro", "unidade", "uf", "municipio", "alega_agravo", "direitos_reclamados",
                            "apoio_possivel", "canal_chegada", "cnae_secao", "cbo_grupo", "tempo_servico"]]
    t = t.rename(columns={"data_registro": "data_triagem"})
    s = ultimo(por["S"])[["data_registro", "data_nascimento", "genero", "raca", "escolaridade", "situacao_ocupacional",
                          "beneficio_obtido"]].rename(columns={"data_registro": "data_sociojuridico"})
    m = ultimo(por["M"])[["data_registro", "cid_familias", "nexo_ocupacional", "cat_sera_emitida", "beneficio_solicitacao",
                          "documentos_providos"]].rename(columns={"data_registro": "data_medico"})
    p = base.join(t).join(s).join(m)
    for f, nome in zip("TASRM", ["triagem", "agendamento", "sociojuridico", "riscos", "medico"]):
        p[f"tem_{nome}"] = p.index.isin(por[f]["id_pessoa"])
    q["registros_repetidos_da_mesma_ficha"] = {f: int(d["id_pessoa"].duplicated().sum()) for f, d in por.items()}

    # pessoas sem triagem vinculada (triagem com nome diferente, ou atendimento sem triagem registrada):
    # usam unidade/CNAE/CBO do cabeçalho do primeiro registro, e ficam sem território
    sem_t = ~p["tem_triagem"]
    cab = primeiro(reg)[["unidade", "canal_chegada", "cnae_secao", "cbo_grupo"]]
    for c in cab.columns:
        p.loc[sem_t, c] = cab.loc[p.index[sem_t], c]
    q["pessoas"] = len(p)
    q["pessoas_sem_triagem_vinculada"] = int(sem_t.sum())
    q["pessoas_vinculadas_so_por_nome"] = int((p["vinculo_por"] == "nome").sum())

    # dimensões derivadas
    ref = p["data_triagem"].fillna(p["primeiro_registro"])
    p["ano"] = ref.dt.year.astype(int)
    idade = (ref - p["data_nascimento"]).dt.days // 365.25
    q["idades_fora_de_18_a_90"] = int(((idade < 18) | (idade > 90)).sum())
    p["faixaEtaria"] = idade.where((idade >= 18) & (idade <= 90)).map(_faixa)
    p["sexo"] = p["genero"].map({"Feminino": "feminino", "Masculino": "masculino"}).fillna("nao_informado")
    p["tipoOcorrencia"] = [_tipo_ocorrencia(a, tm, c) for a, tm, c in zip(p["alega_agravo"], p["tem_medico"], p["cid_familias"])]
    p["vinculo"] = [_vinculo(d, sec) for d, sec in zip(p["direitos_reclamados"], p["cnae_secao"])]
    p["dias_triagem_ate_medico"] = (p["data_medico"] - p["data_triagem"]).dt.days

    # eventos que viram indicadores (ver documentacao/catalogo_indicadores.csv)
    docs = p["documentos_providos"].fillna("")
    p["ind_triagens"] = p["tem_triagem"]
    p["ind_atendimentos"] = p["tem_triagem"] & (p["apoio_possivel"] == "Sim")
    p["ind_nexo_confirmado"] = p["nexo_ocupacional"] == "Sim"
    p["ind_cat_emitidas"] = p["cat_sera_emitida"] == "Sim"
    p["ind_dossies_relatorios"] = docs.str.contains("Dossiê") | docs.str.contains("Relatório médico ocupacional")
    p["ind_pedidos_b91"] = p["beneficio_solicitacao"] == "Sim, transformação de benefício."

    # a data de nascimento não segue adiante: só a faixa etária
    p = p.drop(columns=["data_nascimento", "genero"])
    destino = DADOS / "integrado" / "pessoas.csv"
    destino.parent.mkdir(parents=True, exist_ok=True)
    p.to_csv(destino, encoding="utf-8", date_format="%Y-%m-%d")
    return p, q
