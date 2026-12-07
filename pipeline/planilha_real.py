"""Leitura da planilha real "Caminhos do Trabalho - Dados anonimizados para Painel" (.xlsx, recebida em 12/2026).

Ela NÃO tem o formato previsto (exportação do Google Forms com cabeçalho + 5 fichas). Chegou assim:

  aba "trabalhadores"  uma linha por trabalhador(a): pseudônimo, sexo, idade, CNAE, CBO, tipo de vínculo,
                       "Acidente de Trabalho Identificado", localidade
  aba "triagem"        uma linha por triagem: pseudônimo, data, origem do encaminhamento, termo de consentimento,
                       demanda e a SITUAÇÃO de cada etapa (sociojurídico, riscos, psicológico, médico, CAT,
                       relatório médico, dossiê, resultado, espécie de benefício, acompanhamento psicológico)

Diferenças que mudam o pipeline (detalhes no README, seção "Dados reais"):
  - os nomes já vêm pseudonimizados (TRAB-xxxx); não há nome nem CPF, então não há o que embaralhar;
  - não há coluna de unidade/universidade: o recorte por unidade fica indisponível;
  - há tipo de vínculo, sexo e idade de verdade (antes eram aproximações);
  - as etapas vêm como texto livre ("Sim", "Pendente", uma data, "Dado não reconhecido"...), lidas por situacao();
  - CAT e relatório aparecem como ELABORADOS (resultado), não como intenção;
  - não há campo de nexo ocupacional nem de CID.

Esta etapa faz o tratamento E a integração: devolve uma linha por pessoa (pseudônimo), no formato que
agregar.py espera, e um dicionário com os números do relatório de qualidade.
"""
import difflib
import re
from datetime import date, datetime
from pathlib import Path

import pandas as pd

from .referencia import DADOS, normalizar, carregar_municipios, UFS, _secao

ABAS = ("trabalhadores", "triagem")
INICIO_PROJETO = date(2024, 1, 1)   # datas anteriores são tratadas como erro de digitação (há "2016" no lugar de "2026")
UF_PADRAO = "33"                    # RJ: usada só para desempatar nome de cidade sem UF que existe em mais de um estado

# Nome da coluna na planilha (já normalizado: sem acento, minúsculo, espaços colapsados) -> nome no pipeline.
COLUNAS = {
    "trabalhadores": {
        "nome do trabalhador a": "id_pessoa", "sexo": "sexo_bruto", "idade": "idade_bruta", "cnae": "cnae",
        "cbo": "cbo", "tipo de vinculo": "vinculo_bruto", "acidente de trabalho identificado": "acidente_bruto",
        "localidade": "localidade",
    },
    "triagem": {
        "nome do trabalhador a": "id_pessoa", "data do atendimento triagem": "data_triagem",
        "origem do encaminhamento": "origem", "termo de consentimento": "consentimento", "demanda": "demanda",
        "atendimento socio juridico": "st_sociojuridico", "riscos clinicos e subclinicos": "st_riscos",
        "atendimento psicologico": "st_psicologico", "avaliacao do adoecimento medico": "st_medico",
        "cat elaborada": "st_cat", "elaboracao de rel medico": "st_relatorio", "elaboracao de dossie": "st_dossie",
        "resultado": "resultado", "especie": "especie",
        "acompanhamento psicologico status": "st_acomp_psicologico",
    },
}


def _chave_coluna(nome):
    return normalizar(nome).lower()


def ler_abas(caminho):
    """Lê as duas abas e renomeia as colunas. Coluna esperada que não existir vira aviso, não erro."""
    avisos, abas = [], {}
    for aba in ABAS:
        df = pd.read_excel(caminho, sheet_name=aba, dtype=object)
        mapa = {c: COLUNAS[aba][_chave_coluna(c)] for c in df.columns if _chave_coluna(c) in COLUNAS[aba]}
        sobrando = [c for c in df.columns if c not in mapa]
        faltando = sorted(set(COLUNAS[aba].values()) - set(mapa.values()))
        if sobrando:
            avisos.append(f"{aba}: colunas não previstas (ignoradas): {sobrando}")
        if faltando:
            avisos.append(f"{aba}: colunas previstas ausentes: {faltando}")
        df = df.rename(columns=mapa)
        for c in faltando:
            df[c] = None
        df["id_pessoa"] = df["id_pessoa"].astype(str).str.strip()
        abas[aba] = df[df["id_pessoa"].str.match(r"^TRAB-\w+$")].copy()
        if len(abas[aba]) < len(df):
            avisos.append(f"{aba}: {len(df) - len(abas[aba])} linha(s) sem pseudônimo no formato TRAB-... descartadas")
    return abas["trabalhadores"], abas["triagem"], avisos


