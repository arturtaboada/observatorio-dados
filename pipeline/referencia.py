"""Tabelas de referência: UFs, unidades do projeto, municípios (IBGE), seções CNAE e grandes grupos CBO."""
import csv
import re
import unicodedata
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DADOS = RAIZ / "dados"
SAIDA = RAIZ / "saida"

UFS = {  # nome no Forms -> (sigla, código IBGE)
    "Rondônia": ("RO", "11"), "Acre": ("AC", "12"), "Amazonas": ("AM", "13"), "Roraima": ("RR", "14"),
    "Pará": ("PA", "15"), "Amapá": ("AP", "16"), "Tocantins": ("TO", "17"), "Maranhão": ("MA", "21"),
    "Piauí": ("PI", "22"), "Ceará": ("CE", "23"), "Rio Grande do Norte": ("RN", "24"), "Paraíba": ("PB", "25"),
    "Pernambuco": ("PE", "26"), "Alagoas": ("AL", "27"), "Sergipe": ("SE", "28"), "Bahia": ("BA", "29"),
    "Minas Gerais": ("MG", "31"), "Espírito Santo": ("ES", "32"), "Rio de Janeiro": ("RJ", "33"),
    "São Paulo": ("SP", "35"), "Paraná": ("PR", "41"), "Santa Catarina": ("SC", "42"),
    "Rio Grande do Sul": ("RS", "43"), "Mato Grosso do Sul": ("MS", "50"), "Mato Grosso": ("MT", "51"),
    "Goiás": ("GO", "52"), "Distrito Federal": ("DF", "53"),
}
SIGLA_PARA_NOME = {s: n for n, (s, _) in UFS.items()}

# Unidades. "sigla_forms" é o prefixo da opção em "Universidade Integrante" no Forms.
# Os 16 primeiros ids são os mesmos do site do observatório (cidades do Documento Orientativo).
# origem: "orientativo+forms", "só orientativo" (sem opção no Forms) ou "só forms" (a confirmar com a coordenação).
UNIDADES = [
    # id, sigla_forms, instituição, cidade, UF, município IBGE, [lon, lat], origem
    ("ba-salvador", "UFBA", "Universidade Federal da Bahia", "Salvador", "BA", "2927408", [-38.5144, -12.8745], "orientativo+forms"),
    ("df-brasilia", "UnB", "Universidade de Brasília", "Brasília", "DF", "5300108", [-47.7968, -15.7816], "orientativo+forms"),
    ("mg-belo-horizonte", "UFMG", "Universidade Federal de Minas Gerais", "Belo Horizonte", "MG", "3106200", [-43.9597, -19.9032], "orientativo+forms"),
    ("mg-juiz-de-fora", "UFJF", "Universidade Federal de Juiz de Fora", "Juiz de Fora", "MG", "3136702", [-43.4648, -21.7441], "orientativo+forms"),
    ("mg-uberlandia", "UFU", "Universidade Federal de Uberlândia", "Uberlândia", "MG", "3170206", [-48.3315, -19.0284], "orientativo+forms"),
    ("pb-joao-pessoa", "UFPB", "Universidade Federal da Paraíba", "João Pessoa", "PB", "2507507", [-34.8702, -7.1633], "orientativo+forms"),
    ("rj-rio-de-janeiro", "UFRJ", "Universidade Federal do Rio de Janeiro", "Rio de Janeiro", "RJ", "3304557", [-43.4545, -22.9244], "orientativo+forms"),
    ("rj-volta-redonda", None, "Universidade Federal Fluminense", "Volta Redonda", "RJ", "3306305", [-44.0886, -22.4934], "só orientativo"),
    ("rj-niteroi", "UFF", "Universidade Federal Fluminense", "Niterói", "RJ", "3303302", [-43.0484, -22.9148], "orientativo+forms"),
    ("rs-porto-alegre", "UFRGS", "Universidade Federal do Rio Grande do Sul", "Porto Alegre", "RS", "4314902", [-51.1641, -30.0894], "orientativo+forms"),
    ("sc-florianopolis", "UFSC", "Universidade Federal de Santa Catarina", "Florianópolis", "SC", "4205407", [-48.5107, -27.5824], "orientativo+forms"),
    ("sp-sao-paulo", "CTN Fundacentro", "CTN Fundacentro / UNIFESP", "São Paulo", "SP", "3550308", [-46.6499, -23.6467], "orientativo+forms"),
    ("sp-sao-carlos", "UFSCar", "Universidade Federal de São Carlos", "São Carlos", "SP", "3548906", [-47.8663, -21.9198], "orientativo+forms"),
    ("sp-campinas", None, None, "Campinas", "SP", "3509502", [-47.0453, -22.8822], "só orientativo"),
    ("to-palmas", "UFT", "Universidade Federal do Tocantins", "Palmas", "TO", "1721000", [-48.1541, -10.2198], "orientativo+forms"),
    ("ma-sao-luis", "UFMA", "Universidade Federal do Maranhão", "São Luís", "MA", "2111300", [-44.2808, -2.6311], "orientativo+forms"),
    ("se-aracaju", "UFS", "Universidade Federal de Sergipe", "Aracaju", "SE", "2800308", [-37.07, -10.91], "só forms"),
    ("pe-recife", "UFPE", "Universidade Federal de Pernambuco", "Recife", "PE", "2611606", [-34.88, -8.05], "só forms"),
    ("rn-natal", "UFRN", "Universidade Federal do Rio Grande do Norte", "Natal", "RN", "2408102", [-35.21, -5.79], "só forms"),
    ("sp-sao-paulo-ifsp", "IFSP", "Instituto Federal de São Paulo", "São Paulo", "SP", "3550308", [-46.62, -23.52], "só forms"),
    ("pa-belem", "UFPA", "Universidade Federal do Pará", "Belém", "PA", "1501402", [-48.48, -1.45], "só forms"),
    ("am-manaus", "UFAM", "Universidade Federal do Amazonas", "Manaus", "AM", "1302603", [-60.02, -3.10], "só forms"),
    ("go-catalao", "UFCAT", "Universidade Federal de Catalão", "Catalão", "GO", "5205109", [-47.95, -18.17], "só forms"),
]
COLS_UNIDADE = ["id", "sigla_forms", "instituicao", "cidade", "uf", "municipio_ibge", "coord", "origem"]
UNIDADES = [dict(zip(COLS_UNIDADE, u)) for u in UNIDADES]
UNIDADE_NACIONAL = "nacional"  # opção "abrangência nacional" do Forms: sem ponto no mapa


