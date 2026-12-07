"""Etapa 4 — análise: calcula os indicadores, aplica a supressão de células pequenas e publica.

Saídas (só agregados; é o que pode sair da equipe):
  saida/static/   arquivos no formato do adaptador "static" do site do observatório
                  (contrato em docs/contrato-dados.md do repositório do site):
                  capacidades.json, catalogo.json, unidades.json, consultas/{chave}.json
  saida/tabelas/  as mesmas contagens em CSV, para conferência e para a apresentação
"""
import csv
import itertools
import json
import shutil
from datetime import datetime, timezone

import pandas as pd

from .referencia import GRUPO_CBO, SAIDA, SECAO_CNAE, UNIDADES
from .fichas import DOMINIOS

LIMIAR = 5  # contagens de 1 a 4 nunca são publicadas

INDICADORES = [
    # id, título, rótulo curto, descrição (regra de cálculo), origem
    ("atendimentos", "Pessoas atendidas", "Pessoas atendidas",
     "Pessoas com triagem registrada em que o projeto respondeu \"Sim\" a \"É possível que o projeto auxilie essa pessoa?\". "
     "Conta pessoas, não registros.", "Ficha de triagem"),
    ("cat_emitidas", "CATs com emissão indicada", "CATs indicadas",
     "Pessoas cuja avaliação médica registrou \"Será emitida CAT? = Sim\". É a INTENÇÃO registrada no atendimento; "
     "a emissão efetiva só consta das planilhas locais das unidades.", "Ficha de avaliação do adoecimento e atendimento médico"),
    ("dossies_relatorios", "Dossiês e relatórios previstos", "Dossiês e relatórios",
     "Pessoas para quem a ficha médica marcou \"Dossiê\" ou \"Relatório médico ocupacional\" em \"Que documentos serão providos\". "
     "Entrega efetiva: só nas planilhas locais.", "Ficha de avaliação do adoecimento e atendimento médico"),
    ("pedidos_b91", "Pedidos de transformação de benefício", "Pedidos B31 → B91",
     "Pessoas com \"Sim, transformação de benefício\" em \"Será solicitado benefício previdenciário...\". O Forms não diz de "
     "qual para qual espécie; na prática é B31 → B91.", "Ficha de avaliação do adoecimento e atendimento médico"),
    ("triagens", "Pessoas triadas", "Triagens",
     "Pessoas com pelo menos uma ficha de triagem, atendidas depois ou não.", "Ficha de triagem"),
    ("nexo_confirmado", "Nexo ocupacional confirmado", "Nexo confirmado",
     "Pessoas com \"Há nexo ocupacional? = Sim\" na avaliação feita com o(a) médico(a) preceptor(a).",
     "Ficha de avaliação do adoecimento e atendimento médico"),
]
DIMENSOES = [
    ("uf", "UF de trabalho", "UF em que a pessoa trabalha ou trabalhava (triagem). O Forms não registra UF de residência.", None),
    ("municipio", "Município de trabalho", "Cidade em que trabalha ou trabalhava (triagem), casada com a tabela do IBGE.", None),
    ("unidade", "Unidade de atendimento", "Universidade integrante que fez o registro.", None),
    ("ano", "Ano", "Ano da triagem (ou do primeiro registro, se não houver triagem vinculada).", None),
    ("tipoOcorrencia", "Tipo de ocorrência (aproximação)",
     "Derivado das famílias de CID da ficha médica; sem ficha médica, de \"alega acidente ou doença\". "
     "O Forms não separa acidente típico de trajeto.",
     [("acidente", "Acidente (lesões e causas externas)"), ("transtorno_mental", "Transtorno mental (só CID F)"),
      ("outra_doenca", "Outras doenças"), ("agravo_sem_avaliacao", "Agravo alegado, sem avaliação médica"),
      ("outra_demanda", "Outras demandas")]),
    ("vinculo", "Vínculo (aproximação)",
     "O Forms não pergunta o tipo de vínculo. Aproximação por \"carteira não assinada\" e pela seção CNAE.",
     [("sem_carteira", "Reclama carteira não assinada"), ("setor_publico", "Administração pública (CNAE)"),
      ("demais", "Demais / não identificável")]),
    ("sexo", "Gênero", "Gênero declarado na ficha sociojurídica.",
     [("feminino", "Feminino"), ("masculino", "Masculino"), ("nao_informado", "Não informado / sem ficha sociojurídica")]),
    ("faixaEtaria", "Faixa etária", "Idade na triagem, pela data de nascimento da ficha sociojurídica.",
     [("18-29", "18 a 29 anos"), ("30-39", "30 a 39 anos"), ("40-49", "40 a 49 anos"), ("50-59", "50 a 59 anos"),
      ("60+", "60 anos ou mais"), ("nao_informado", "Não informado / sem ficha sociojurídica")]),
]
DIM_SITE = [d[0] for d in DIMENSOES]
DISTRIBUICOES = ["tipoOcorrencia", "vinculo", "sexo", "faixaEtaria"]  # painel de perfil do site
DIM_EXTRAS = {"canal_chegada": "Canal de chegada", "cnae_secao": "Seção CNAE", "cbo_grupo": "Grande grupo CBO",
              "raca": "Raça/cor", "situacao_ocupacional": "Situação ocupacional"}


