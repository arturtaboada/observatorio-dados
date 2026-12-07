"""Especificação das fichas de atendimento do Caminhos do Trabalho Brasil.

Transcrita do Google Forms "CAMINHOS DO TRABALHO BRASIL - Registros" (lido em 16/11/2026).
É a fonte única para: (1) o dicionário de dados, (2) o gerador sintético e (3) o
mapeamento coluna -> variável no tratamento.

Um registro do Forms = cabeçalho (C) + UMA das cinco fichas, escolhida em "Tipo de Registro":
T = Triagem, A = Agendamento, S = Atendimento sociojurídico,
R = Levantamento de riscos e elementos subclínicos, M = Avaliação do adoecimento e atendimento médico.

Classes de sensibilidade (para a regra de anonimização):
  ID      identificador direto da pessoa atendida (nunca sai da base bruta)
  EQUIPE  identifica integrante da equipe (não publicar)
  QI      quase-identificador (só em faixas / grupos amplos)
  SENS    dado pessoal sensível (LGPD, art. 5º, II): saúde, raça
  LIVRE   texto livre (pode conter qualquer coisa; nunca publicar)
  FIN     dado financeiro
  ANALIT  variável analítica comum (publicável agregada, com supressão)
  OP      operacional
"""

NS = "Não sabe ou não quer responder"

