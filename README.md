# first-harness

Harness minimalista de agente de IA escrito em **Python puro** (sem frameworks pesados), conectado a um modelo local rodando via **Ollama** (`qwen3:4b`) através da API compatível com OpenAI.

Criado para estudar na prática como funciona o loop real de um agente: envio de mensagens e *JSON Schema* das ferramentas, execução controlada pelo harness, retorno de resultados (`role: "tool"`) e raciocínio passo a passo.

---

## Funcionalidades

- **Loop de agente explícito** (`harness.py`): controle de passos máximos (`MAX_PASSOS`), tratamento de erros devolvidos ao modelo para autocorreção e histórico limpo de `tool_calls`.
- **Feedback visual no terminal**: spinner animado com cronômetro (enquanto o modelo pensa e enquanto ferramentas executam) e exibição resumida do raciocínio interno (`reasoning`) do `qwen3:4b`.
- **Ferramentas de arquivos locais** (com mini-sandbox restrito à pasta `arquivos/`):
  - `listar_arquivos()` — lista os arquivos disponíveis na pasta.
  - `ler_arquivo(nome)` — lê o conteúdo de um arquivo.
  - `escrever_arquivo(nome, conteudo)` — cria ou sobrescreve arquivos de resumo.
- **Ferramentas de e-mail (Gmail via IMAP SSL — somente leitura)** (`email_client.py`):
  - `listar_emails(quantidade=5)` — lista os últimos e-mails da caixa de entrada com índices numéricos curtos (`[1]`, `[2]`, ...).
  - `ler_email(indice)` — lê o conteúdo em texto limpo (truncado para caber na janela de contexto) sem alterar o status de leitura (`readonly=True`).

---

## Pré-requisitos

- **Python 3.10+**
- **Ollama** rodando localmente (`http://localhost:11434/v1`) com um modelo compatível com *tool calling*:
  ```bash
  ollama pull qwen3:4b
  ```

---

## Instalação e Configuração

1. Crie e ative o ambiente virtual e instale as dependências:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. Configure as credenciais do Gmail fora do Git:
   ```bash
   cp .env.example .env
   ```
   Edite `.env` preenchendo:
   - `EMAIL_USER`: seu endereço `@gmail.com`
   - `EMAIL_PASS`: uma **Senha de App** de 16 caracteres gerada em `myaccount.google.com/apppasswords` *(requer verificação em duas etapas ativa — nunca use sua senha principal)*.

---

## Como usar

Execute com o pedido padrão (listar e resumir os últimos 5 e-mails):
```bash
python harness.py
```

Ou passe qualquer pedido diretamente pela linha de comando:
```bash
python harness.py "Qual é o orçamento e o prazo do projeto de mobilidade? Salve um resumo em resumo_mobilidade.txt"
```

```bash
python harness.py "Liste meus últimos 5 e-mails, leia os 2 mais importantes, faça um resumo e salve em resumo_emails.txt"
```

---

## Segurança e Arquivos Ignorados

O `.gitignore` impede o versionamento de segredos e saídas pessoais:
- `.env` e `.token_cache.json` (credenciais e tokens)
- `arquivos/resumo_*.txt` (resumos gerados que podem conter informações de e-mails)
- `.venv/` e `__pycache__/`
