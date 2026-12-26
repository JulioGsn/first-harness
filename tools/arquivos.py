"""Plugin de ferramentas para manipular arquivos locais dentro de um mini-sandbox."""

from pathlib import Path
from core.registry import ToolRegistry

BASE_DIR = Path(__file__).resolve().parent.parent
PASTA_BASE = (BASE_DIR / "arquivos").resolve()


def _caminho_seguro(nome_arquivo: str) -> Path:
    """Impede o modelo de acessar ou gravar arquivos fora da pasta ./arquivos/."""
    PASTA_BASE.mkdir(parents=True, exist_ok=True)
    destino = (PASTA_BASE / nome_arquivo).resolve()
    if PASTA_BASE not in destino.parents and destino != PASTA_BASE:
        raise ValueError("Acesso negado: caminho fora da pasta permitida.")
    return destino


def register(registry: ToolRegistry) -> None:
    """Registra as ferramentas de arquivo no ToolRegistry."""

    @registry.tool
    def listar_arquivos() -> str:
        """Lista todos os arquivos disponíveis na pasta local de documentos."""
        PASTA_BASE.mkdir(parents=True, exist_ok=True)
        arquivos = sorted(p.name for p in PASTA_BASE.iterdir() if p.is_file())
        if not arquivos:
            return "A pasta está vazia."
        return "Arquivos disponíveis:\n" + "\n".join(f"- {a}" for a in arquivos)

    @registry.tool(
        param_descriptions={"nome": "Nome do arquivo na pasta, ex: projeto_mobilidade.txt"},
    )
    def ler_arquivo(nome: str) -> str:
        """Lê o conteúdo de texto completo de um arquivo da pasta local."""
        caminho = _caminho_seguro(nome)
        if not caminho.exists():
            return f"Erro: o arquivo '{nome}' não existe. Use listar_arquivos para conferir os nomes."
        return caminho.read_text(encoding="utf-8")

    @registry.tool(
        param_descriptions={
            "nome": "Nome do arquivo a criar ou sobrescrever, ex: resumo.txt",
            "conteudo": "Texto completo que será gravado no arquivo",
        },
    )
    def escrever_arquivo(nome: str, conteudo: str) -> str:
        """Cria ou sobrescreve um arquivo de texto na pasta local com o conteúdo fornecido."""
        caminho = _caminho_seguro(nome)
        caminho.write_text(conteudo, encoding="utf-8")
        return f"Arquivo '{nome}' salvo com sucesso ({len(conteudo)} caracteres)."
