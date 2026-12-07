# Confeitaria ERP

Sistema de gestão (ERP simplificado) para uma confeitaria, desenvolvido para o projeto prático da disciplina
**Sistemas de Informação e Tecnologias** (UFAPE, Bacharelado em Ciência da Computação, 2026.2).

- **Aluno:** [preencher o nome]
- **Aplicação publicada:** https://erp-confeitaria.streamlit.app *(acesso restrito por e-mail; o e-mail do professor precisa estar na lista de acesso)*

O sistema cobre a camada operacional (1ª VA): cadastros, compras, produção, vendas, estoque e financeiro, todos
integrados e gravando em um banco PostgreSQL, com um painel gerencial inicial.

## Tecnologias

| Item | Tecnologia |
|---|---|
| Linguagem e interface | Python 3 + Streamlit |
| Banco de dados | **PostgreSQL** (hospedado no Supabase) |
| Acesso ao banco | SQLAlchemy + psycopg2 (SQL puro, com transações) |
| Autenticação | Login com conta Google (OIDC nativo do Streamlit) + lista de e-mails autorizados |
| Gráficos | Plotly |
| Publicação | Streamlit Community Cloud (código no GitHub) |

## Estrutura do projeto

```
app.py                  ponto de entrada: login, menu e navegação
paginas/                interface (uma tela por módulo)
services/               regras de negócio e consultas (uma camada por módulo)
db/
  conexao.py            conexão com o PostgreSQL e utilitários de consulta
  schema.sql            criação COMPLETA do banco (tabelas, restrições, views)
  migracao_001_*.sql    histórico: coluna status em producoes
  migracao_002_*.sql    histórico: motivo e perda no estoque
scripts/gerar_dados.py  gera um ano de operação usando os próprios serviços do sistema
assets/, static/        logos e fontes (licenças incluídas em static/fonts)
.streamlit/
  config.toml           tema visual
  secrets.toml.example  modelo de configuração (SEM credenciais)
requirements.txt        dependências
```

Separação de responsabilidades: **paginas/** só desenha a interface; **services/** concentra as regras de negócio e
as transações; **db/** cuida da conexão. Nenhuma tela executa SQL diretamente.

## Como executar

### 1. Ambiente Python
```bash
python -m venv .venv
source .venv/bin/activate        # Windows (Git Bash): source .venv/Scripts/activate
pip install -r requirements.txt
```

### 2. Banco de dados PostgreSQL (versão 15 ou superior)
Crie um banco (por exemplo, um projeto gratuito no Supabase) e execute **uma vez** o arquivo `db/schema.sql`
(no SQL Editor do Supabase, ou com `psql -f db/schema.sql`). Ele cria as 15 tabelas, as 2 views de estoque e todas as
restrições. Os arquivos `migracao_001` e `migracao_002` já estão incorporados ao `schema.sql`; ficam no repositório
apenas como histórico da evolução do banco (só devem ser executados em um banco criado com uma versão anterior).

### 3. Configuração (credenciais ficam fora do código)
Copie `.streamlit/secrets.toml.example` para `.streamlit/secrets.toml` e preencha:
- `[db] url`: string de conexão PostgreSQL (no Supabase use o **Session pooler**), no formato `postgresql+psycopg2://...`;
- `[auth]`: credenciais OAuth do Google (Google Cloud > Credenciais > ID do cliente OAuth > Aplicativo da Web) e o
  `redirect_uri` `http://localhost:8501/oauth2callback` cadastrado como URI autorizado;
- `[acesso] emails`: e-mails que podem usar o sistema.

### 4. Executar
```bash
python -m streamlit run app.py
```
Abra http://localhost:8501 e entre com uma conta Google autorizada.

### 5. (Opcional) Povoar o banco com dados de um ano
```bash
python scripts/gerar_dados.py --simular     # apenas planeja e mostra o resumo, sem gravar
python scripts/gerar_dados.py               # grava (pede confirmação; ~30 min em banco remoto)
```
O script **não insere nada direto nas tabelas**: ele chama as mesmas funções das telas (compras, produção, vendas,
perdas, pagamentos), então todas as regras de negócio são aplicadas. Os registros ficam com o usuário
`carga.dados@sistema` e datas retroativas (dez/2025 em diante), e o `log_operacoes` guarda o momento real de cada
lançamento. Pode ser interrompido e retomado (dias concluídos são pulados). Gera cerca de 820 vendas, 230 compras,
420 produções, perdas, pagamentos e recebimentos, com sazonalidade (Natal, Páscoa, Dia das Mães, São João etc.).

## Módulos e integração

| Módulo | O que faz | Integrações (executadas numa única transação) |
|---|---|---|
| Cadastros | CRUD de insumos, produtos (com receita), fornecedores e clientes, com fichas detalhadas | base de todos os módulos |
| Compras | Compra com vários itens | gera **entrada no estoque** de insumos e **conta a pagar** |
| Produção | Transforma insumos em produto acabado pela receita | **baixa insumos**, **dá entrada** no produto acabado e calcula o **custo do lote** |
| Vendas | Venda com vários itens, desconto, comprovante | **baixa produto acabado** e gera **conta a receber** (paga na hora ou fiado) |
| Estoque | Saldos, histórico de movimentações, inventário e perdas com motivo | recebe movimentações de compras, produção e vendas |
| Financeiro | Contas a pagar/receber, baixas, fluxo de caixa, previsão e resumo | consolida compras e vendas |
| Painel geral | Indicadores, gráficos e alertas (estoque, margem, contas vencidas) | lê dados de todos os módulos |

## Principais regras de negócio

- **Estoque nunca é editado**: o saldo é a soma das movimentações (views `v_estoque_insumos` e `v_estoque_produtos`).
- Só produz se houver saldo de todos os insumos; só vende se houver produto em estoque. As linhas envolvidas são
  travadas (`SELECT ... FOR UPDATE`) para evitar duas operações gastarem o mesmo saldo.
- Venda **fiado** exige cliente cadastrado e vencimento; formas à vista geram conta já paga.
- **Cancelamentos não apagam nada**: mudam o status e geram movimentação inversa. Não se cancela compra já paga,
  compra cujo insumo já foi consumido, produção cujo lote já foi vendido, nem venda fiado já recebida.
- Não se inativa fornecedor com contas a pagar em aberto, cliente com contas a receber em aberto, nem
  produto/insumo com saldo em estoque. Nomes são únicos em todos os cadastros.
- Datas futuras são recusadas; lançamentos retroativos são permitidos e identificados no log.
- Pagamentos e recebimentos só valem para contas em aberto, com data coerente com a compra/venda.
- Todo lançamento grava o usuário e o momento (`usuario_email`, `created_at`) e há um `log_operacoes` de auditoria.
- Integridade no banco: chaves estrangeiras, `CHECK` (valores positivos, status e formas válidos) e `NOT NULL`.

## Segurança

- Nenhuma credencial é versionada: `.streamlit/secrets.toml` está no `.gitignore` e este ZIP traz apenas o modelo.
- Todas as telas exigem login Google **e** e-mail autorizado (verificado no `app.py` e novamente em cada página,
  inclusive para acesso direto por URL).
- As tabelas têm RLS ativado (`schema.sql`), bloqueando acesso pela API pública do Supabase; o app usa conexão direta
  ao PostgreSQL.

## Créditos

Fontes **Chewy** (Apache 2.0) e **Chicle** (SIL OFL), em `static/fonts` com as respectivas licenças.