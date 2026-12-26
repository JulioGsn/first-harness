import json

from pathlib import Path
from openai import OpenAI

# Configuração Harness

MODELO = "qwen3:4b"
MAX_PASSOS = 10
PASTA_BASE = Path("./arquivos").resolve()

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
        "escrever_arquivo": escrever_arquivo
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
]

# Loop do Harness (O coração do agente)
#doubt: how much close to a real flow is it?
def rodar_agente(pedido_usuario: str) -> None:
    messages = [
        {
            "role": "system",
            "content": (
                "Você é um agente autônomo de arquivos. Sempre responda em português. "
                "Você TEM acesso aos arquivos através das suas ferramentas. "
                "NUNCA pergunte o nome do arquivo ao usuário. "
                "Para responder qualquer pergunta sobre documentos, siga sempre esta ordem usando as ferramentas: "
                "1) chame imediatamente a ferramenta listar_arquivos; "
                "2) chame ler_arquivo no arquivo relevante encontrado; "
                "3) se o usuário pedir para salvar, chame escrever_arquivo; "
                "4) só depois dê a resposta final ao usuário."
            ),
        },
        {"role": "user", "content": pedido_usuario}
    ]
    
    print(f"\n=== Iniciando agente com modelo: {MODELO} ===")
    print(f"Pedido: {pedido_usuario}\n")


    for passo in range(1, MAX_PASSOS + 1):
        resposta = client.chat.completions.create(
            model=MODELO,
            messages=messages,
            tools=CARDAPIO_TOOLS,
            temperature=0.0, # Temperature baixa = menos invenção ao chamar ferramentas
        )

        msg = resposta.choices[0].message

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
        print(msg)

        # Caso A: o modelo NÃO pediu nenhuma ferramenta -> terminou!

        if not msg.tool_calls:
            print(f"[PASSO {passo}] Modelo encerrou.\n")
            print("=== RESPOSTA FINAL ===")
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
                print(f"[PASSO {passo}] Modelo chamou: {nome_fn}({args})")
                funcao = FERRAMENTAS.get(nome_fn)
                if not funcao:
                    resultado = f"Erro: ferramenta '{nome_fn}' não existe."

                else:
                    try:
                        resultado = funcao(**args)
                    except Exception as e:
                        # Devolver o erro ao modelo permite que ele se corrija!
                        resultado = f"Erro ao executar {nome_fn}: {e}"
            print(f" Retorno: {resultado[:140]}{'...' if len(resultado) > 140 else ''}\n")

            messages.append({
                "role": "tool",
                "tool_call_id": call.id,
                "content": str(resultado)
            })
    print(" Limite máximo de passos atingido sem resposta final.")


if __name__ == "__main__":
    pedido = (
        "Qual é o orçamento e o prazo do projeto de mobilidade? "
        "Me responda aqui e também salve um resumo do objetivo em 'resumo_mobilidade.txt'"
    )

    rodar_agente(pedido)