def celula(valor, limiar=LIMIAR):
    return {"valor": None, "suprimido": True} if 0 < valor < limiar else {"valor": int(valor), "suprimido": False}


def suprimir_conjunto(valores, total, limiar=LIMIAR):
    """Supressão primária (1..limiar-1) e complementar: se sobrar UMA célula oculta num conjunto cujo total é
    publicado, ela seria deduzida por subtração; então oculta-se também a menor célula positiva restante.
    Mesma regra de src/domain/supressao.ts do site."""
    cels = [celula(v, limiar) for v in valores]
    tot = celula(total, limiar)
    if tot["suprimido"]:
        cels = [{"valor": None, "suprimido": True} if v > 0 else c for v, c in zip(valores, cels)]
    elif sum(c["suprimido"] for c in cels) == 1:
        visiveis = [(v, i) for i, (v, c) in enumerate(zip(valores, cels)) if not c["suprimido"] and v > 0]
        if visiveis:
            cels[min(visiveis)[1]] = {"valor": None, "suprimido": True}
    return cels, tot


def consultar(p, indicador, filtros, agrupar_por, meta):
    """Responde a uma Consulta do contrato com um ResultadoAgregado já suprimido."""
    d = p[p[f"ind_{indicador}"].astype(bool)]
    for k, v in filtros.items():
        d = d[(d[k] == v).fillna(False).astype(bool)]
    total = len(d)
    linhas = []
    if agrupar_por:
        dim = agrupar_por[0]
        cont = d[dim].dropna().astype(str).value_counts().sort_index()
        cels, tot = suprimir_conjunto(cont.tolist(), total)
        linhas = [{"chaves": {dim: k}, **c} for k, c in zip(cont.index, cels)]
    else:
        tot = celula(total)
    return {"indicador": indicador, "agruparPor": list(agrupar_por), "linhas": linhas, "total": tot, "meta": meta}


def chave_consulta(indicador, filtros, agrupar_por):
    """Igual a chaveConsulta() do site, antes do encodeURIComponent (o servidor decodifica a URL para achar o arquivo)."""
    partes = [f"i={indicador}"]
    partes += [f"{k}={filtros[k]}" for k in sorted(filtros, key=str.lower)]
    if agrupar_por:
        partes.append("g=" + ",".join(agrupar_por))
    return ";".join(partes)


NOTAS_SINTETICO = [
    "Definições em validação com a coordenação do projeto (status \"hipotese\").",
    "Território = local de trabalho informado na triagem, não de residência.",
    "CAT, dossiês, relatórios e pedidos de benefício refletem o que foi indicado no atendimento; "
    "a efetivação consta apenas das planilhas locais.",
    "\"Tipo de ocorrência\" e \"Vínculo\" são aproximações: o formulário não tem esses campos.",
]


def _catalogo(p, meta, ficticio, perfil=None):
    perfil = perfil or PERFIL_SINTETICO
    return {
        "versaoDados": meta["versaoDados"], "atualizadoEm": meta["geradoEm"][:10], "limiarSupressao": LIMIAR,
        "ficticio": ficticio, "anos": sorted(int(a) for a in p["ano"].dropna().unique()),
        "indicadores": [{"id": i, "titulo": t, "rotuloCurto": r, "descricao": desc, "medida": "contagem", "origem": o,
                         "dimensoes": DIM_SITE, "status": "hipotese"} for i, t, r, desc, o in perfil["indicadores"]],
        "dimensoes": [{"id": i, "rotulo": r, "descricao": desc, **({"valores": [{"id": a, "rotulo": b} for a, b in vals]}
                                                                  if vals else {})} for i, r, desc, vals in perfil["dimensoes"]],
        "notas": list(perfil["notas"])
        + (["DADOS SINTÉTICOS gerados por computador para testar o pipeline. Não descrevem o projeto."] if ficticio else []),
    }


