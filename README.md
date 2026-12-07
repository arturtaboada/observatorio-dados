# Observatório Caminhos do Trabalho — dados (etapas 1 a 3 e ponte para a 4)

Pipeline que leva a planilha de respostas do Google Forms do Caminhos do Trabalho Brasil até os
arquivos agregados que o site do observatório consome. Os dados reais chegaram em 12/2026 (ver
"Dados reais"); a base sintética usada antes deles foi removida.

```
python executar.py --planilha dados/bruto/caminhos_dados_anonimizados.xlsx   # Python 3.10+, pandas e openpyxl
```

| Etapa do projeto | O que existe aqui |
|---|---|
| 1. Levantamento | `pipeline/fichas.py` (as 163 variáveis do Forms) |
| 2. Coleta e tratamento | `pipeline/tratar.py`: duplicados, datas, domínios, CNAE/CBO, cidade → código IBGE, pseudônimo, remoção de identificadores e texto livre |
| 3. Integração | `pipeline/integrar.py`: cinco fichas → uma linha por pessoa, dimensões derivadas, indicadores |
| 4. Análise (ponte) | `pipeline/agregar.py`: supressão de células pequenas e publicação em `saida/static/` no contrato do site; tabelas em `saida/tabelas/` |
| 5. Validação | `saida/relatorio_qualidade.md` a cada carga; lista de perguntas para a coordenação abaixo |

## Pastas

- `dados/bruto/` planilha de respostas (dados pessoais). Fora do Git.
- `dados/tratado/registros.csv` um registro por linha, pseudonimizado. Fora do Git.
- `dados/integrado/pessoas.csv` uma pessoa por linha (microdado). Fora do Git.
- `dados/segredo/sal.txt` segredo do pseudônimo, criado só se a exportação do Forms for processada (`--bruto`). Fora do Git.
- `dados/referencia/municipios_ibge.csv` 5.570 municípios (IBGE, extraídos das malhas do site).
- `saida/` só agregados com supressão: é o que pode ser compartilhado.

## Atualização automática diária

`baixar_planilha.py` baixa a planilha da coordenação com uma conta de serviço do Google, e
`automacao/dados.yml` (que vai em `.github/workflows/dados.yml` no repositório) roda todo dia no GitHub Actions deste repositório: baixa, roda o pipeline e publica
só `saida/static` no GitHub Pages do repositório. O site do outro grupo lê os dados desse endereço
(`VITE_DATA_SOURCE=static` e `VITE_STATIC_BASE_URL=https://<usuario>.github.io/<repositorio>`).
Passo a passo em `automacao/COMO_AUTOMATIZAR.md`. Se a planilha vier com formato diferente, nada é publicado e
continua no ar a versão anterior.

## Como ligar no site

O site lê os arquivos direto do GitHub Pages deste repositório: na configuração do site,
`VITE_DATA_SOURCE=static` e `VITE_STATIC_BASE_URL=https://<usuario>.github.io/<repositorio>`. O catálogo publicado
já traz os rótulos; a interface não precisa mudar. (Alternativa manual: copiar `saida/static/` para `public/data/`
do site e usar `VITE_STATIC_BASE_URL=/<repositório do site>/data`.)

Os arquivos de `consultas/` usam o nome **decodificado** (`i=atendimentos;ano=2025;g=uf.json`), porque o
servidor decodifica a URL que o site monta com `encodeURIComponent`. Conferido com o `StaticFileAdapter`,
os schemas e o `PrivacyGuard` do próprio site. Por padrão são publicados os recortes essenciais
(filtros de tipo e vínculo só no nível Brasil e um de cada vez; UF e unidade só com filtro de ano).
`--completo` publica todas as combinações.

## Dados reais (recebidos em 12/2026)

```
python executar.py --planilha dados/bruto/caminhos_dados_anonimizados.xlsx
```

A planilha recebida **não** é a exportação do Forms prevista abaixo. Ela tem duas abas, já com os nomes
trocados por pseudônimos (`TRAB-…`), e é lida por `pipeline/planilha_real.py`, que faz o tratamento e a
integração numa etapa só. A agregação (`agregar.py`) é a mesma, com outro "perfil" de indicadores e dimensões
(`agregar.perfil_real()`).

| Aba | Uma linha por | Colunas usadas |
|---|---|---|
| `trabalhadores` | trabalhador(a) | sexo, idade, CNAE, CBO, tipo de vínculo, acidente de trabalho identificado, localidade |
| `triagem` | triagem | data, origem do encaminhamento, termo de consentimento, situação de cada etapa, resultado |