DOMINIOS = {
    "SN": ["Sim", "Não"],
    "SNN": ["Sim", "Não", NS],
    "SNQ": ["Sim", "Não", "Não quer responder"],
    "NIVEL": ["intenso", "moderado", "fraco", NS],
    "FREQ": ["frequentemente", "às vezes", "raramente", "nunca", NS],
    "UNIV": [
        "UFBA - Universidade Federal da Bahia", "UFPB - Universidade Federal da Paraíba",
        "UFT - Universidade Federal do Tocantins", "UnB - Universidade de Brasília",
        "UFJF - Universidade Federal de Juiz de Fora", "UFMG - Universidade Federal de Minas Gerais",
        "UFU - Universidade Federal de Uberlândia", "UFF - Universidade Federal Fluminense",
        "UFRJ - Universidade Federal do Rio de Janeiro",
        "CTN Fundacentro - UNIFESP - Universidade Federal de São Paulo",
        "UFSCar - Universidade Federal de São Carlos", "UFSC - Universidade Federal de Santa Catarina",
        "UFRGS - Universidade Federal do Rio Grande do Sul", "UFMA - Universidade Federal do Maranhão",
        "UFS - Universidade Federal de Sergipe", "UFPE - Universidade Federal de Pernambuco",
        "UFRN - Universidade Federal do Rio Grande do Norte", "IFSP - Instituto Federal de São Paulo",
        "abrangência nacional", "UFPA - Universidade Federal do Pará",
        "UFAM - Universidade Federal do Amazonas", "UFCAT - Universidade Federal de Catalão",
    ],
    "BOLS": ["Graduação", "Pós-Graduação", "Professor, técnico ou coordenador"],
    "CANAL": [
        "Reportagem de TV ou rádio", "Internet ou redes sociais", "Sindicato ou associação de classe",
        "Indicação de outro(a) trabalhador(a)", "trabalhador oriundo do fluxo interno do Hospital (Ebserh)",
        "Indicação de médico, psicólogo ou outro profissional de saúde",
        "Indicação do CEREST, CAPS ou qualquer órgão do SUS", "Indicação de amigo ou familiar",
        "indicação de advogado",
        "Busca atividade por integrante do projeto (divulgação, contato, panfletagem, ligação por prof, bolsistas, etc.)",
        "encaminhado pelo MPT ou fiscalização do MTE", "outros",
    ],
    "CNAE": [
        "1012-1/01 Abate de aves", "8411-6/00 Administração pública em geral",
        "8610-1/01 Atividades de atendimento hospitalar, exceto pronto-socorro e unidades para atendimento a urgências",
        "8610-1/02 Atividades de atendimento em pronto-socorro e unidades hospitalares para atendimento a urgências",
        "8220-2/00 Atividades de teleatendimento", "8011-1/01 Atividades de vigilância e segurança privada",
        "6422-1/00 Bancos múltiplos, com carteira comercial", "6421-2/00 Bancos comerciais",
        "4711-3/01 Comércio varejista de mercadorias em geral, com predominância de produtos alimentícios - hipermercados",
        "4711-3/02 Comércio varejista de mercadorias em geral, com predominância de produtos alimentícios - supermercados",
        "4120-4/00 Construção de edifícios", "8511-2/00 Educação infantil", "8532-5/00 Educação superior",
        "8520-1/00 Ensino médio", "0724-3/01  Extração de minério de metais preciosos",
        "2920-4/01 Fabricação de caminhões e ônibus", "1011-2/01 Frigorífico - abate de bovinos",
        "5510-8/01 Hotéis", "5611-2/03 Lanchonetes, casas de chá, de sucos e similares",
        "8121-4/00 Limpeza em prédios e em domicílios", "5611-2/01 Restaurantes e similares",
        "9700-5/00 Serviços domésticos", "5320-2/02 Serviços de entrega rápida",
        "4930-2/01 Transporte rodoviário de carga, exceto produtos perigosos e mudanças, municipal",
        "4921-3/01 Transporte rodoviário coletivo de passageiros, com itinerário fixo, municipal",
    ],
    "CBO": [
        "2521-05 - Administrador", "7170-20 - Ajudante de obras", "7842-05 - Alimentador de linha de produção",
        "4110-10 - Assistente Administrativo", "5133-15 - Camareira",
        "5121-05 - Empregado doméstico nos serviços gerais", "4132-25 - Escriturário de banco",
        "5143-20 - Faxineiro", "1417-05 - Gerente de produtos bancários", "1417-10 - Gerente de agência",
        "1421-05 - Gerente Geral", "2532-15 - Gerente de contas - Pessoa física e Jurídica",
        "5191-10 - Motociclistas e ciclistas de entregas rápidas", "7825-10 - Motorista de caminhão",
        "7823-05 - Motorista de Carro de Passeio", "7824-10 - Motorista de ônibus urbano",
        "6410-15 - Operador de Máquinas", "4223-10 - Operador de Telemarketing Ativo e Receptivo",
        "7152-10 - Pedreiro", "4101-05 - Supervisor administrativo", "3222-05 - Técnico de enfermagem",
        "6210-05 - Trabalhador agropecuário em geral", "5211-10 – Vendedor de Comércio Varejista",
        "5173-30 - Vigilante", "2524-05 - Analista de Recursos Humanos",
    ],
    "TIPOREG": [
        "Triagem – começar com leitura do Termo de Consentimento", "Agendamento", "Atendimento Sociojurídico",
        "Levantamento de Riscos e elementos subclínicos", "Avaliação do adoecimento e atendimento médico",
    ],
    "UF": [
        NS, "Acre", "Alagoas", "Amapá", "Amazonas", "Bahia", "Ceará", "Distrito Federal", "Espírito Santo",
        "Goiás", "Maranhão", "Mato Grosso", "Mato Grosso do Sul", "Minas Gerais", "Pará", "Paraíba", "Paraná",
        "Pernambuco", "Piauí", "Rio de Janeiro", "Rio Grande do Norte", "Rio Grande do Sul", "Rondônia",
        "Roraima", "Santa Catarina", "São Paulo", "Sergipe", "Tocantins",
    ],
    "DIREITOS": [
        "não reconhecimento do nexo entre doença/acidente e ocupação",
        "benefício previdenciário concedido com erro (exemplo: doença comum ao invés de B91)",
        "empresa não está afastando trabalhador para obter benefício previdenciário",
        "carteira não assinada pelo empregador", "prática de assédio moral pelo empregador / empresa", "Outros",
        "NENHUM direito reclamado",
        "direitos financeiros (exemplo: não pagamento de salário, demanda por indenização, etc.)",
    ],
    "TEMPO": ["menos de 3 meses", "de 3 a 6 meses", "de 7 a 12 meses", "de 13 a 24 meses", "de 25 a 36 meses",
              "mais de 3 anos"],
    "PROVAS": [
        "Fotos", "ATESTADO médico (documento que indica período para afastamento do trabalho)", "Prints de telas",
        "Boletim de ocorrência", "RELATÓRIO médico ou de outro profissional da saúde (documento que detalha o agravo)",
        "EXAME MÉDICO complementar (exemplos, ressonância, raio-x, etc)",
        "NENHUMA PROVA DISPONÍVEL (AO MENOS INICIALMENTE)",
    ],
    "ENC": ["Atendimento sociojurídico", "Levantamento de riscos e elementos subclínicos",
            "Análise do adoecimento e atendimento médico", "Todos"],
    "GENERO": ["Masculino", "Feminino", "Não declarado", "Não quer responder"],
    "RACA": ["Preta", "Parda", "Branca", "Indígena", "Amarela", "Ignorada", NS],
    "ESCOL": [
        "Sem instrução e menos de um ano de estudo", "Fundamental incompleto ou equivalente",
        "Fundamental completo ou equivalente", "Médio incompleto ou equivalente", "Médio completo ou equivalente",
        "Superior incompleto ou equivalente", "Superior completo", NS,
    ],
    "ECIVIL": ["Solteira(o)", "Casada(o) (em união estável é equivalente)", "Viúva(o)", "Divorciada(o)", NS],
    "NFILHOS": ["1", "2", "3", "4", "5", "mais de 5", "Não quer responder"],
    "SITOC": ["trabalhando", "dispensada(o)", "em benefício", "no limbo (afastadada(o) mas sem benefício)", NS],
    "BENEF": [NS, "B91 - Auxílio Doenca por Acidente do Trabalho", "B31 - Auxílio doença Previdenciário"],
    "PRET": ["Sim", "Talvez", "Não", NS],
    "HORAS": ["1 hora", "2 horas", "3 horas", "4 horas", "5 horas", "6  horas", "7 horas", "8 horas", "9 horas",
              "10 horas", "11 horas", "12 horas", "mais de 12 horas", NS],
    "DIAS": ["1 dia", "2 dias", "3 dias", "4 dias", "5 dias", "6 dias", "7 dias", NS],
    "DIASEM": ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo", NS],
    "INTERV": ["menos de 20 minutos", "20 minutos", "30 minutos", "40 minutos", "50 minutos", "1 hora ou mais", NS],
    "RITMO": ["acelerado", "normal", "lento", NS],
    "QUIM": ["Ácidos", "Materiais pesados", "Solventes", NS],
    "QFORMA": ["vapor", "gases", "poeira", NS],
    "POSICAO": ["sentado", "em pé", "andando", "alternando", NS],
    "PFREQ": ["todos os dias", "frequentemente", "esporadicamente", NS],
    "NPAUSAS": ["1", "2", "3", "4", "5", "6", "7", "8", "mais de 8", NS],
    "EPIFREQ": ["sempre", "às vezes", "nunca", NS],
    "EPITIPO": ["individual", "coletivo", NS],
    "PENOSO": ["Sim", "Não", "À vezes", NS],
    "CIDFAM": [
        "A00 - B99: Algumas doenças infecciosas e parasitárias", "C00 - D48: Neoplasias (tumores)",
        "D50 - D89: Doenças do sangue e dos órgãos hematopoéticos e alguns transtornos imunitários",
        "E00 - E90: Doenças endócrinas, nutricionais e metabólicas", "F00 - F99: Transtornos mentais e comportamentais",
        "G00 - G99: Doenças do sistema nervoso", "H00-H59: Doenças do olho e anexos",
        "H60 - H95: Doenças do ouvido e da apófise mastóide", "I00 - I99: Doenças do aparelho circulatório",
        "J00 - J99: Doenças do sistema respiratório", "K00 - K93: Doenças do aparelho digestivo",
        "L00 - L99: Doenças da pele e do tecido subcutâneo",
        "M00 - M99: Doenças do sistema osteomuscular e do tecido conjuntivo",
        "N00 - N99: Doenças do aparelho geniturinário", "O00 - O99: Gravidez, parto e puerpério",
        "P00 - P96: Algumas afecções originadas no período perinatal",
        "Q00 - Q99: Malformações congênitas, deformidades e anomalias cromossômicas",
        "R00 - R99: Sintomas, sinais e achados anormais de exames clínicos e de laboratório, não classificados em outra parte",
        "S00 - T98: Lesões, envenenamento e algumas outras consequências de causas externas",
        "V01 - Y98: Causas externas de morbidade e de mortalidade",
        "Z00 - Z99: Fatores que influenciam o estado de saúde e o contato com os serviços de saúde",
        "U00 - U99: Códigos para propósitos especiais",
    ],
    "N8": ["1", "2", "3", "4", "5", "6", "7", "8 ou mais"],
    "NEXO": ["Sim", "Não", "Talvez"],
    "CAT": [
        "Sim", "Não, pois não foi possível constatar o nexo do agravo com o trabalho",
        "Não, porque não cabe CAT para a ocupação do trabalhador (autônomo de verdade, servidor público com estatuto próprio, etc.)",
        "Não, porque trabalhador JÀ TEM CAT emitida para o mesmo acidente/doença e não é caso de reabertura", "Talvez",
    ],
    "BENSOL": [
        "Sim, benefício inicial.", "Sim, transformação de benefício.", "Sim, prorrogação de benefício",
        "Sim, aposentadoria", "Já existe pedido de benefício em curso, seja no INSS, seja na Justiça", "Não.",
        "Talvez (será analisado pela equipe e ou pelo trabalhador)",
    ],
    "DOCS": ["Relatório médico ocupacional", "Comunicação de Acidente de Trabalho (CAT)",
             "Atestado de comparecimento", "Atestado médico", "Dossiê"],
}