# --------------------------------------------------------------------------------------------- correções
ARQ_CORRECOES = DADOS / "referencia" / "correcoes.csv"


def _como_texto(v):
    if isinstance(v, (datetime, pd.Timestamp)):
        return normalizar(v.strftime("%Y-%m-%d"))
    return normalizar(_texto(v))


def aplicar_correcoes(abas, arquivo=ARQ_CORRECOES):
    """Aplica dados/referencia/correcoes.csv: troca valor_original por valor_corrigido na coluna indicada.
    A comparação ignora acentos, maiúsculas e espaços. Cada troca vai para o relatório de qualidade, para a
    coordenação conferir; correção que não casou com nenhuma célula também é listada."""
    aplicadas = []
    if not Path(arquivo).exists():
        return aplicadas
    regras = pd.read_csv(arquivo, sep=";", dtype=str, encoding="utf-8").fillna("")
    for r in regras.itertuples(index=False):
        df = abas.get(r.aba)
        if df is None or r.coluna not in df.columns:
            aplicadas.append({**r._asdict(), "celulas": 0, "obs": "aba ou coluna inexistente"})
            continue
        alvo = df[r.coluna].map(_como_texto) == normalizar(r.valor_original)
        if r.coluna.startswith("data"):
            novo = pd.Timestamp(r.valor_corrigido)
        else:
            novo = r.valor_corrigido
        df.loc[alvo, r.coluna] = novo
        aplicadas.append({**r._asdict(), "celulas": int(alvo.sum()), "obs": "" if alvo.any() else "não encontrado"})
    return aplicadas


# --------------------------------------------------------------------------------------------- valores soltos
def _texto(v):
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return ""
    return str(v).strip()


_RE_DATA = re.compile(r"(\d{1,2})\s*[/.\-]\s*(\d{1,2})\s*[/.\-]\s*(\d{2,4})")


def ler_data(v):
    """-> (date ou None, situação: 'ok' | 'vazia' | 'fora_do_periodo' | 'invalida')."""
    if isinstance(v, (datetime, pd.Timestamp)):
        d = v.date()
    elif isinstance(v, date):
        d = v
    else:
        t = _texto(v)
        if not t:
            return None, "vazia"
        m = _RE_DATA.search(t)
        if not m:
            return None, "invalida"
        dia, mes, ano = (int(x) for x in m.groups())
        ano += 2000 if ano < 100 else 0
        try:
            d = date(ano, mes, dia)
        except ValueError:
            return None, "invalida"
    if not (INICIO_PROJETO <= d <= date.today()):
        return None, "fora_do_periodo"
    return d, "ok"


def situacao(v):
    """Situação de uma etapa, escrita à mão na planilha.

    'realizado'  Sim / sim. / "Sim (03/07/25)" / uma data (a data em que a etapa aconteceu)
    'encaminhado' "Encaminhado" (relatório e dossiê: enviado, sem dizer se foi concluído)
    'pendente'   Pendente / Agendar / Agendado / Aguardando
    'nao'        Não
    'desconhecido' "Dado não reconhecido" / "Dado não recuperado"
    'vazio'      célula em branco
    'outro'      qualquer outra coisa (aparece no relatório de qualidade)
    """
    if isinstance(v, (datetime, pd.Timestamp, date)):
        return "realizado"
    t = normalizar(_texto(v)).lower()
    if not t:
        return "vazio"
    if t.startswith("sim"):
        return "realizado"
    if t.startswith(("nao recon", "dado nao")):
        return "desconhecido"
    if t.startswith("nao"):
        return "nao"
    if t.startswith("encaminhad"):
        return "encaminhado"
    if t.startswith(("pendente", "agendar", "agendado", "aguardando")):
        return "pendente"
    if _RE_DATA.search(_texto(v)):
        return "realizado"
    return "outro"


