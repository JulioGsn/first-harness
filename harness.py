import itertools
import json
import sys
import threading
import time

from pathlib import Path
from openai import OpenAI
from email_client import listar_emails, ler_email

# Configuração Harness

MODELO = "qwen3:4b"
MAX_PASSOS = 10
MOSTRAR_PENSAMENTO = True  # Exibe o rascunho de raciocínio (reasoning) quando o modelo retornar
PASTA_BASE = Path("./arquivos").resolve()


class Spinner:
    """Loading animado no terminal com cronômetro (sem dependências externas)."""

    def __init__(self, texto: str):
        self.texto = texto
        self._parar = threading.Event()
        self._thread = threading.Thread(target=self._animar, daemon=True)
        self.duracao = 0.0

    def _animar(self) -> None:
        frames = itertools.cycle("⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏")
        inicio = time.monotonic()
        while not self._parar.is_set():
            self.duracao = time.monotonic() - inicio
            sys.stdout.write(f"\r\033[K\033[36m{next(frames)}\033[0m {self.texto} \033[90m({self.duracao:.1f}s)\033[0m")
            sys.stdout.flush()
            time.sleep(0.08)

    def __enter__(self) -> "Spinner":
        self._inicio = time.monotonic()
        self._thread.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self._parar.set()
        self._thread.join()
        self.duracao = time.monotonic() - self._inicio
        sys.stdout.write("\r\033[K")
        sys.stdout.flush()

# Conecta no Ollama rodando localmente

client = OpenAI(
    base_url="http://localhost:11434/v1",
    api_key="ollama", # O Ollama não exige chave real, mas o SDK pede uma string
)

# Mini-sandbox + Ferramentas Reais (Python)

def caminho_seguro(nome_arquivo: str) -> Path:
    """ Impede o modelo de acessar arquivos fora da pasta ./arquivos/ """
    destino = (PASTA_BASE / nome_arquivo).resolve()
    if PASTA_BASE not in destino.parents and destino != PASTA_BASE:
        raise ValueError("Acesso negado: caminho fora da pasta permitida.")
    return destino

def listar_arquivos() -> str:
    # doubt: I thougth the model would choose how to get the files?
    arquivos = sorted(p.name for p in PASTA_BASE.iterdir() if p.is_file())
    if not arquivos:
        return "A pasta está vazia."
    return "Arquivos disponíveis:\n" + "\n".join(f"- {a}" for a in arquivos)

def ler_arquivo(nome: str) -> str:
    caminho = caminho_seguro(nome)
    if not caminho.exists():
        return f"Erro: o arquivo '{nome}' não existe. Use listar_arquivos para conferir os nomes."
    return caminho.read_text(encoding="utf-8")

def escrever_arquivo(nome: str, conteudo: str) -> str:
    caminho = caminho_seguro(nome)
    caminho.write_text(conteudo, encoding="utf-8")
    return f"Arquivo '{nome}' salvo com sucesso ({len(conteudo)} caracteres)"

# Mapa que liga o nome (texto) à função Python real
FERRAMENTAS = {
    "listar_arquivos": listar_arquivos,
    "ler_arquivo": ler_arquivo,
    "escrever_arquivo": escrever_arquivo,
    "listar_emails": listar_emails,
    "ler_email": ler_email,
}

# Cardápio das Ferramentas (JSON SCHEMA ENVIADO AO MODELO)

