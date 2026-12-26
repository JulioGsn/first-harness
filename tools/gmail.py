"""Plugin de leitura de e-mails do Gmail via IMAP SSL (somente leitura)."""

import email
import imaplib
import os
import re
from email.header import decode_header
from pathlib import Path
from dotenv import load_dotenv

from core.registry import ToolRegistry

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

# Mapeia índices curtos (1, 2, 3...) -> UID real do IMAP.
# Evita que modelos pequenos (3B/4B) corrompam IDs longos ao chamar ler_email().
_ULTIMOS_UIDS: dict[int, bytes] = {}


def _decodificar_cabecalho(valor: str | None) -> str:
    """Decodifica cabeçalhos MIME (ex.: acentos em UTF-8 / ISO-8859-1)."""
    if not valor:
        return ""
    partes = []
    for trecho, charset in decode_header(valor):
        if isinstance(trecho, bytes):
            enc = charset or "utf-8"
            try:
                partes.append(trecho.decode(enc, errors="replace"))
            except LookupError:
                partes.append(trecho.decode("utf-8", errors="replace"))
        else:
            partes.append(trecho)
    return "".join(partes).strip()


def _limpar_texto(texto: str, limite: int = 2500) -> str:
    """Remove estilos/tags HTML, normaliza espaços e limita o tamanho para o contexto."""
    sem_style = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", texto or "", flags=re.S | re.I)
    sem_tags = re.sub(r"<[^>]+>", " ", sem_style)
    limpo = re.sub(r"\s+", " ", sem_tags).strip()
    if len(limpo) > limite:
        return limpo[:limite] + "\n...[conteúdo truncado para caber no contexto]"
    return limpo


def _extrair_corpo(msg: email.message.Message) -> str:
    """Extrai o texto do e-mail dando preferência a text/plain e fallback para text/html."""
    texto_plano = []
    texto_html = []

    if msg.is_multipart():
        for parte in msg.walk():
            if parte.get_content_maintype() == "multipart":
                continue
            disposicao = str(parte.get("Content-Disposition") or "").lower()
            if "attachment" in disposicao:
                continue

            tipo = parte.get_content_type()
            payload = parte.get_payload(decode=True)
            if not payload:
                continue
            charset = parte.get_content_charset() or "utf-8"
            try:
                conteudo = payload.decode(charset, errors="replace")
            except LookupError:
                conteudo = payload.decode("utf-8", errors="replace")

            if tipo == "text/plain":
                texto_plano.append(conteudo)
            elif tipo == "text/html":
                texto_html.append(conteudo)
    else:
        payload = msg.get_payload(decode=True)
        if payload:
            charset = msg.get_content_charset() or "utf-8"
            try:
                conteudo = payload.decode(charset, errors="replace")
            except LookupError:
                conteudo = payload.decode("utf-8", errors="replace")
            if msg.get_content_type() == "text/html":
                texto_html.append(conteudo)
            else:
                texto_plano.append(conteudo)

    if texto_plano:
        return _limpar_texto("\n".join(texto_plano))
    if texto_html:
        return _limpar_texto("\n".join(texto_html))
    return "(e-mail sem conteúdo de texto legível)"


def _conectar_imap() -> imaplib.IMAP4_SSL:
    """Abre conexão IMAP SSL em modo SOMENTE LEITURA (readonly=True)."""
    host = os.getenv("EMAIL_HOST", "imap.gmail.com").strip() or "imap.gmail.com"
    porta = int(os.getenv("EMAIL_PORT", "993").strip() or "993")
    usuario = os.getenv("EMAIL_USER", "").strip()
    senha = os.getenv("EMAIL_PASS", "").replace(" ", "").strip()

    if not usuario or "seu-email" in usuario or not senha or "sua-senha" in senha:
        raise RuntimeError(
            "Credenciais não configuradas. Abra o arquivo .env e preencha EMAIL_USER e EMAIL_PASS (Senha de App do Google)."
        )

    imap = imaplib.IMAP4_SSL(host, porta)
    imap.login(usuario, senha)
    # readonly=True garante que o agente NUNCA altera status (lido/não lido) nem apaga nada
    imap.select("INBOX", readonly=True)
    return imap