ACOMP_PSICOLOGICO = {  # coluna "Acompanhamento Psicológico - Status"
    "encerrado": "realizado", "em atendimento psicologico semanal": "realizado",
    "acolhimento inicial": "realizado", "acolhimento psicologico": "realizado",
    "nao necessitou de atendimento psicologico": "nao", "dado nao recuperado": "desconhecido",
}


def situacao_acompanhamento(v):
    t = normalizar(_texto(v)).lower()
    return ACOMP_PSICOLOGICO.get(t, "vazio" if not t else "outro")


def ler_sexo(v):
    t = normalizar(_texto(v)).lower()
    return {"feminino": "feminino", "masculino": "masculino"}.get(t, "nao_informado")


def ler_idade(v):
    """-> (idade ou None, situação: 'ok' | 'vazia' | 'fora_de_18_a_90' | 'texto')."""
    t = _texto(v)
    if not t:
        return None, "vazia"
    try:
        n = float(t.replace(",", "."))
    except ValueError:
        return None, "texto"   # ex.: "atendimento médico" digitado na coluna de idade
    return (int(n), "ok") if 18 <= n <= 90 else (None, "fora_de_18_a_90")


VINCULOS = {"clt": "clt", "servidor publico": "servidor_publico", "regime estatutario": "servidor_publico",
            "concurso publico": "servidor_publico", "efetivo concurso": "servidor_publico"}


def ler_vinculo(v):
    t = normalizar(_texto(v)).lower()
    if not t:
        return "nao_informado"
    return VINCULOS.get(t, "outro")


def ler_acidente(v):
    s = situacao(v)
    return {"realizado": "acidente_identificado", "nao": "nao_identificado"}.get(s, "nao_informado")


_RE_CNAE_REAL = re.compile(r"(?<!\d)(\d{2})\s*\.?\s*(\d{2})\s*[-./]?\s*(\d)\s*[-./]?\s*(\d{2})(?!\d)")


def ler_cnae_real(v):
    """CNAE escrito de vários jeitos: '6421-2/00', '84.11-6-00', '6422- 1/00', 'O-8411-6/00'.
    -> (código 'NNNN-N/NN' ou None, seção ou None)."""
    m = _RE_CNAE_REAL.search(_texto(v))
    if not m:
        return None, None
    a, b, c, d = m.groups()
    sec = _secao(int(a))
    return (f"{a}{b}-{c}/{d}", sec) if sec else (None, None)


_RE_CBO_REAL = re.compile(r"(?<!\d)(\d{4})(?:\s*[-–]?\s*(\d{2}))?(?!\d)")


def ler_cbo_real(v):
    """CBO: '2532-15', '411005', '2321 - Professor' (só a família, 4 dígitos, basta para o grande grupo).
    Com dois códigos ('Cargo: ... Função: ...') vale o primeiro. '07210' (5 dígitos) é rejeitado.
    -> (código ou None, grande grupo ou None, situação: 'completo' | 'familia' | 'invalido')."""
    m = _RE_CBO_REAL.search(_texto(v))
    if not m:
        return None, None, "invalido"
    fam, ocup = m.groups()
    return (f"{fam}-{ocup}", fam[0], "completo") if ocup else (fam, fam[0], "familia")