CARDAPIO_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "listar_arquivos",
            "description": "Lista todos os arquivos disponíveis na pasta de documentos.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "ler_arquivo",
            "description": "Lê o conteúdo de texto completo de um arquivo da pasta.",
            "parameters": {
                "type": "object",
                "properties": {
                    "nome": {"type": "string", "description": "Nome do arquivo, ex: projeto_mobilidade.txt"}
                },
                "required": ["nome"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "escrever_arquivo",
            "description": "Cria ou sobrescreve um arquivo de texto na pasta com o conteúdo fornecido.",
            "parameters": {
                "type": "object",
                "properties": {
                    "nome": {"type": "string", "description": "Nome do novo arquivo, ex: resumo.txt"},
                    "conteudo": {"type": "string", "description": "Texto que será gravado no arquivo"},
                },
                "required": ["nome", "conteudo"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "listar_emails",
            "description": "Lista os últimos e-mails recebidos na caixa de entrada do Gmail (número, data, remetente e assunto).",
            "parameters": {
                "type": "object",
                "properties": {
                    "quantidade": {
                        "type": "integer",
                        "description": "Quantos e-mails recentes listar (entre 1 e 15, padrão 5).",
                    }
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "ler_email",
            "description": "Lê o conteúdo completo de um e-mail específico usando o número (indice) retornado por listar_emails.",
            "parameters": {
                "type": "object",
                "properties": {
                    "indice": {
                        "type": "integer",
                        "description": "Número do e-mail retornado por listar_emails (ex: 1, 2, 3).",
                    }
                },
                "required": ["indice"],
            },
        },
    },
]

# Loop do Harness (O coração do agente)
#doubt: how much close to a real flow is it?
def rodar_agente(pedido_usuario: str) -> None:
    messages = [
        {
            "role": "system",
            "content": (
                "Você é um agente autônomo pessoal com acesso a arquivos locais e ao Gmail do usuário. "
                "Sempre responda em português. "
                "NUNCA diga que não tem acesso nem peça credenciais ou nomes de arquivos ao usuário. "
                "Para perguntas sobre arquivos locais: chame listar_arquivos, depois ler_arquivo no arquivo relevante. "
                "Para perguntas sobre e-mails: chame listar_emails e, se precisar resumir o conteúdo além do assunto, chame ler_email nos índices relevantes. "
                "Se o usuário pedir para salvar um resumo em arquivo, chame escrever_arquivo antes de dar a resposta final."
            ),
        },
        {"role": "user", "content": pedido_usuario}
    ]
    
    print(f"\n=== Iniciando agente com modelo: {MODELO} ===")
    print(f"Pedido: {pedido_usuario}\n")


    for passo in range(1, MAX_PASSOS + 1):
        with Spinner(f"[Passo {passo}] Pensando ({MODELO})...") as sp:
            resposta = client.chat.completions.create(
                model=MODELO,
                messages=messages,
                tools=CARDAPIO_TOOLS,
                temperature=0.0,  # Temperature baixa = menos invenção ao chamar ferramentas
            )

        msg = resposta.choices[0].message
        print(f"\033[90m✓ [Passo {passo}] Pensou por {sp.duracao:.1f}s\033[0m")

        # Mostra o raciocínio interno do modelo (ex.: qwen3:4b) se disponível
        pensamento = getattr(msg, "reasoning", None) or (msg.model_extra or {}).get("reasoning")
        if MOSTRAR_PENSAMENTO and pensamento:
            trecho = " ".join(pensamento.split())
            if len(trecho) > 220:
                trecho = trecho[:220] + "..."
            print(f"\033[90m  💭 {trecho}\033[0m")

        msg_dict = {"role": "assistant", "content": msg.content or ""}
        if msg.tool_calls:
            msg_dict["tool_calls"] = [
                {
                    "id": c.id,
                    "type": "function",
                    "function": {
                        "name": c.function.name,
                        "arguments": c.function.arguments,
                    },
                }
                for c in msg.tool_calls
            ]
        messages.append(msg_dict)

        # Caso A: o modelo NÃO pediu nenhuma ferramenta -> terminou!

        if not msg.tool_calls:
            print(f"\n\033[32m=== RESPOSTA FINAL ===\033[0m")
            print(msg.content)
            return

        # Caso B: o modelo pediu uma ou mais ferramentas -> o HARNESS executa
        #doubt every time is the harness who decides which tool to use? 
        # ... in this example we are selecting by the name of the function
        for call in msg.tool_calls:
            nome_fn = call.function.name
            try:
                args = json.loads(call.function.arguments or "{}")
            except json.JSONDecodeError as e:
                resultado = f"Erro ao interpretar argumentos JSON: {e}"
            else:
                funcao = FERRAMENTAS.get(nome_fn)
                if not funcao:
                    resultado = f"Erro: ferramenta '{nome_fn}' não existe."
                else:
                    with Spinner(f"[Passo {passo}] Executando {nome_fn}({args})...") as sp_tool:
                        try:
                            resultado = funcao(**args)
                        except Exception as e:
                            # Devolver o erro ao modelo permite que ele se corrija!
                            resultado = f"Erro ao executar {nome_fn}: {e}"
                    print(f"\033[33m🔧 [Passo {passo}] {nome_fn}({args})\033[0m \033[90m({sp_tool.duracao:.1f}s)\033[0m")

            previa = " ".join(str(resultado).split())
            print(f"\033[90m   ↳ Retorno: {previa[:140]}{'...' if len(previa) > 140 else ''}\033[0m\n")

            messages.append({
                "role": "tool",
                "tool_call_id": call.id,
                "content": str(resultado)
            })
    print(" Limite máximo de passos atingido sem resposta final.")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        pedido = " ".join(sys.argv[1:])
    else:
        pedido = (
            "Liste meus últimos 5 e-mails da caixa de entrada e faça um resumo claro "
            "em português do que chegou (destacando o que parece mais importante)."
        )

    rodar_agente(pedido)