def unidade_de(universidade_forms: str):
    """Opção de 'Universidade Integrante' -> id da unidade."""
    u = (universidade_forms or "").strip()
    if u.lower().startswith("abrang"):
        return UNIDADE_NACIONAL
    for un in UNIDADES:
        if un["sigla_forms"] and u.startswith(un["sigla_forms"] + " "):
            return un["id"]
    return None


def normalizar(texto) -> str:
    """Maiúsculas, sem acento, espaços colapsados. Usado para casar nomes de pessoas e de cidades."""
    t = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", re.sub(r"[^A-Za-z0-9 ]", " ", t)).strip().upper()


def carregar_municipios():
    """{(código UF, nome normalizado): código IBGE} e {código UF: [(código, nome)]}."""
    por_nome, por_uf = {}, {}
    with open(DADOS / "referencia" / "municipios_ibge.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            por_nome[(r["codigo_uf"], normalizar(r["nome"]))] = r["codigo_ibge"]
            por_uf.setdefault(r["codigo_uf"], []).append((r["codigo_ibge"], r["nome"]))
    return por_nome, por_uf


# Seções da CNAE 2.x por divisão (2 primeiros dígitos). Publicar só neste nível (contrato de dados, item 6).
_SECOES = [
    (1, 3, "A", "Agropecuária"), (5, 9, "B", "Indústrias extrativas"), (10, 33, "C", "Indústrias de transformação"),
    (35, 35, "D", "Eletricidade e gás"), (36, 39, "E", "Água, esgoto e resíduos"), (41, 43, "F", "Construção"),
    (45, 47, "G", "Comércio"), (49, 53, "H", "Transporte, armazenagem e correio"),
    (55, 56, "I", "Alojamento e alimentação"), (58, 63, "J", "Informação e comunicação"),
    (64, 66, "K", "Atividades financeiras e seguros"), (68, 68, "L", "Atividades imobiliárias"),
    (69, 75, "M", "Atividades profissionais e técnicas"), (77, 82, "N", "Atividades administrativas e serviços complementares"),
    (84, 84, "O", "Administração pública"), (85, 85, "P", "Educação"), (86, 88, "Q", "Saúde e serviços sociais"),
    (90, 93, "R", "Artes, cultura e esporte"), (94, 96, "S", "Outras atividades de serviços"),
    (97, 97, "T", "Serviços domésticos"), (99, 99, "U", "Organismos internacionais"),
]
SECAO_CNAE = {s: rot for _, _, s, rot in _SECOES}
GRUPO_CBO = {
    "0": "Forças armadas, policiais e bombeiros militares", "1": "Dirigentes e gerentes",
    "2": "Profissionais das ciências e das artes", "3": "Técnicos de nível médio",
    "4": "Trabalhadores de serviços administrativos", "5": "Trabalhadores dos serviços e vendedores do comércio",
    "6": "Trabalhadores agropecuários, florestais e da pesca", "7": "Trabalhadores da produção de bens e serviços industriais",
    "8": "Trabalhadores da produção de bens e serviços industriais", "9": "Trabalhadores de reparação e manutenção",
}
_RE_CNAE = re.compile(r"^\s*(\d{4})-(\d)/(\d{2})\b")
_RE_CNAE_FROUXO = re.compile(r"(\d{4})\D?(\d)\D?(\d{2})")
_RE_CBO = re.compile(r"^\s*(\d{4})-(\d{2})\b")
_RE_CBO_FROUXO = re.compile(r"(\d{4})\D?(\d{2})")


def _secao(divisao: int):
    for a, b, s, _ in _SECOES:
        if a <= divisao <= b:
            return s
    return None


def ler_cnae(valor):
    """-> (código 'NNNN-N/NN' ou None, seção ou None, situação: 'padrao' | 'recuperado' | 'invalido')."""
    v = str(valor or "")
    m, sit = _RE_CNAE.match(v), "padrao"
    if not m:
        m, sit = _RE_CNAE_FROUXO.search(v), "recuperado"
    if not m:
        return None, None, "invalido"
    sec = _secao(int(m.group(1)[:2]))
    if sec is None:
        return None, None, "invalido"
    return f"{m.group(1)}-{m.group(2)}/{m.group(3)}", sec, sit


def ler_cbo(valor):
    """-> (código 'NNNN-NN' ou None, grande grupo ou None, situação)."""
    v = str(valor or "")
    m, sit = _RE_CBO.match(v), "padrao"
    if not m:
        m, sit = _RE_CBO_FROUXO.search(v), "recuperado"
    if not m:
        return None, None, "invalido"
    return f"{m.group(1)}-{m.group(2)}", m.group(1)[0], sit