def _unidades():
    from .referencia import UFS, SIGLA_PARA_NOME
    return [{"id": u["id"], "nome": f"Unidade {u['cidade']}" + (" (IFSP)" if u["id"].endswith("ifsp") else ""),
             "cidade": u["cidade"], "uf": u["uf"], "codigoUf": UFS[SIGLA_PARA_NOME[u["uf"]]][1],
             "municipioIbge": u["municipio_ibge"], "coord": u["coord"], "instituicao": u["instituicao"], "servicos": []}
            for u in UNIDADES]


def publicar(p, ficticio=True, completo=False, perfil=None):
    """Pré-calcula as consultas que o site faz. completo=False publica os recortes essenciais (filtros temáticos só
    no nível Brasil; UF e unidade só com filtro de ano), o que também reduz o risco de ataque por diferença."""
    agora = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    meta = {"versaoDados": ("sintetico-" if ficticio else "") + agora[:7], "geradoEm": agora,
            "limiarSupressao": LIMIAR, "ficticio": ficticio}
    raiz = SAIDA / "static"
    if raiz.exists():  # limpa a publicação anterior; se a pasta não permitir apagar, os arquivos são sobrescritos
        shutil.rmtree(raiz, ignore_errors=True)
    (raiz / "consultas").mkdir(parents=True, exist_ok=True)
    grava = lambda nome, obj: (raiz / nome).write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    perfil = perfil or PERFIL_SINTETICO
    cat = _catalogo(p, meta, ficticio, perfil)
    grava("catalogo.json", cat)
    grava("unidades.json", _unidades())
    grava("capacidades.json", {"dimensoes": DIM_SITE, "maxDimensoes": 1, "consultaEmLote": False})

    inds = [i[0] for i in perfil["indicadores"]]
    dims = {d[0]: d for d in perfil["dimensoes"]}
    anos = [None] + cat["anos"]
    tipos = [None] + [v[0] for v in dims["tipoOcorrencia"][3]]
    vincs = [None] + [v[0] for v in dims["vinculo"][3]]
    ufs = sorted(p["uf"].dropna().unique())
    unidades = sorted(p["unidade"].dropna().unique())
    n = 0

    def emitir(ind, filtros, g):
        nonlocal n
        filtros = {k: v for k, v in filtros.items() if v is not None}
        r = consultar(p, ind, filtros, g, meta)
        (raiz / "consultas" / (chave_consulta(ind, filtros, g) + ".json")).write_text(
            json.dumps(r, ensure_ascii=False), encoding="utf-8")
        n += 1

    def painel(filtros):
        for ind in inds:
            emitir(ind, filtros, [])
        for dim in perfil["distribuicoes"]:
            emitir("atendimentos", filtros, [dim])

    for ano, tipo, vinc in itertools.product(anos, tipos, vincs):
        tematico = (tipo is not None) + (vinc is not None)
        if tematico == 2 and not completo:
            continue
        base = {"ano": ano, "tipoOcorrencia": tipo, "vinculo": vinc}
        for ind in inds:
            emitir(ind, base, ["uf"])
            if unidades:  # sem unidade nos dados, o site mostra "recorte indisponível" em vez de zeros
                emitir(ind, base, ["unidade"])
        painel(base)
        if tematico and not completo:
            continue
        for uf in ufs:
            for ind in inds:
                emitir(ind, {**base, "uf": uf}, ["municipio"])
            painel({**base, "uf": uf})
        for un in unidades:
            painel({**base, "unidade": un})
    return n, meta


