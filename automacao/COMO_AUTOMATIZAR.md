# Atualização automática diária dos dados do painel

Os dados do painel ficam num repositório **do nosso grupo**. Todo dia o GitHub Actions desse repositório baixa a
planilha da coordenação, roda o pipeline e publica **só os agregados** no GitHub Pages do próprio repositório.
O site do outro grupo apenas lê os arquivos desse endereço: não precisamos mexer no repositório deles.

```
Google Sheets (coordenação) ──conta de serviço──▶ GitHub Actions do nosso repositório
                                                   baixar_planilha.py → executar.py → saida/static
                                                   └─▶ GitHub Pages: https://<usuario>.github.io/<repositorio>/
Site do outro grupo ──lê catalogo.json, consultas/…──▶ esse endereço
```

## Situação

- Autorizado pelo professor Henrique em 07/12/2026. O link (id) da planilha **não muda** quando ela é recriada,
  e ela é recriada **de hora em hora, no minuto 14**.
- Conta de serviço criada: `painel-leitura@observatorio-caminhos.iam.gserviceaccount.com` (projeto
  `observatorio-caminhos`, conta Google pessoal, sem organização).
- Falta: chave `.json`, compartilhamento da planilha, repositório e segredos (passos abaixo).

## 1. Chave e compartilhamento

1. No Google Cloud, projeto `observatorio-caminhos`: confirmar que a **Google Drive API** está ativada.
2. **Contas de serviço** → clicar em `painel-leitura@…` → aba **Chaves** → **Adicionar chave → Criar nova chave →
   JSON**. Baixa um arquivo `.json`. **Esse arquivo é uma senha**: não mandar a ninguém nem colocar no repositório.
3. Mandar ao professor o e-mail da conta, pedindo que compartilhe a planilha com ele como **Leitor**.

## 2. Criar o repositório do nosso grupo (uma vez)

1. Em <https://github.com/new>, criar um repositório **público**, por exemplo `observatorio-dados`. Ele terá só
   código e agregados (que já são públicos no painel). Marcar "Add a README" para ele não começar vazio.
2. Subir o conteúdo da pasta `observatorio-dados` (o mais simples é o GitHub Desktop; pelo site, **Add file →
   Upload files** e arrastar as pastas). O `.gitignore` já impede que a planilha, os microdados, a pasta `saida/`
   e qualquer `.json` subam. **Conferir no site do GitHub que `dados/bruto/` e `dados/integrado/` não aparecem.**
   Pelo navegador o `.gitignore` não vale: nesse caso, **não arrastar** `dados/bruto/`, `dados/integrado/` nem `saida/`.
3. Criar o agendamento: no repositório, **Add file → Create new file**, digitar como nome
   `.github/workflows/dados.yml` (as barras criam as pastas), colar o conteúdo de `automacao/dados.yml` e clicar
   em **Commit changes**. O arquivo fica em `automacao/` porque pastas que começam com ponto não sobem bem pelo
   navegador; é a cópia dentro de `.github/workflows/` que o GitHub executa.
4. **Settings → Pages → Build and deployment → Source: GitHub Actions**.

## 3. Segredos (depois que o professor compartilhar a planilha)

Em **Settings → Secrets and variables → Actions → New repository secret**:
- `GOOGLE_CREDENTIALS`: abrir o `.json` no bloco de notas, copiar **tudo** (de `{` a `}`) e colar;
- `PLANILHA_ID`: `10cqNRHEbyaCRn5pM_rJ0guqmrTnrGldt2kPltGTf1DM` (o trecho do link entre `/d/` e `/edit`).

Depois de salvar, pode apagar o `.json` do computador (se precisar de outro, é só criar uma chave nova).

## 4. Primeiro teste

**Actions → Atualizar dados do painel → Run workflow**. Quando terminar (verde), abrir no navegador
`https://<usuario>.github.io/<repositorio>/catalogo.json`: deve aparecer um texto começando com `{"versaoDados"`.

## 5. Avisar o outro grupo

Basta mandar o endereço. Da parte deles, é só configuração no repositório deles:
`VITE_DATA_SOURCE=static` e `VITE_STATIC_BASE_URL=https://<usuario>.github.io/<repositorio>` (sem barra no fim).
Como o site lê os arquivos a cada visita, ele passa a mostrar os dados novos sem precisar de outro deploy.

## Como funciona e o que acontece se der errado

- Roda todo dia às 06:31 (Brasília), depois da recriação das 06:14, a cada push na `main` e quando alguém clica em
  "Run workflow". O horário fica na linha `cron` do `dados.yml`.
- Se o download falhar (permissão, chave apagada) ou a planilha vier com outro formato (coluna faltando, quase
  vazia), nada é publicado e continua no ar a última versão. O GitHub manda e-mail avisando da falha.
- Os registros do GitHub Actions são **públicos** num repositório público. Os scripts só imprimem totais; um erro
  inesperado mostra só o tipo do erro. Para investigar, baixar a planilha e rodar no computador:
  `python executar.py --planilha arquivo.xlsx` (o relatório completo sai em `dados/integrado/relatorio_qualidade.md`).
- **Problemas novos nos dados** (cidade não reconhecida, código inválido) não travam nada, mas também não são
  corrigidos sozinhos. De vez em quando, rodar no computador, ler o relatório e, se for o caso, acrescentar uma linha
  em `dados/referencia/correcoes.csv` e subir para o repositório.
- O GitHub desativa agendamentos de repositórios públicos sem nenhum commit há 60 dias. Se acontecer, reativar em Actions.
- Para revogar o acesso: tirar o compartilhamento da planilha com a conta de serviço, ou apagar a chave no Google Cloud.