AGENTES = [("ruido", "RUÍDO"), ("vibracao", "VIBRAÇÃO"), ("frio", "FRIO"), ("calor", "CALOR"), ("umidade", "UMIDADE"),
           ("radiacao", "RADIAÇÃO"), ("pressao", "PRESSÃO"), ("poeira", "POEIRA"), ("odor", "ODOR"),
           ("risco_biologico", "RISCO BIOLÓGICO"), ("eletricidade", "ELETRICIDADE")]
PSICOSSOCIAIS = [
    ("repete_tarefas", "Tem/tinha que repetir muitas vezes as mesmas tarefas"),
    ("escolhe_como", "Pode/podia escolher COMO fazer o trabalho"),
    ("escolhe_o_que", "Pode/podia escolher O QUE fazer no trabalho"),
    ("rapidez", "Tem/tinha que fazer suas tarefas de trabalho com muita rapidez"),
    ("intensidade", "Tem/tinha que trabalhar intensamente (isto é produzir muito em pouco tempo)"),
    ("exige_demais", "Seu trabalho exige/exigia demais de você"),
    ("tempo_suficiente", "Tem/tinha tempo suficiente para cumprir todas as tarefas de seu trabalho"),
]
SINTOMAS = [
    ("dor_cabeca", "Tem/tinha dores de cabeça frequentes ?"), ("falta_apetite", "Tem/tinha falta de apetite ?"),
    ("dorme_mal", "Dorme/dormia mal?"), ("assusta_facil", "Assusta-se/assustava-se com facilidade?"),
    ("tremores_mao", "Tem/tinha tremores na mão?"),
    ("nervoso_tenso", "Sente-se/sentia-se nervoso(a), tenso(a), ou preocupado(a) ?"),
    ("ma_digestao", "Tem/tinha má digestão?"), ("dificuldade_pensar", "Tem/tinha dificuldade de pensar com clareza ?"),
    ("triste", "Tem se sentido triste ultimamente?"), ("chora_mais", "Tem chorado mais que de costume ?"),
]