O que mudou em relação ao previsto:

- **Pseudônimo pronto.** Não há nome nem CPF; as abas são ligadas pelo `TRAB-…`. Não há sal a guardar.
- **Sem unidade de atendimento.** O recorte por unidade não é publicado (o site mostra "recorte indisponível").
- **Vínculo, sexo e idade existem.** `vinculo` = CLT / servidor público / não informado; `tipoOcorrencia` passa a
  ser "Acidente de trabalho identificado" (sim / não / não informado).
- **Etapas escritas à mão.** Cada célula pode ter "Sim", uma data, "Pendente", "Agendar", "Não", "Encaminhado"
  ou "Dado não reconhecido". `situacao()` traduz: "Sim" ou data = realizado; "Encaminhado" não conta.
- **CAT e relatório como resultado**, não intenção. Não há nexo ocupacional nem CID.
- **Indicadores publicados:** pessoas com atendimento realizado, triagens, sociojurídico, psicológico, avaliação
  médica, CATs elaboradas, relatórios e dossiês, benefícios concedidos.
- **Consentimento:** quem tem "Não" ou "Desistiu" no termo é excluído de tudo antes da agregação.
- **Texto livre fora.** "Demanda", a origem por extenso (que cita nomes de pessoas) e os valores brutos não
  seguem adiante; a origem vira categorias (redes sociais, sindicato, indicação de advogado…), só nas tabelas.
- **Localidade.** Cidade com ou sem UF ("Niterói", "Rio de Janeiro- RJ"), casada com o IBGE; erro pequeno de
  digitação é aceito ("Rio das Ostra"); cidade sem UF que exista em mais de um estado fica com o RJ.
- **Datas.** Data de triagem fora de 2024 até hoje (há "2016" no lugar de "2026") é descartada e listada no relatório.
- **Correções manuais.** `dados/referencia/correcoes.csv` lista trocas de valores com o motivo de cada uma
  (aba; coluna; valor original; valor corrigido; motivo). O pipeline aplica antes de tudo e o relatório mostra
  quantas células cada correção alterou. Para desfazer uma, apague a linha. Hoje são três: Alcântara/RJ →
  São Gonçalo/RJ, triagem de 09/11/2016 → 09/11/2026 e CBO "07210 – Técnico de enfermagem" → 3222-05.

`dados/integrado/relatorio_qualidade.md` (fora do Git) traz as contagens sem supressão e alguns valores brutos
para corrigir na fonte: é para a equipe e não deve ser publicado. `saida/` continua só com agregados.

## Quando chegar a exportação do Forms

```
python executar.py --bruto dados/bruto/respostas.csv --reais
```

O tratamento lê as colunas **por posição** (o Forms repete títulos como "CPF do/da trabalhador(a)").
Se o número de colunas não bater com `pipeline/fichas.py`, o pipeline para e avisa. A ordem das
colunas na exportação real ainda precisa ser conferida.

## Lacunas entre o formulário real e o que o site supunha

O site foi desenhado antes de se conhecer o Forms. Lendo o formulário:

1. **Não há tipo de vínculo** (CLT, servidor, autônomo). Hoje só dá para aproximar.
2. **Não há tipo de ocorrência** (típico, trajeto, doença). Só "alega acidente ou doença?" e as famílias de CID.
3. **Não há município de residência estruturado**: a triagem pede UF e cidade de *trabalho*; o endereço é texto livre.
4. **A triagem não pede CPF**, só nome. O vínculo triagem ↔ demais fichas depende de nome + unidade.
5. **Não há campo que registre o aceite do TCLE**, embora o Documento Orientativo condicione o uso em pesquisa a ele.
6. **Gênero e data de nascimento só existem na ficha sociojurídica**: o perfil não cobre quem parou na triagem.
7. **CAT, dossiê, relatório e benefício aparecem como intenção** ("Será emitida CAT?"). A efetivação está nas planilhas locais.
8. **"Universidade Integrante" tem 22 opções**, não as 16 cidades do Documento Orientativo; UFF não separa Niterói de Volta Redonda e não há opção para Campinas.
9. **CNAE e CBO aceitam "Outros" em texto livre**; o pipeline recupera o código quando consegue.

O pipeline já funciona com essas limitações e as declara no catálogo publicado.