CANAIS = [  # (padrão no texto normalizado, categoria publicada). A ordem importa: o primeiro que casar vale.
    (r"serafini|gabinete", "mandato_parlamentar"),
    (r"instagram|internet|redes sociais", "internet_redes_sociais"),
    (r"advog", "indicacao_advogado"),
    (r"psicolog|medic|profissional de saude", "indicacao_profissional_saude"),
    (r"cesteh|fiocruz|cerest", "servico_saude_trabalhador"),
    (r"sindicato|assemperj|sinsprev", "sindicato_associacao"),
    (r"mprj|ministerio publico", "ministerio_publico"),
    (r"nacional", "rede_nacional_projeto"),
    (r"amig|familiar|colega|trabalhador", "indicacao_amigo_colega"),
    (r"indicacao", "indicacao_nao_especificada"),
]
ROTULOS_CANAL = {
    "mandato_parlamentar": "Mandato parlamentar (redes sociais ou gabinete)",
    "internet_redes_sociais": "Internet e redes sociais", "indicacao_advogado": "Indicação de advogado(a)",
    "indicacao_profissional_saude": "Indicação de profissional de saúde",
    "servico_saude_trabalhador": "Serviço de saúde do trabalhador (CESTEH/Fiocruz, Cerest)",
    "sindicato_associacao": "Sindicato ou associação", "ministerio_publico": "Ministério Público",
    "rede_nacional_projeto": "Coordenação nacional do projeto", "indicacao_amigo_colega": "Indicação de amigo, familiar ou colega",
    "indicacao_nao_especificada": "Indicação (não especificada)", "outro": "Outro", "nao_informado": "Não informado",
}


def ler_canal(v):
    """Agrupa a origem do encaminhamento em categorias. O texto original (que às vezes traz nomes de pessoas
    e de empresas) não segue adiante."""
    t = normalizar(_texto(v)).lower()
    if not t:
        return "nao_informado"
    for padrao, cat in CANAIS:
        if re.search(padrao, t):
            return cat
    return "outro"


# --------------------------------------------------------------------------------------------- localidade
_SIGLAS = {s: cod for s, cod in UFS.values()}


class Localizador:
    """'Rio de Janeiro/RJ', 'Niterói ', 'Sorocaba - SP', 'Rio das Ostra/RJ' -> (código UF, código IBGE)."""

    def __init__(self):
        self.por_nome, self.por_uf = carregar_municipios()
        self.todos = {}
        for (uf, nome), cod in self.por_nome.items():
            self.todos.setdefault(nome, []).append((uf, cod))

    def __call__(self, v):
        t = _texto(v)
        if not t:
            return None, None, "vazia"
        partes = [p.strip() for p in re.split(r"\s*[/]\s*|\s+-\s+|-\s*(?=[A-Za-z]{2}\s*$)", t) if p.strip()]
        uf = None
        if len(partes) > 1 and partes[-1].upper() in _SIGLAS:
            uf = _SIGLAS[partes.pop().upper()]
        if len(partes) != 1:
            return uf, None, "ambigua"   # ex.: "Ibitiara/Seabra/BA": duas cidades
        nome = normalizar(partes[0])
        if uf:
            cod = self.por_nome.get((uf, nome))
            if cod:
                return uf, cod, "exata"
            nomes = {normalizar(n): c for c, n in self.por_uf.get(uf, [])}
            perto = difflib.get_close_matches(nome, list(nomes), n=1, cutoff=0.9)
            return (uf, nomes[perto[0]], "aproximada") if perto else (uf, None, "nao_reconhecida")
        achados = self.todos.get(nome, [])
        if len(achados) == 1:
            return achados[0][0], achados[0][1], "exata_sem_uf"
        if achados:
            no_rj = [a for a in achados if a[0] == UF_PADRAO]
            if no_rj:
                return no_rj[0][0], no_rj[0][1], "desempate_rj"
            return None, None, "ambigua"
        return None, None, "nao_reconhecida"


# --------------------------------------------------------------------------------------------- integração
FAIXAS = [(18, 29, "18-29"), (30, 39, "30-39"), (40, 49, "40-49"), (50, 59, "50-59"), (60, 200, "60+")]


def _faixa(idade):
    if idade is None or pd.isna(idade):
        return "nao_informado"
    return next(rot for a, b, rot in FAIXAS if a <= idade <= b)


def _primeiro_preenchido(serie):
    s = serie.dropna()
    s = s[s.astype(str).str.strip() != ""]
    return s.iloc[0] if len(s) else None