def register(registry: ToolRegistry) -> None:
    """Registra as ferramentas de leitura do Gmail no ToolRegistry."""

    @registry.tool(
        param_descriptions={"quantidade": "Quantos e-mails recentes listar (entre 1 e 15, padrão 5)."},
    )
    def listar_emails(quantidade: int = 5) -> str:
        """Lista os últimos e-mails recebidos na caixa de entrada do Gmail (número, data, remetente e assunto)."""
        quantidade = max(1, min(int(quantidade), 15))
        imap = _conectar_imap()
        try:
            status, dados = imap.uid("search", None, "ALL")
            if status != "OK" or not dados or not dados[0]:
                return "Nenhum e-mail encontrado na caixa de entrada."

            todos_uids = dados[0].split()
            recentes = list(reversed(todos_uids[-quantidade:]))

            _ULTIMOS_UIDS.clear()
            linhas = [f"Últimos {len(recentes)} e-mails da caixa de entrada:\n"]

            for i, uid in enumerate(recentes, start=1):
                _ULTIMOS_UIDS[i] = uid
                st, resp = imap.uid("fetch", uid, "(FLAGS BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
                if st != "OK" or not resp or not resp[0]:
                    continue

                flags_raw = resp[0][0].decode("utf-8", errors="ignore") if isinstance(resp[0], tuple) else ""
                header_bytes = resp[0][1] if isinstance(resp[0], tuple) and len(resp[0]) > 1 else b""
                msg = email.message_from_bytes(header_bytes)

                remetente = _decodificar_cabecalho(msg.get("From")) or "desconhecido"
                assunto = _decodificar_cabecalho(msg.get("Subject")) or "(sem assunto)"
                data = _decodificar_cabecalho(msg.get("Date")) or ""
                lido = "lido" if "\\Seen" in flags_raw else "NÃO LIDO"

                linhas.append(
                    f"[{i}] ({lido}) {data}\n"
                    f"    De: {remetente}\n"
                    f"    Assunto: {assunto}\n"
                )

            return "\n".join(linhas)
        finally:
            try:
                imap.logout()
            except Exception:
                pass

    @registry.tool(
        param_descriptions={"indice": "Número inteiro do e-mail retornado por listar_emails (ex: 1, 2, 3)."},
    )
    def ler_email(indice: int) -> str:
        """Lê o conteúdo completo de um e-mail específico usando o índice retornado por listar_emails."""
        try:
            idx = int(indice)
        except (TypeError, ValueError):
            return "Erro: informe o número inteiro do e-mail (ex: 1, 2, 3) retornado por listar_emails."

        if idx not in _ULTIMOS_UIDS:
            return (
                f"Erro: índice {idx} não encontrado. "
                "Chame listar_emails primeiro e use um dos números retornados."
            )

        imap = _conectar_imap()
        try:
            uid = _ULTIMOS_UIDS[idx]
            st, resp = imap.uid("fetch", uid, "(RFC822)")
            if st != "OK" or not resp or not resp[0] or not isinstance(resp[0], tuple):
                return f"Erro: não foi possível carregar o e-mail [{idx}]."

            msg = email.message_from_bytes(resp[0][1])
            remetente = _decodificar_cabecalho(msg.get("From")) or "desconhecido"
            assunto = _decodificar_cabecalho(msg.get("Subject")) or "(sem assunto)"
            data = _decodificar_cabecalho(msg.get("Date")) or ""
            corpo = _extrair_corpo(msg)

            return (
                f"E-mail [{idx}]\n"
                f"Data: {data}\n"
                f"De: {remetente}\n"
                f"Assunto: {assunto}\n"
                f"Conteúdo:\n{corpo}"
            )
        finally:
            try:
                imap.logout()
            except Exception:
                pass
