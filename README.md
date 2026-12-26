# first-harness

Harness de agente de IA escrito em **Python puro** (sem frameworks pesados), conectado a modelos locais via **Ollama** (`qwen3:4b` e outros) usando a API compatível com OpenAI.

O projeto foi estruturado com **padrões de projeto clássicos** para manter o núcleo pequeno, testável e extensível: você adiciona novas ferramentas, novos perfis de agente, novos provedores de LLM ou novas interfaces (CLI, bot, API web) **sem precisar editar o loop do harness**.

---

## Estrutura do Projeto

```text
first-harness/
├── main.py                 # CLI e composição via Injeção de Dependências
├── core/                   # Núcleo genérico (não conhece Gmail, arquivos nem terminal)
│   ├── harness.py          # AgentConfig + loop principal (AgentHarness)
│   ├── registry.py         # ToolRegistry + decorator @tool (JSON Schema automático)
│   ├── provider.py         # Protocol LLMProvider + OllamaProvider (Adapter/Strategy)
│   └── events.py           # HarnessObserver + TerminalObserver com Spinner (Observer)
├── tools/                  # Plugins de ferramentas (1 arquivo por domínio)
│   ├── arquivos.py         # Manipulação de arquivos locais com mini-sandbox
│   └── gmail.py            # Leitura de e-mails do Gmail via IMAP SSL (readonly)
├── agents/                 # Perfis declarativos de agentes (Configuração > Código)
│   ├── assistente.json     # Agente completo (arquivos + gmail)
│   └── arquivos.json       # Agente focado apenas em documentos locais
├── arquivos/               # Pasta isolada acessível pelo plugin de arquivos
├── .env.example            # Template de variáveis de ambiente (versionado)
├── .gitignore              # Protege .env, tokens, .venv e resumos gerados
└── requirements.txt        # Dependências mínimas (openai, python-dotenv)
```

---

## Arquitetura e Padrões de Projeto

```mermaid
flowchart LR
    CLI["main.py (CLI)"] --> CFG["agents/*.json\n(AgentConfig)"]
    CLI --> REG["core/registry.py\n(ToolRegistry)"]
    CLI --> PROV["core/provider.py\n(OllamaProvider)"]
    CLI --> OBS["core/events.py\n(TerminalObserver)"]

    REG -. "load_plugins()" .-> T1["tools/arquivos.py"]
    REG -. "load_plugins()" .-> T2["tools/gmail.py"]

    CFG --> HARNESS["core/harness.py\n(AgentHarness)"]
    REG --> HARNESS
    PROV --> HARNESS
    OBS --> HARNESS
```

| Padrão | Onde está | Problema que resolve |
| :--- | :--- | :--- |
| **Registry + Decorator (`@tool`)** | `core/registry.py` | Elimina a duplicação entre função Python, dicionário de dispatch e JSON Schema manual. O decorator usa `inspect`, *type hints* e *docstring* para gerar o JSON Schema automaticamente. |
| **Arquitetura de Plugins** | `tools/*.py` | Separa cada domínio em um módulo independente. O `ToolRegistry.load_plugins()` carrega dinamicamente apenas os plugins pedidos pelo perfil do agente (Princípio Aberto/Fechado — OCP). |
| **Configuração Declarativa** | `agents/*.json` | Separa **Harness** (motor genérico) de **Agente** (modelo, *system prompt*, temperatura e plugins). Permite criar novos agentes sem escrever código Python. |
| **Adapter / Strategy** | `core/provider.py` | O protocolo `LLMProvider` isola o loop da SDK do Ollama/OpenAI. Trocar o backend (ex.: Gemini, Anthropic ou um `FakeProvider` para testes) não exige nenhuma alteração no `AgentHarness`. |
| **Observer / Hooks** | `core/events.py` | Desacopla a interface visual do loop. O harness apenas emite eventos (`on_model_start`, `on_tool_start`, `on_final_answer`, etc.); o `TerminalObserver` cuida do spinner animado e do `💭` de raciocínio. |
| **Injeção de Dependências** | `main.py` → `AgentHarness` | O `AgentHarness` recebe `config`, `provider`, `registry` e `observers` no construtor, facilitando testes unitários determinísticos sem tocar rede nem disco. |

---

## Como Estender sem Editar o Núcleo

### 1. Adicionar uma nova ferramenta (Plugin)
Crie um novo arquivo em `tools/meu_plugin.py` com uma função `register(registry)`:

```python
from core.registry import ToolRegistry

def register(registry: ToolRegistry) -> None:
    @registry.tool(param_descriptions={"cidade": "Nome da cidade"})
    def clima(cidade: str) -> str:
        """Consulta a previsão do tempo para uma cidade."""
        return f"Previsão para {cidade}: ensolarado."
```

Depois basta incluir `"meu_plugin"` na lista `"plugins"` de qualquer arquivo em `agents/*.json`.

### 2. Criar um novo perfil de agente
Crie um JSON em `agents/meu_agente.json` escolhendo o modelo, o `system_prompt` e os plugins desejados — e rode com `python main.py --agent meu_agente "Seu pedido"`.

---

## Pré-requisitos e Instalação

1. **Ollama** rodando localmente (`http://localhost:11434/v1`) com um modelo com suporte a *tool calling*:
   ```bash
   ollama pull qwen3:4b
   ```

2. Crie o ambiente virtual e instale as dependências:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

3. Configure o `.env` para o plugin do Gmail (fora do Git):
   ```bash
   cp .env.example .env
   ```
   Preencha `EMAIL_USER` e `EMAIL_PASS` com uma **Senha de App** de 16 caracteres gerada em `myaccount.google.com/apppasswords` *(requer verificação em duas etapas ativa — nunca use sua senha principal)*.

---

## Como Usar

```bash
# Listar perfis de agentes disponíveis em agents/
python main.py --list-agents

# Rodar o agente padrão (assistente: arquivos + gmail) com o pedido padrão
python main.py

# Passar um pedido personalizado
python main.py "Liste meus últimos 5 e-mails, leia os 2 mais importantes, resuma e salve em resumo_emails.txt"

# Usar outro perfil de agente (ex.: somente arquivos locais)
python main.py --agent arquivos "Qual é o prazo do projeto de mobilidade?"

# Sobrescrever o modelo pela linha de comando ou ocultar a prévia do raciocínio
python main.py --model qwen2.5:7b --no-reasoning "Liste os arquivos disponíveis"
```

---

## Segurança

- **Credenciais fora do Git:** `.gitignore` bloqueia `.env`, `.token_cache.json`, `.venv/` e `arquivos/resumo_*.txt`.
- **Gmail somente leitura:** `tools/gmail.py` abre a caixa de entrada com `readonly=True` (nunca marca e-mails como lidos nem apaga mensagens).
- **Mini-sandbox de arquivos:** `tools/arquivos.py` bloqueia *path traversal* (ex.: `../.env`), restringindo leitura e escrita à pasta `arquivos/`.
