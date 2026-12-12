"""Roda o pipeline inteiro: trata, integra, agrega e publica.

    python executar.py --planilha dados/bruto/arquivo.xlsx       # planilha real recebida em 12/2026 (2 abas)
    python executar.py --bruto caminho.csv --reais    # exportação do Forms, se um dia chegar nesse formato
    python executar.py --completo         # publica todas as combinações de filtros do site (dezenas de milhares de arquivos)

Requisitos: Python 3.10+ e pandas.
"""
import argparse
import csv
import json
import os
import sys
from pathlib import Path

from pipeline import agregar, fichas, integrar, planilha_real, tratar
from pipeline.referencia import RAIZ, SAIDA, UNIDADES

LIMITE_MINIMO = 20  # menos pessoas que isso indica planilha vazia ou cortada


def escrever_documentacao():
    doc = RAIZ / "documentacao"
    doc.mkdir(exist_ok=True)
    linhas = fichas.dicionario()
    with open(doc / "dicionario_de_dados.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(linhas[0]), delimiter=";")
        w.writeheader()
        w.writerows(linhas)
    with open(doc / "catalogo_indicadores.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["id", "titulo", "regra_de_calculo", "ficha_de_origem", "unidade_de_contagem", "status"])
        for i, t, _, desc, o in agregar.INDICADORES:
            w.writerow([i, t, desc, o, "pessoa (pseudônimo)", "hipótese - validar com a coordenação"])
    with open(doc / "unidades.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(UNIDADES[0]), delimiter=";")
        w.writeheader()
        w.writerows(UNIDADES)
    return len(linhas)


def relatorio(q_t, q_i, etapas, n_arquivos, erros, ficticio, origem):
    pct = lambda a, b: f"{100 * a / b:.1f}%" if b else "-"
    tri = q_t["triagens"]
    L = ["# Relatório de qualidade da carga", "",
         f"Origem: `{origem}`" + (" — **base sintética, números sem significado real**" if ficticio else ""), "",
         "## Coleta e tratamento", "",
         f"- Registros lidos: {q_t['registros_lidos']}; duplicados removidos: {q_t['duplicados_removidos']}; "
         f"tratados: {q_t['registros_tratados']}",
         f"- Registros por ficha: {q_t['registros_por_ficha']}",
         f"- Divergências de layout em relação à especificação: {len(q_t['avisos_layout'])}",
         f"- Colunas removidas (identificadores, equipe, texto livre): {q_t['colunas_removidas']}",
         f"- Valores fora do domínio do Forms: {q_t['valores_fora_do_dominio'] or 'nenhum'}",
         f"- CNAE: {q_t['cnae']} (padrão = como no Forms; recuperado = código achado em texto fora do padrão)",
         f"- CBO: {q_t['cbo']}",
         f"- Triagens sem UF: {q_t['triagens_sem_uf']} ({pct(q_t['triagens_sem_uf'], tri)}); "
         f"sem município reconhecido: {q_t['triagens_sem_municipio_reconhecido']} "
         f"({pct(q_t['triagens_sem_municipio_reconhecido'], tri)})",
         f"- Registros com CPF inválido (fichas que pedem CPF): {q_t['registros_com_cpf_invalido']}",
         f"- Nome igual com CPFs diferentes na mesma unidade: {q_t['homonimos_na_mesma_unidade']}", "",
         "## Integração", "",
         f"- Pessoas distintas: {q_i['pessoas']}",
         f"- Pessoas sem triagem vinculada: {q_i['pessoas_sem_triagem_vinculada']} "
         f"({pct(q_i['pessoas_sem_triagem_vinculada'], q_i['pessoas'])}) — a triagem não pede CPF",
         f"- Pessoas vinculadas só por nome + unidade: {q_i['pessoas_vinculadas_so_por_nome']}",
         f"- Fichas repetidas da mesma pessoa (vale a mais recente): {q_i['registros_repetidos_da_mesma_ficha']}",
         f"- Idades fora de 18 a 90 anos (tratadas como não informadas): {q_i['idades_fora_de_18_a_90']}", "",
         "## Funil do atendimento", "", "| Etapa | Pessoas |", "|---|---|"]
    L += [f"| {nome} | {int(m.sum())} |" for nome, m in etapas]
    L += ["", "## Publicação", "", f"- Arquivos de consulta gerados em `saida/static/consultas`: {n_arquivos}",
          f"- Conferência da supressão (nenhuma contagem de 1 a 4 publicada): "
          f"{'OK' if not erros else 'FALHOU em ' + str(len(erros)) + ' arquivo(s)'}", ""]
    (SAIDA / "relatorio_qualidade.md").write_text("\n".join(L), encoding="utf-8")
    (SAIDA / "qualidade.json").write_text(json.dumps({"tratamento": q_t, "integracao": q_i}, ensure_ascii=False, indent=1, default=str),
                                          encoding="utf-8")


PAGINA = """<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Dados do Observatório Caminhos do Trabalho</title>
<style>body{{font:16px/1.6 system-ui,-apple-system,"Segoe UI",Roboto,Arial,sans-serif;color:#1d2733;max-width:760px;margin:0 auto;padding:40px 22px}}
h1{{color:#0a284b;font-size:26px;margin:0 0 6px}} .sub{{color:#5b6775;margin:0 0 28px}} code{{background:#f3f5f8;border:1px solid #dde3ea;border-radius:4px;padding:1px 5px}}
li{{margin:6px 0}} a{{color:#21888d}} .caixa{{background:#f6f8fa;border:1px solid #dde3ea;border-radius:8px;padding:14px 18px;margin:20px 0}}</style></head>
<body>
<h1>Dados do Observatório Caminhos do Trabalho</h1>
<p class="sub">Atualizado em {gerado} (horário de Brasília).</p>
<p>Este endereço não é uma página para leitura: ele guarda os <strong>arquivos de dados agregados</strong> que o painel do
Observatório lê. Eles são gerados automaticamente a cada 6 horas a partir da planilha de atendimentos do projeto.</p>
<div class="caixa">Só há totais agregados. Contagens de 1 a 4 aparecem como ocultas, e nenhum dado individual é publicado.</div>
<h2>Arquivos</h2>
<ul>
<li><a href="catalogo.json"><code>catalogo.json</code></a>: indicadores, filtros, anos disponíveis e notas metodológicas.</li>
<li><a href="unidades.json"><code>unidades.json</code></a>: unidades do projeto.</li>
<li><a href="capacidades.json"><code>capacidades.json</code></a>: o que esta fonte de dados oferece.</li>
<li><code>consultas/</code>: um arquivo por consulta ({n} arquivos). Exemplo:
<a href="consultas/i%3Datendimentos%3Bg%3Duf.json"><code>consultas/i=atendimentos;g=uf.json</code></a> (pessoas atendidas por UF).</li>
</ul>
<h2>Indicadores</h2>
<ul>{indicadores}</ul>
<p>Painel: <a href="https://reginaldogamajr.github.io/Trabalho-de-computadores-e-sociedade-2026-2/">reginaldogamajr.github.io/Trabalho-de-computadores-e-sociedade-2026-2</a><br>
Código que gera estes arquivos: <a href="https://github.com/arturtaboada/observatorio-dados">github.com/arturtaboada/observatorio-dados</a><br>
Relatório do projeto: <a href="relatorio/">relatorio/</a></p>
</body></html>
"""


def pagina_inicial():
    """Página index.html na raiz da publicação, para quem abrir o endereço no navegador não ver "page not found"."""
    import html
    static = SAIDA / "static"
    cat = json.loads((static / "catalogo.json").read_text(encoding="utf-8"))
    n = len(list((static / "consultas").glob("*.json")))
    inds = "".join(f"<li><strong>{html.escape(i['titulo'])}</strong>: {html.escape(i['descricao'])}</li>"
                   for i in cat["indicadores"])
    from datetime import datetime
    from zoneinfo import ZoneInfo
    gerado = datetime.now(ZoneInfo("America/Sao_Paulo")).strftime("%d/%m/%Y %H:%M")
    (static / "index.html").write_text(PAGINA.format(gerado=gerado, n=n, indicadores=inds),
                                       encoding="utf-8")


def copiar_relatorio():
    """Publica o relatório do projeto (relatorio/index.html do repositório) junto com os dados, em /relatorio/."""
    import shutil
    origem = RAIZ / "relatorio" / "index.html"
    if origem.exists():
        destino = SAIDA / "static" / "relatorio"
        destino.mkdir(parents=True, exist_ok=True)
        shutil.copy(origem, destino / "index.html")


def resumo_qualidade(q):
    """Resumo SÓ com contagens dos problemas encontrados na planilha: pode aparecer nos registros públicos do
    GitHub Actions. Os valores em si ficam no relatório de qualidade, que não é publicado."""
    itens = {
        "localidades não reconhecidas": len(q["localidades_nao_resolvidas"]),
        "CNAE sem código reconhecível": len(q["cnae"]["sem_codigo_reconhecivel"]),
        "CBO sem código válido": len(q["cbo"]["sem_codigo_reconhecivel"]),
        "datas de triagem descartadas": len(q["datas_triagem_descartadas"]),
        "idades escritas como texto": q["idade"].get("texto", 0),
        "valores desconhecidos nas etapas": sum(v.get("outro", 0) for v in q["situacao_das_etapas"].values()),
        "correções que não encontraram o valor": sum(1 for c in q["correcoes"] if c["celulas"] == 0),
    }
    print("[qualidade] " + "; ".join(f"{k}: {v}" for k, v in itens.items()))
    total = sum(itens.values())
    if total and os.environ.get("CI", "").lower() == "true":
        # aparece em "Annotations" no resumo da execução do GitHub
        print(f"::warning title=Qualidade dos dados::{total} ocorrência(s) na planilha não foram resolvidas pelo "
              "pipeline (ver contagens no passo 'Gerar os agregados'). Rode localmente e leia "
              "dados/integrado/relatorio_qualidade.md para ver quais são.")
    return itens


def relatorio_real(q, etapas, n_arquivos, erros, origem):
    """Relatório de qualidade da planilha real (formato diferente do previsto; ver pipeline/planilha_real.py)."""
    def pct(a, b):
        return f"{100 * a / b:.0f}%" if b else "-"
    n = q["pessoas"]
    L = ["# Relatório de qualidade da carga", "", f"Origem: `{origem}` (dados reais, anonimizados pela coordenação)", "",
         "Este relatório é para a equipe: traz contagens sem supressão e alguns valores brutos para corrigir na fonte.",
         "Não publicar.", "",
         "## Leitura", "",
         f"- Linhas lidas: {q['linhas_trabalhadores']} na aba trabalhadores, {q['linhas_triagem']} na aba triagem",
         f"- Avisos de layout: {q['avisos_layout'] or 'nenhum'}",
         f"- Pseudônimos repetidos na aba trabalhadores (linhas juntadas): {q['pseudonimos_repetidos_trabalhadores']}",
         f"- Pseudônimos repetidos na aba triagem: {q['pseudonimos_repetidos_triagem']}",
         f"- Pessoas nas duas abas: {q['pessoas_nas_duas_abas']}; só em trabalhadores: {q['pessoas_so_em_trabalhadores']}; "
         f"só em triagem: {q['pessoas_so_em_triagem']}",
         f"- Termo de consentimento: {q['consentimento']}",
         f"- **Excluídas por recusa ou desistência do termo: {q['pessoas_excluidas_por_consentimento']}**",
         f"- Pessoas consideradas: {n}", "",
         "## Correções aplicadas (dados/referencia/correcoes.csv)", "",
         "| Aba | Coluna | Original | Corrigido | Células | Motivo |", "|---|---|---|---|---|---|"]
    L += [f"| {c['aba']} | {c['coluna']} | {c['valor_original']} | {c['valor_corrigido']} | {c['celulas']}"
          f"{' (' + c['obs'] + ')' if c['obs'] else ''} | {c['motivo']} |" for c in q["correcoes"]]
    L += ["",
         "## Qualidade dos campos (pessoas consideradas)", "",
         f"- Data da triagem: {q['datas_triagem']}. Descartadas (fora de 2024 até hoje ou ilegíveis): "
         f"{q['datas_triagem_descartadas'] or 'nenhuma'}",
         f"- Idade: {q['idade']} (\"texto\" = anotação digitada na coluna de idade)",
         f"- CNAE: {q['cnae']['lidos']} lidos, {q['cnae']['vazios']} vazios; sem código: {q['cnae']['sem_codigo_reconhecivel']}",
         f"- CBO: {q['cbo']['completo']} completos, {q['cbo']['so_familia']} só com a família (4 dígitos), "
         f"{q['cbo']['vazios']} vazios; sem código válido: {q['cbo']['sem_codigo_reconhecivel']}",
         f"- Localidade: {q['localidade']}. Não resolvidas: {q['localidades_nao_resolvidas'] or 'nenhuma'}",
         f"- Relatório ou dossiê só \"encaminhado\" (não contados): {q['relatorio_ou_dossie_so_encaminhado']} pessoa(s)",
         f"- Resultado: {q['resultado']}; espécie: {q['especie']}", "",
         "### Situação de cada etapa (linhas da triagem)", "", "| Etapa | Situações |", "|---|---|"]
    L += [f"| {k} | {v} |" for k, v in q["situacao_das_etapas"].items()]
    L += ["", "## Funil (sem supressão, uso interno)", "", "| Etapa | Pessoas | % das registradas |", "|---|---|---|"]
    L += [f"| {nome} | {int(m.sum())} | {pct(int(m.sum()), n)} |" for nome, m in etapas]
    L += ["", "## Publicação", "", f"- Arquivos de consulta gerados em `saida/static/consultas`: {n_arquivos}",
          f"- Conferência da supressão (nenhuma contagem de 1 a 4 publicada): "
          f"{'OK' if not erros else 'FALHOU em ' + str(len(erros)) + ' arquivo(s)'}", ""]
    # fica em dados/integrado/ (fora do Git), não em saida/: tem contagens sem supressão
    destino = RAIZ / "dados" / "integrado"
    destino.mkdir(parents=True, exist_ok=True)
    (destino / "relatorio_qualidade.md").write_text("\n".join(L), encoding="utf-8")
    (destino / "qualidade.json").write_text(json.dumps(q, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bruto", type=Path, help="CSV exportado da planilha de respostas do Forms")
    ap.add_argument("--reais", action="store_true", help="marca a publicação como dados reais (ficticio=false)")
    ap.add_argument("--planilha", type=Path, help="planilha real .xlsx (abas trabalhadores e triagem)")
    ap.add_argument("--completo", action="store_true", help="publica todas as combinações de filtros")
    a = ap.parse_args()
    if not (a.planilha or a.bruto):
        ap.error("informe --planilha (planilha real .xlsx) ou --bruto (exportação do Forms)")
    if a.reais and not a.bruto:
        ap.error("--reais exige --bruto")

    if a.planilha:
        SAIDA.mkdir(exist_ok=True)
        perfil = agregar.perfil_real()
        pessoas, q = planilha_real.carregar(a.planilha)
        # proteção: se o formato mudou, para ANTES de publicar (o site continua com a publicação anterior)
        ausentes = [av for av in q["avisos_layout"] if "ausentes" in av]
        if ausentes:
            raise SystemExit("Formato da planilha mudou; nada foi publicado. " + " | ".join(ausentes))
        if q["pessoas"] < LIMITE_MINIMO:
            raise SystemExit(f"Só {q['pessoas']} pessoa(s) lida(s); nada foi publicado (planilha vazia ou incompleta?)")
        print(f"[2-3] tratamento e integração: {q['pessoas']} pessoas "
              f"({q['pessoas_excluidas_por_consentimento']} excluídas por recusa do termo)")
        resumo_qualidade(q)
        etapas = agregar.tabelas(pessoas, perfil)
        n_arq, _ = agregar.publicar(pessoas, ficticio=False, completo=a.completo, perfil=perfil)
        pagina_inicial()
        copiar_relatorio()
        n_conf, erros = agregar.conferir_publicacao()
        relatorio_real(q, etapas, n_arq, erros, a.planilha.name)
        print(f"[4] publicação: {n_arq} consultas em saida/static; supressão conferida em {n_conf} arquivos: "
              f"{'OK' if not erros else 'FALHOU'}")
        if erros:
            raise SystemExit("Há contagens pequenas publicadas: " + ", ".join(erros[:5]))
        return

    n_vars = escrever_documentacao()
    print(f"[1] levantamento: dicionário com {n_vars} variáveis e catálogo de indicadores em documentacao/")
    bruto = a.bruto
    reg, q_t = tratar.tratar(bruto)
    print(f"[2] tratamento: {q_t['registros_tratados']} registros ({q_t['duplicados_removidos']} duplicados removidos)")
    pessoas, q_i = integrar.integrar(reg)
    print(f"[3] integração: {q_i['pessoas']} pessoas ({q_i['pessoas_sem_triagem_vinculada']} sem triagem vinculada)")
    SAIDA.mkdir(exist_ok=True)
    etapas = agregar.tabelas(pessoas)
    n_arq, _ = agregar.publicar(pessoas, ficticio=not a.reais, completo=a.completo)
    n_conf, erros = agregar.conferir_publicacao()
    relatorio(q_t, q_i, etapas, n_arq, erros, not a.reais, Path(bruto).name)
    print(f"[4] publicação: {n_arq} consultas em saida/static; supressão conferida em {n_conf} arquivos: "
          f"{'OK' if not erros else 'FALHOU'}")
    if erros:
        raise SystemExit("Há contagens pequenas publicadas: " + ", ".join(erros[:5]))


def principal():
    """No GitHub Actions (CI=true) os registros de execução são públicos: um erro inesperado mostra só o tipo,
    nunca a mensagem, que poderia conter um valor da planilha."""
    if os.environ.get("CI", "").lower() != "true":
        return main()
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:  # noqa: BLE001
        print(f"Falha no pipeline: {type(e).__name__} (detalhes omitidos nos registros públicos; "
              "rode localmente para ver a mensagem). Nada foi publicado.", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    principal()
