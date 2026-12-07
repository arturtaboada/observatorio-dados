"""Baixa a planilha da coordenação (Google Sheets) como .xlsx, usando a conta de serviço ("usuário robô").

    python baixar_planilha.py dados/bruto/planilha.xlsx

Lê duas variáveis de ambiente (no GitHub Actions elas vêm dos segredos do repositório):
  GOOGLE_CREDENTIALS  conteúdo do arquivo .json da chave da conta de serviço
  PLANILHA_ID         id da planilha: o trecho entre /d/ e /edit no link do Google Sheets

A planilha precisa estar compartilhada com o e-mail da conta de serviço, como leitor.
Por segurança, nenhuma mensagem deste script mostra conteúdo da planilha nem a credencial.

Requisitos: pip install google-auth requests
"""
import json
import os
import sys
from pathlib import Path

ESCOPO = "https://www.googleapis.com/auth/drive.readonly"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
URL = "https://www.googleapis.com/drive/v3/files/{id}/export"


def falhar(msg):
    print(f"[download] ERRO: {msg}", file=sys.stderr)
    raise SystemExit(1)


def baixar(destino: Path):
    try:
        from google.auth.transport.requests import AuthorizedSession
        from google.oauth2 import service_account
    except ImportError:
        falhar("instale as dependências: pip install google-auth requests")

    cred_txt = os.environ.get("GOOGLE_CREDENTIALS", "").strip()
    planilha = os.environ.get("PLANILHA_ID", "").strip()
    if not cred_txt or not planilha:
        falhar("defina GOOGLE_CREDENTIALS e PLANILHA_ID")
    try:
        info = json.loads(cred_txt)
        cred = service_account.Credentials.from_service_account_info(info, scopes=[ESCOPO])
    except (ValueError, KeyError):
        falhar("GOOGLE_CREDENTIALS não é uma chave .json válida de conta de serviço")

    sessao = AuthorizedSession(cred)
    try:
        r = sessao.get(URL.format(id=planilha), params={"mimeType": XLSX}, timeout=120)
    except Exception as e:  # noqa: BLE001 - autenticação recusada ou rede fora do ar
        falhar(f"não foi possível autenticar ou conectar ao Google ({type(e).__name__}); confira a chave .json "
               "e se a conta de serviço não foi apagada")
    if r.status_code == 404:
        falhar("planilha não encontrada (confira o PLANILHA_ID e se ela foi compartilhada com "
               f"{info.get('client_email', 'a conta de serviço')})")
    if r.status_code == 403:
        falhar("sem permissão: a planilha precisa ser compartilhada, como leitor, com "
               f"{info.get('client_email', 'a conta de serviço')}; ou a Google Drive API não está ativada no projeto")
    if r.status_code != 200:
        falhar(f"resposta inesperada do Google (HTTP {r.status_code})")
    if not r.content.startswith(b"PK"):   # todo .xlsx é um zip
        falhar("o arquivo recebido não é um .xlsx")

    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(r.content)
    print(f"[download] planilha baixada ({len(r.content) // 1024} KB)")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        falhar("uso: python baixar_planilha.py <arquivo de saída .xlsx>")
    baixar(Path(sys.argv[1]))