# ficha | variável | tipo | obrigatória | classe | domínio | pergunta (texto do Forms)
_SPEC = """
C|data_registro|data|1|OP||Data do registro
C|responsavel_registro|texto|1|EQUIPE||Responsável pelo registro (NOME COMPLETO)
C|universidade|lista|1|OP|UNIV|Universidade Integrante
C|nivel_bolsista|escolha|1|OP|BOLS|Bolsista de Graduação ou Pós-Graduação
C|curso_bolsista|texto|1|OP||Curso (ex. Direito, Economia, Enfermagem, Medicina, Serviços Social, etc.)
C|canal_chegada|escolha|1|ANALIT|CANAL|Como o Projeto chegou ao/à trabalhador(a)?
C|cnae|escolha+outros|1|QI|CNAE|Atividade econômica da empresa para a qual trabalha (ou trabalhou) - CNAE
C|cbo|escolha+outros|1|QI|CBO|Função do/da trabalhador(a) - CBO - Código Brasileiro de Ocupação
C|tipo_registro|lista|1|OP|TIPOREG|Tipo de Registro
T|t_nome|texto|1|ID||Nome do/da trabalhador(a)
T|uf_trabalho|lista|1|QI|UF|Unidade da Federação em que trabalha (ou trabalhava)
T|cidade_trabalho|texto|1|QI||Cidade em que trabalha (ou trabalhava)
T|alega_agravo|escolha|1|SENS|SN|Alega ter sofrido acidente ou doença relacionada ao trabalho?
T|ha_direito_reclamado|escolha|1|ANALIT|SN|Há direito reclamado?
T|direitos_reclamados|multi|0|ANALIT|DIREITOS|qual ou quais direito(s) a pessoa está reclamando ?
T|tempo_servico|escolha|1|ANALIT|TEMPO|Tempo de serviço – está (ou esteve) por quanto tempo nesse trabalho?
T|descricao_fatos|paragrafo|1|LIVRE||Descrição preliminar do(s) fato(s) que dão base às demandas
T|tem_provas|escolha|1|ANALIT|SN|Tem disponibilidade de provas?
T|provas|multi|0|ANALIT|PROVAS|Quais provas?
T|apoio_possivel|escolha|1|ANALIT|SN|É possível que o projeto auxilie essa pessoa na busca por seu direito? (significa se será atendido ou não)
T|encaminhamento|multi|0|OP|ENC|Encaminhamento (agendamento)
T|motivo_inviabilidade|paragrafo|0|LIVRE||Por que não?
A|a_nome|texto|1|ID||Nome completo do/da trabalhador(a)
A|a_cpf|texto|1|ID||CPF do/da trabalhador(a)
A|telefone|texto|1|ID||Telefone de contato do/da trabalhador(a)
A|ag_sociojuridico|escolha|1|OP|SN|Atendimento sociojurídico?
A|ag_sociojuridico_data|data|0|OP||Data e horário aproximado do atendimento sociojurídico
A|ag_riscos|escolha|0|OP|SN|Levantamento de riscos e elementos subclínicos?
A|ag_riscos_data|data|0|OP||Data e horário aproximado do levantamento de riscos e elementos subclínicos
A|ag_medico|escolha|0|OP|SN|Análise do adoecimento e atendimento médico?
A|ag_medico_data|data|0|OP||Data e horário aproximado do análise do adoecimento e atendimento médico
S|s_nome|texto|1|ID||Nome completo do/da trabalhador(a)
S|s_cpf|texto|1|ID||CPF do/da trabalhador(a)
S|data_nascimento|data|1|QI||Data de Nascimento
S|naturalidade|texto|1|QI||Naturalidade (cidade de nascimento)
S|genero|escolha|1|ANALIT|GENERO|Gênero
S|raca|escolha|1|SENS|RACA|Raça
S|escolaridade|escolha|1|ANALIT|ESCOL|Grau de Escolaridade (nível de instrução mais elevado alcançado)
S|estado_civil|escolha|1|ANALIT|ECIVIL|Estado civil
S|tem_filhos|escolha|1|ANALIT|SNQ|Tem filhos?
S|n_filhos|escolha|0|ANALIT|NFILHOS|Quantos?
S|email|texto|0|ID||E-mail
S|endereco_cep|texto|1|ID||Endereço com CEP
S|ctps|texto|1|ID||Nº de Série da CTPS
S|empregador|texto|1|ID||Empregador(a) a que se refere o atendimento
S|cnpj_empregador|texto|1|ID||CNPJ do(a) empregador(a)
S|vinculo_inicio|data|1|QI||Data de INÍCIO do vínculo
S|vinculo_fim|data|0|QI||Data de FIM do vínculo (se aplicável)
S|processo_trabalho|paragrafo|1|LIVRE||Caracterização do processo de trabalho - descrição sucinta das atividades que realiza
S|situacao_ocupacional|escolha|1|ANALIT|SITOC|Situação ocupacional
S|beneficio_obtido|escolha|0|SENS|BENEF|Benefício obtido
S|tem_processo|escolha|1|ANALIT|SNQ|Tem processo judicial contra empresa?
S|numero_processo|texto|0|ID||Se sim, qual o nº do processo judicial?
S|pretende_processo|escolha|1|ANALIT|PRET|Pretende mover processo judicial contra empresa?
S|direitos_demandados|paragrafo|0|LIVRE||Qual(is) o(s) direito(s) demandado(s)?
S|remuneracao_base|texto|1|FIN||Remuneração base na ocasião da entrevista (em R$)
S|tem_remun_extra|escolha|1|FIN|SNN|Há remunerações ou benefícios além do salário?
S|remun_extra_formas|texto|0|FIN||Se sim, de qual(is) forma(s)?
S|remun_extra_valor|texto|0|FIN||Se em dinheiro, quanto normalmente (em R$)?
S|exame_admissional|escolha|1|ANALIT|SNN|Fez exame admissional?
S|apto_admissional|escolha|0|SENS|SN|Se sim, foi atestada a aptidão para o trabalho?
S|tomadora|texto|1|ID||Caso seja terceirizado, nome da empresa tomadora dos serviços
S|horas_dia|lista|1|ANALIT|HORAS|Quantas horas você normalmente trabalha por dia (jornada diária)?
S|dias_semana|lista|1|ANALIT|DIAS|Quantos dias você normalmente trabalha por semana (jornada semanal)?
S|dias_trabalhados|multi|1|ANALIT|DIASEM|Quais os dias da semana em que trabalha?
S|tem_intervalos|escolha|1|ANALIT|SNN|Você tinha intervalos dentro da jornada?
S|tempo_intervalos|lista|0|ANALIT|INTERV|Se sim, qual a soma de tempo dos intervalos?
S|tem_metas|escolha|1|ANALIT|SNN|Há (ou havia) algum tipo de meta, prazo, “incentivo” para você trabalhar por mais tempo e/ou mais rápido?
S|metas_quais|paragrafo|0|LIVRE||Se sim, quais?
S|metas_consequencia|paragrafo|0|LIVRE||Qual a consequência pelo não cumprimento dessa meta, prazo, “incentivo”?
S|restricao_banheiro|escolha|0|ANALIT|SNN|Você tem restrição para ir ao banheiro?
R|r_nome|texto|1|ID||Nome completo do/da trabalhador(a)
R|r_cpf|texto|1|ID||CPF do/da trabalhador(a)
@AGENTES
R|iluminacao_adequada|escolha|1|ANALIT|SNN|Tem/tinha iluminação adequada?
R|ritmo_trabalho|escolha|1|ANALIT|RITMO|Qual o ritmo do trabalho?
R|exp_quimicos|escolha|1|ANALIT|SNN|Há(Havia) exposição a SUBSTÂNCIAS QUÍMICAS?
R|quimicos_tipos|multi|0|ANALIT|QUIM|Se sim, a que tipos de substâncias químicas a que está(foi) exposta(o)?
R|quimicos_forma|multi|0|ANALIT|QFORMA|Sob que forma acontece(ia) essa exposição?
R|posicao_trabalho|escolha|1|ANALIT|POSICAO|Ergonomia: posição de realização do trabalho
R|carrega_peso|escolha|1|ANALIT|SNN|Carrega peso?
R|peso_frequencia|escolha|0|ANALIT|PFREQ|Com que frequência carrega peso?
R|peso_kg|texto|0|ANALIT||Qual o peso (exato ou estimado em kg)?
R|mov_repetitivos|escolha|1|ANALIT|SNN|Faz movimentos repetitivos?
R|mov_tipo|texto|0|LIVRE||Se sim, qual o tipo de movimento?
R|tem_pausas|escolha|1|ANALIT|SNN|Tem pausas no trabalho?
R|n_pausas|lista|0|ANALIT|NPAUSAS|Quantas pausas?
R|tempo_pausas|texto|0|ANALIT||Qual a soma de tempo dos intervalos?
R|precisa_epi|escolha|1|ANALIT|SNN|Necessita(va) usar equipamentos de proteção?
R|epi_fornecido|escolha|0|ANALIT|SNN|Os equipamentos de proteção são(eram) disponibilizados pela empregadora?
R|epi_frequencia|escolha|0|ANALIT|EPIFREQ|Frequência de uso de equipamentos de proteção
R|epi_tipos|multi|0|ANALIT|EPITIPO|Tipos de equipamentos de segurança a serem utilizados
R|epi_descricao|paragrafo|0|LIVRE||Descrição dos equipamentos individuais e coletivos de segurança
R|trabalho_penoso|escolha|1|SENS|PENOSO|Sente dificuldades no serviço? Seu trabalho é penoso, lhe causa sofrimento?
@PSICOSSOCIAIS
R|assedio|escolha|1|SENS|SNN|Você já sofreu assédio no seu local de trabalho?
R|assedio_como|paragrafo|0|LIVRE||Assédio, se sim, como?
R|discriminacao|escolha|1|SENS|SNN|Você já sofreu alguma discriminação no trabalho ?
R|discriminacao_como|paragrafo|0|LIVRE||Discriminação, se sim, como?
@SINTOMAS
R|usa_medicacao|escolha|1|SENS|SNN|Você está usando alguma medicação?
R|medicacao_qual|texto|0|SENS||Se sim, qual ou de que tipo?
R|encaminhamento_riscos|paragrafo|1|LIVRE||Encaminhamento
M|m_nome|texto|1|ID||Nome completo do/da trabalhador(a)
M|m_cpf|texto|1|ID||CPF do/da trabalhador(a)
M|cid_familias|multi|0|SENS|CIDFAM|Família(s) de CID sinalizadas no relato do/da trabalhador(a)
M|cids_documentados|texto|1|SENS||CIDs indicados na documentação médica apresentada e/ou identificada na avaliação médica realizada no Projeto
M|inicio_sintomas|data|0|SENS||Período de início dos primeiros sintomas
M|ultimo_dia_trabalhado|data|0|QI||Último dia trabalhado (se estiver trabalhando, deixar em branco)
M|apresentou_atestados|escolha|1|SENS|SN|Apresentou atestados médicos?
M|n_atestados|lista|0|SENS|N8|Quantos? (atestados)
M|data_primeiro_atestado|data|0|SENS||Data do 1º atestado médico apresentado
M|afastamento_atestado|escolha|0|SENS|SNN|Houve afastamento por atestado?
M|tempo_afastamento|paragrafo|0|LIVRE||Quanto tempo de afastamento foi solicitado no(s) atestado(s)?
M|apresentou_relatorios|escolha|1|SENS|SN|Apresentou relatórios médicos?
M|n_relatorios|lista|0|SENS|N8|Quantos? (relatórios)
M|apresentou_exames|escolha|1|SENS|SNN|Apresentou exames médicos?
M|exames_quais|paragrafo|0|LIVRE||Quais? (exames)
M|preceptor|texto|1|EQUIPE||Nome do/da professor(a) médico(a) preceptor(a)
M|nexo_ocupacional|escolha|1|SENS|NEXO|Há nexo ocupacional?
M|pendencias|escolha|1|OP|SN|Existe(m) pendência(s) por parte do/da trabalhador(a)?
M|pendencias_quais|paragrafo|0|LIVRE||Que pendência(s)?
M|retorno_necessario|escolha|1|OP|SN|Será necessário retorno do/da trabalhador(a) ao atendimento?
M|cat_sera_emitida|escolha|1|ANALIT|CAT|Será emitida CAT?
M|beneficio_solicitacao|escolha|1|ANALIT|BENSOL|Será solicitado benefício previdenciário inicial ou transformação de benefício já concedido?
M|documentos_providos|multi|1|ANALIT|DOCS|Que documentos serão providos ao/à trabalhador(a) pelo projeto?
M|outros_encaminhamentos|paragrafo|0|LIVRE||Outros encaminhamentos e/ou observações
"""