def tabelas(p, perfil=None):
    """CSV legível com as contagens nacionais por dimensão, já com supressão, e o funil do atendimento."""
    perfil = perfil or PERFIL_SINTETICO
    dest = SAIDA / "tabelas"
    dest.mkdir(parents=True, exist_ok=True)
    rot = {d[0]: dict(d[3]) for d in perfil["dimensoes"] if d[3]}
    rot["cnae_secao"], rot["cbo_grupo"] = SECAO_CNAE, GRUPO_CBO
    rot.update(perfil.get("rotulos_extras", {}))
    rot["unidade"] = {u["id"]: f"{u['cidade']}/{u['uf']} ({u['sigla_forms']})" for u in UNIDADES}
    meta = {}
    with open(dest / "indicadores_por_dimensao.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["indicador", "dimensao", "categoria", "rotulo", "valor", "suprimido"])
        for ind in [i[0] for i in perfil["indicadores"]] + perfil.get("indicadores_so_tabela", []):
            tot = consultar(p, ind, {}, [], meta)["total"]
            w.writerow([ind, "total", "", "Brasil", tot["valor"] if not tot["suprimido"] else "", tot["suprimido"]])
            for dim in ["ano", "unidade", "uf", "municipio"] + perfil["distribuicoes"] + list(perfil["extras"]):
                for l in consultar(p, ind, {}, [dim], meta)["linhas"]:
                    k = l["chaves"][dim]
                    w.writerow([ind, dim, k, rot.get(dim, {}).get(k, k), "" if l["suprimido"] else l["valor"], l["suprimido"]])
    if "funil" in perfil:
        etapas = perfil["funil"](p)
    else:
        etapas = [("Pessoas triadas", p["tem_triagem"]), ("Atendimento viável", p["ind_atendimentos"]),
              ("Com agendamento", p["ind_atendimentos"] & p["tem_agendamento"]),
              ("Com ficha sociojurídica", p["ind_atendimentos"] & p["tem_sociojuridico"]),
              ("Com levantamento de riscos", p["ind_atendimentos"] & p["tem_riscos"]),
              ("Com avaliação médica", p["ind_atendimentos"] & p["tem_medico"]),
              ("Com nexo confirmado", p["ind_atendimentos"] & p["ind_nexo_confirmado"]),
              ("Com CAT indicada", p["ind_atendimentos"] & p["ind_cat_emitidas"])]
    with open(dest / "funil_atendimento.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["etapa", "pessoas", "suprimido"])
        for nome, m in etapas:
            c = celula(int(m.sum()))
            w.writerow([nome, "" if c["suprimido"] else c["valor"], c["suprimido"]])
    return etapas


def conferir_publicacao():
    """Relê tudo o que foi publicado e garante que nenhuma contagem de 1 a 4 escapou e que o formato está íntegro."""
    erros, n = [], 0
    for arq in (SAIDA / "static" / "consultas").glob("*.json"):
        r = json.loads(arq.read_text(encoding="utf-8"))
        n += 1
        for c in [r["total"]] + r["linhas"]:
            if c["suprimido"] != (c["valor"] is None) or (c["valor"] is not None and 0 < c["valor"] < LIMIAR):
                erros.append(arq.name)
        visiveis = [l for l in r["linhas"] if not l["suprimido"]]
        if len(r["linhas"]) - len(visiveis) == 1 and not r["total"]["suprimido"] and len(visiveis) > 0:
            # uma única célula oculta só é aceitável se as linhas não somam o total (há pessoas sem a dimensão)
            if sum(l["valor"] for l in visiveis) + LIMIAR > r["total"]["valor"] >= sum(l["valor"] for l in visiveis) + 1:
                erros.append(arq.name + " (dedutível por subtração)")
    return n, erros


# ------------------------------------------------------------------------------------------------- perfis
# Um "perfil" diz quais indicadores e dimensões publicar e como descrevê-los no catálogo do site.
# Os ids das dimensões são fixos (o site filtra por uf, municipio, unidade, ano, tipoOcorrencia, vinculo e mostra
# sexo e faixaEtaria); os VALORES e rótulos de cada uma vêm do catálogo e podem mudar.

PERFIL_SINTETICO = {
    "indicadores": INDICADORES, "dimensoes": DIMENSOES, "distribuicoes": DISTRIBUICOES, "extras": DIM_EXTRAS,
    "notas": NOTAS_SINTETICO,
}

_ORIGEM_TRIAGEM = "Planilha recebida, aba \"triagem\""
INDICADORES_REAL = [
    ("atendimentos", "Pessoas com atendimento realizado", "Pessoas atendidas",
     "Pessoas com pelo menos uma etapa registrada como realizada (\"Sim\" ou uma data) em atendimento sociojurídico, "
     "atendimento ou acompanhamento psicológico, avaliação médica ou levantamento de riscos. Conta pessoas.", _ORIGEM_TRIAGEM),
    ("triagens", "Pessoas triadas", "Triagens", "Pessoas com uma linha na aba de triagem.", _ORIGEM_TRIAGEM),
    ("sociojuridico", "Atendimento sociojurídico realizado", "Sociojurídico",
     "Coluna \"Atendimento sócio-jurídico\" com \"Sim\" ou uma data. \"Pendente\", \"Agendar\" e \"Agendado\" não contam.",
     _ORIGEM_TRIAGEM),
    ("psicologico", "Atendimento psicológico realizado", "Psicológico",
     "Coluna \"Atendimento psicológico\" com \"Sim\" ou uma data, ou \"Acompanhamento psicológico - status\" igual a "
     "encerrado, em atendimento semanal ou acolhimento.", _ORIGEM_TRIAGEM),
    ("medico", "Avaliação médica realizada", "Avaliação médica",
     "Coluna \"Avaliação do adoecimento / Médico\" com \"Sim\" ou uma data.", _ORIGEM_TRIAGEM),
    ("cat_elaboradas", "CATs elaboradas", "CATs elaboradas",
     "Coluna \"CAT elaborada\" com \"Sim\" ou uma data.", _ORIGEM_TRIAGEM),
    ("relatorios_dossies", "Relatórios médicos e dossiês elaborados", "Relatórios e dossiês",
     "\"Elaboração de relatório médico\" ou \"Elaboração de dossiê\" com \"Sim\" ou uma data. \"Encaminhado\" não conta "
     "(a planilha não diz se foi concluído).", _ORIGEM_TRIAGEM),
    ("beneficios_concedidos", "Benefícios concedidos", "Benefícios concedidos",
     "Coluna \"Resultado\" igual a \"Benefício concedido\". A coluna é pouco preenchida.", _ORIGEM_TRIAGEM),
]
DIMENSOES_REAL = [
    ("uf", "UF", "UF da coluna \"Localidade\" (aba trabalhadores). A planilha não diz se é local de trabalho ou de "
     "residência. Cidade sem UF foi casada pelo nome na tabela do IBGE.", None),
    ("municipio", "Município", "Cidade da coluna \"Localidade\", casada com a tabela de municípios do IBGE.", None),
    ("unidade", "Unidade de atendimento", "A planilha recebida não identifica a unidade: recorte indisponível.", None),
    ("ano", "Ano", "Ano da data da triagem.", None),
    ("tipoOcorrencia", "Acidente de trabalho identificado",
     "Coluna \"Acidente de Trabalho Identificado\" (aba trabalhadores). A planilha não detalha o tipo de acidente "
     "nem se inclui doença ocupacional.",
     [("acidente_identificado", "Sim"), ("nao_identificado", "Não"), ("nao_informado", "Não informado")]),
    ("vinculo", "Tipo de vínculo", "Coluna \"Tipo de vínculo\". Servidor público reúne \"servidor público\", "
     "\"regime estatutário\", \"concurso público\" e \"efetivo - concurso\".",
     [("clt", "CLT"), ("servidor_publico", "Servidor público (estatutário)"), ("outro", "Outro"),
      ("nao_informado", "Não informado")]),
    ("sexo", "Sexo", "Coluna \"Sexo\" (aba trabalhadores).",
     [("feminino", "Feminino"), ("masculino", "Masculino"), ("nao_informado", "Não informado")]),
    ("faixaEtaria", "Faixa etária", "Coluna \"Idade\". Valores fora de 18 a 90 anos ou em texto contam como não informados.",
     [("18-29", "18 a 29 anos"), ("30-39", "30 a 39 anos"), ("40-49", "40 a 49 anos"), ("50-59", "50 a 59 anos"),
      ("60+", "60 anos ou mais"), ("nao_informado", "Não informado")]),
]


def _funil_real(p):
    return [("Pessoas registradas (alguma das duas abas)", p["ind_pessoas"]), ("Com triagem", p["ind_triagens"]),
            ("Com algum atendimento realizado", p["ind_atendimentos"]),
            ("Atendimento sociojurídico", p["ind_sociojuridico"]), ("Atendimento psicológico", p["ind_psicologico"]),
            ("Levantamento de riscos", p["ind_riscos"]), ("Avaliação médica", p["ind_medico"]),
            ("CAT elaborada", p["ind_cat_elaboradas"]), ("Relatório médico ou dossiê", p["ind_relatorios_dossies"]),
            ("Benefício concedido", p["ind_beneficios_concedidos"])]


def perfil_real():
    from .planilha_real import ROTULOS_CANAL
    return {
        "indicadores": INDICADORES_REAL, "dimensoes": DIMENSOES_REAL, "distribuicoes": DISTRIBUICOES,
        "extras": {"canal_chegada": "Origem do encaminhamento", "cnae_secao": "Seção CNAE", "cbo_grupo": "Grande grupo CBO"},
        "indicadores_so_tabela": ["pessoas", "riscos"],
        "rotulos_extras": {"canal_chegada": ROTULOS_CANAL},
        "funil": _funil_real,
        "notas": [
            "Dados reais, anonimizados pela coordenação antes do envio. Definições em validação (status \"hipotese\").",
            "Pessoas que recusaram ou desistiram do termo de consentimento não entram em nenhum número.",
            "Território = coluna \"Localidade\" da planilha; não se sabe se é local de trabalho ou de residência.",
            "A planilha não identifica a unidade de atendimento: o recorte por unidade está indisponível.",
            "Contagens de 1 a 4 aparecem como \"menos de 5\" para proteger as pessoas atendidas.",
        ],
    }