def carregar(caminho):
    """Planilha real -> (pessoas: DataFrame com uma linha por pseudônimo, qualidade: dict)."""
    q = {}
    trab, tri, q["avisos_layout"] = ler_abas(caminho)
    q["correcoes"] = aplicar_correcoes({"trabalhadores": trab, "triagem": tri})
    q["linhas_trabalhadores"], q["linhas_triagem"] = len(trab), len(tri)

    # trabalhadores: o mesmo pseudônimo pode ter mais de uma linha (a segunda às vezes só tem anotações):
    # junta pegando, coluna a coluna, o primeiro valor preenchido
    q["pseudonimos_repetidos_trabalhadores"] = int(trab["id_pessoa"].duplicated().sum())
    t = trab.groupby("id_pessoa", sort=False).agg(_primeiro_preenchido)
    # triagem: se houver mais de uma por pessoa, vale a mais antiga (primeiro contato) e as etapas são combinadas
    q["pseudonimos_repetidos_triagem"] = int(tri["id_pessoa"].duplicated().sum())

    tri = tri.copy()
    originais = tri["data_triagem"].tolist()
    datas = [ler_data(v) for v in originais]
    tri["data_triagem"] = [d for d, _ in datas]
    q["datas_triagem"] = pd.Series([s for _, s in datas]).value_counts().to_dict()
    q["datas_triagem_descartadas"] = [str(v)[:10] for v, (_, s) in zip(originais, datas)
                                      if s in ("fora_do_periodo", "invalida")]

    etapas = ["st_sociojuridico", "st_riscos", "st_psicologico", "st_medico", "st_cat", "st_relatorio", "st_dossie"]
    for c in etapas:
        tri[c] = tri[c].map(situacao)
    tri["st_acomp_psicologico"] = tri["st_acomp_psicologico"].map(situacao_acompanhamento)
    q["situacao_das_etapas"] = {c[3:]: tri[c].value_counts().to_dict() for c in etapas + ["st_acomp_psicologico"]}

    ordem = ["realizado", "encaminhado", "pendente", "nao", "desconhecido", "outro", "vazio"]
    melhor = lambda s: min(s, key=ordem.index) if len(s) else "vazio"
    tri = tri.sort_values("data_triagem", na_position="last")
    g = tri.groupby("id_pessoa", sort=False)
    r = g.agg(data_triagem=("data_triagem", "first"), origem=("origem", _primeiro_preenchido),
              consentimento=("consentimento", _primeiro_preenchido), resultado=("resultado", _primeiro_preenchido),
              especie=("especie", _primeiro_preenchido), demanda=("demanda", _primeiro_preenchido),
              **{c: (c, melhor) for c in etapas + ["st_acomp_psicologico"]})

    p = t.join(r, how="outer")
    p["tem_cadastro"] = p.index.isin(t.index)
    p["tem_triagem"] = p.index.isin(r.index)
    q["pessoas_nas_duas_abas"] = int((p["tem_cadastro"] & p["tem_triagem"]).sum())
    q["pessoas_so_em_trabalhadores"] = int((p["tem_cadastro"] & ~p["tem_triagem"]).sum())
    q["pessoas_so_em_triagem"] = int((~p["tem_cadastro"] & p["tem_triagem"]).sum())

    # consentimento: quem recusou ou desistiu não entra em nenhum agregado (contrato de dados, item 5)
    cons = p["consentimento"].map(lambda v: normalizar(_texto(v)).lower())
    p["consentimento_cat"] = cons.map(lambda c: "sim" if c.startswith("sim") else "informado" if c.startswith("informado")
                                      else "pendente" if c.startswith("pendente") else "recusou" if c.startswith(("nao", "desistiu"))
                                      else "vazio" if not c else "outro")
    q["consentimento"] = p["consentimento_cat"].value_counts().to_dict()
    q["pessoas_excluidas_por_consentimento"] = int((p["consentimento_cat"] == "recusou").sum())
    p = p[p["consentimento_cat"] != "recusou"].copy()

    # dimensões
    p["sexo"] = p["sexo_bruto"].map(ler_sexo)
    idades = p["idade_bruta"].map(ler_idade)
    p["idade"] = [i for i, _ in idades]
    q["idade"] = pd.Series([s for _, s in idades]).value_counts().to_dict()
    p["faixaEtaria"] = p["idade"].map(_faixa)
    p["vinculo"] = p["vinculo_bruto"].map(ler_vinculo)
    p["tipoOcorrencia"] = p["acidente_bruto"].map(ler_acidente)

    cn = p["cnae"].map(ler_cnae_real)
    p["cnae_codigo"], p["cnae_secao"] = [c for c, _ in cn], [s for _, s in cn]
    preenchido = p["cnae"].map(_texto) != ""
    q["cnae"] = {"lidos": int(p["cnae_secao"].notna().sum()), "vazios": int((~preenchido).sum()),
                 "sem_codigo_reconhecivel": sorted(p.loc[preenchido & p["cnae_secao"].isna(), "cnae"].map(_texto).tolist())}
    cb = p["cbo"].map(ler_cbo_real)
    p["cbo_codigo"], p["cbo_grupo"] = [c for c, _, _ in cb], [g_ for _, g_, _ in cb]
    sit = pd.Series([s for _, _, s in cb], index=p.index)
    preenchido = p["cbo"].map(_texto) != ""
    q["cbo"] = {"completo": int((sit == "completo").sum()), "so_familia": int((sit == "familia").sum()),
                "vazios": int((~preenchido).sum()),
                "sem_codigo_reconhecivel": sorted(p.loc[preenchido & (sit == "invalido"), "cbo"].map(_texto).tolist())}

    loc = Localizador()
    lc = p["localidade"].map(loc)
    p["uf"], p["municipio"] = [u for u, _, _ in lc], [m for _, m, _ in lc]
    q["localidade"] = pd.Series([s for _, _, s in lc]).value_counts().to_dict()
    q["localidades_nao_resolvidas"] = sorted({_texto(v) for v, (_, m, s) in zip(p["localidade"], lc)
                                               if s not in ("vazia",) and m is None})

    p["canal_chegada"] = p["origem"].map(ler_canal)
    p["unidade"] = None   # a planilha não informa a unidade de atendimento
    p["ano"] = pd.array([d.year if isinstance(d, date) else None for d in p["data_triagem"]], dtype="Int64")

    # eventos que viram indicadores
    feito = lambda c: p[c] == "realizado"
    p["ind_pessoas"] = True
    p["ind_triagens"] = p["tem_triagem"]
    p["ind_sociojuridico"] = feito("st_sociojuridico")
    p["ind_psicologico"] = feito("st_psicologico") | feito("st_acomp_psicologico")
    p["ind_medico"] = feito("st_medico")
    p["ind_riscos"] = feito("st_riscos")
    p["ind_atendimentos"] = p["ind_sociojuridico"] | p["ind_psicologico"] | p["ind_medico"] | p["ind_riscos"]
    p["ind_cat_elaboradas"] = feito("st_cat")
    p["ind_relatorios_dossies"] = feito("st_relatorio") | feito("st_dossie")
    p["ind_beneficios_concedidos"] = p["resultado"].map(lambda v: normalizar(_texto(v)).lower() == "beneficio concedido")
    q["relatorio_ou_dossie_so_encaminhado"] = int(((p["st_relatorio"] == "encaminhado") | (p["st_dossie"] == "encaminhado")).sum()
                                                  - (p["ind_relatorios_dossies"] & ((p["st_relatorio"] == "encaminhado") | (p["st_dossie"] == "encaminhado"))).sum())
    q["resultado"] = p["resultado"].map(_texto).replace("", "(vazio)").value_counts().to_dict()
    q["especie"] = p["especie"].map(_texto).replace("", "(vazio)").value_counts().to_dict()
    q["pessoas"] = len(p)

    # o texto livre e os valores brutos não seguem adiante
    soltos = ["sexo_bruto", "idade_bruta", "vinculo_bruto", "acidente_bruto", "localidade", "cnae", "cbo",
              "origem", "consentimento", "demanda", "resultado", "especie"]
    q["colunas_removidas"] = soltos
    p = p.drop(columns=soltos)
    destino = DADOS / "integrado" / "pessoas.csv"
    destino.parent.mkdir(parents=True, exist_ok=True)
    p.to_csv(destino, encoding="utf-8", index_label="id_pessoa")
    return p, q