NOME_FICHA = {"C": "Cabeçalho (todo registro)", "T": "Triagem", "A": "Agendamento", "S": "Atendimento sociojurídico",
              "R": "Levantamento de riscos e elementos subclínicos", "M": "Avaliação do adoecimento e atendimento médico"}
TIPO_REGISTRO_FICHA = dict(zip(DOMINIOS["TIPOREG"], ["T", "A", "S", "R", "M"]))


def _expandir():
    campos = []
    for linha in _SPEC.strip().splitlines():
        if linha == "@AGENTES":
            for v, rot in AGENTES:
                p = f"Risco de exposição a {rot}" if v == "eletricidade" else f"Nível de {rot}"
                campos.append(("R", f"nivel_{v}", "escolha", 1, "ANALIT", "NIVEL", p))
                campos.append(("R", f"fonte_{v}", "texto", 1, "LIVRE", "", f"Qual(is) a(s) fonte(s) de {rot.lower()}?"))
        elif linha == "@PSICOSSOCIAIS":
            campos += [("R", v, "escolha", 1, "ANALIT", "FREQ", p) for v, p in PSICOSSOCIAIS]
        elif linha == "@SINTOMAS":
            campos += [("R", f"sint_{v}", "escolha", 1, "SENS", "SNN", p) for v, p in SINTOMAS]
        else:
            f, v, t, o, c, d, p = linha.split("|", 6)
            campos.append((f, v, t, int(o), c, d, p))
    return [dict(ficha=f, variavel=v, tipo=t, obrigatoria=bool(o), classe=c, dominio=d, pergunta=p)
            for f, v, t, o, c, d, p in campos]


CAMPOS = _expandir()
VARIAVEIS = [c["variavel"] for c in CAMPOS]
# Exportação do Forms para planilha: "Carimbo de data/hora" + uma coluna por pergunta, na ordem do formulário.
COLUNAS_BRUTAS = ["Carimbo de data/hora"] + [c["pergunta"] for c in CAMPOS]

USO = {  # variável -> indicador/dimensão que ela alimenta
    "data_registro": "dimensão ano; tempos entre etapas", "universidade": "dimensão unidade",
    "canal_chegada": "indicador canal de chegada", "cnae": "dimensão setor (seção CNAE)",
    "cbo": "dimensão ocupação (grande grupo CBO)", "tipo_registro": "funil do atendimento",
    "uf_trabalho": "dimensão UF", "cidade_trabalho": "dimensão município",
    "alega_agravo": "tipo de ocorrência (aproximação)", "direitos_reclamados": "direitos reclamados; vínculo (aproximação)",
    "apoio_possivel": "indicador pessoas atendidas", "data_nascimento": "dimensão faixa etária",
    "genero": "dimensão sexo/gênero", "raca": "perfil (raça/cor)", "situacao_ocupacional": "perfil ocupacional",
    "beneficio_obtido": "pedidos B31 -> B91", "cid_familias": "tipo de ocorrência (aproximação); capítulo CID",
    "nexo_ocupacional": "indicador nexo confirmado", "cat_sera_emitida": "indicador CATs indicadas",
    "beneficio_solicitacao": "indicador pedidos de transformação", "documentos_providos": "indicador dossiês e relatórios",
    "t_nome": "vinculação de registros (só na base bruta)", "a_cpf": "vinculação de registros (só na base bruta)",
    "s_cpf": "vinculação de registros (só na base bruta)", "r_cpf": "vinculação de registros (só na base bruta)",
    "m_cpf": "vinculação de registros (só na base bruta)",
}
TRATAMENTO = {"ID": "removido após gerar o pseudônimo", "EQUIPE": "removido", "LIVRE": "removido",
              "QI": "generalizado (faixa, seção, UF/município)", "SENS": "só agregado, com supressão",
              "FIN": "só em faixas, agregado", "ANALIT": "agregado, com supressão", "OP": "uso interno"}


def dicionario():
    """Linhas do dicionário de dados (uma por variável)."""
    out = []
    for i, c in enumerate(CAMPOS, start=1):
        dom = DOMINIOS.get(c["dominio"], [])
        out.append({
            "ordem": i, "ficha": NOME_FICHA[c["ficha"]], "variavel": c["variavel"], "pergunta_no_forms": c["pergunta"],
            "tipo": c["tipo"], "obrigatoria": "sim" if c["obrigatoria"] else "não",
            "n_opcoes": len(dom) or "", "opcoes": " | ".join(dom),
            "classe_sensibilidade": c["classe"], "tratamento_na_base_analitica": TRATAMENTO[c["classe"]],
            "uso_no_observatorio": USO.get(c["variavel"], ""),
        })
    return out
