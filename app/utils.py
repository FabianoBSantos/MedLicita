"""Utilitários de higienização de HTML governamental e extração de prévias contextuais."""
from __future__ import annotations

import html
import re
import unicodedata
from typing import Optional

_SCRIPT_STYLE_RE = re.compile(r"<(script|style)[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)
_SUP_SUB_MAP = {
    "0": "⁰", "1": "¹", "2": "²", "3": "³", "4": "⁴",
    "5": "⁵", "6": "⁶", "7": "⁷", "8": "⁸", "9": "⁹",
}
_SUP_RE = re.compile(r"<sup[^>]*>(.*?)</sup>", re.IGNORECASE | re.DOTALL)
_BLOCK_TAG_RE = re.compile(r"</?(?:br|p|div|tr|td|th|li|ul|ol|table|tbody|thead|h[1-6])[^>]*>", re.IGNORECASE)
_ANY_TAG_RE = re.compile(r"<[^>]+>")
_WHITESPACE_RE = re.compile(r"\s+")


def normalize_for_search(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text or "")
    base = "".join(c for c in nfkd if not unicodedata.combining(c)).lower()
    # Trata hífens e barras como separadores (ex.: "Raio-X" casa com "Raio X")
    base = re.sub(r"[-/]+", " ", base)
    return _WHITESPACE_RE.sub(" ", base).strip()


def clean_html_text(value: Optional[str]) -> str:
    """Remove tags HTML (tabelas Word/Excel coladas no PNCP), decodifica entidades e preserva expoentes."""
    if not value:
        return ""
    text = str(value)

    # Decodifica entidades antes caso o PNCP tenha salvo HTML escapado (&lt;div&gt;)
    if "&lt;" in text or "&gt;" in text or "&amp;" in text or "&nbsp;" in text:
        text = html.unescape(text)

    if "<" in text and ">" in text:
        text = _SCRIPT_STYLE_RE.sub(" ", text)

        def _replace_sup(match: re.Match[str]) -> str:
            inner = _ANY_TAG_RE.sub("", match.group(1)).strip()
            if inner and all(ch in _SUP_SUB_MAP for ch in inner):
                return "".join(_SUP_SUB_MAP[ch] for ch in inner)
            return f"^{inner}" if inner else ""

        text = _SUP_RE.sub(_replace_sup, text)
        text = _BLOCK_TAG_RE.sub(" ", text)
        text = _ANY_TAG_RE.sub(" ", text)

    text = html.unescape(text)
    text = text.replace("\xa0", " ")
    text = _WHITESPACE_RE.sub(" ", text).strip()

    # Remove espaços soltos antes de pontuação causados por fechamento de tags (ex: "MM² .")
    text = re.sub(r"\s+([,.;:!?])", r"\1", text)
    return text


def extract_context_snippet(
    text: str,
    query: str,
    words_before: int = 5,
    words_after: int = 5,
) -> Optional[str]:
    """
    Encontra o termo buscado dentro do texto (sem acento/maiúsculas) e retorna
    exatamente até `words_before` palavras antes e `words_after` palavras depois.
    Retorna None se o texto não contiver o termo.
    """
    cleaned = clean_html_text(text)
    q_norm = normalize_for_search(query)
    if not cleaned or not q_norm:
        return None

    words = cleaned.split()
    if not words:
        return None

    words_norm = [normalize_for_search(w) for w in words]
    q_tokens = [t for t in re.split(r"\s+", q_norm) if t]
    if not q_tokens:
        return None

    match_start: Optional[int] = None
    match_end: Optional[int] = None

    # 1. Tenta casar a sequência exata de tokens (inclusive com hífen, ex.: "Raio-X" para "Raio X")
    n_q = len(q_tokens)
    q_phrase = " ".join(q_tokens)
    for i, wn in enumerate(words_norm):
        if q_phrase in wn:
            match_start = i
            match_end = i + 1
            break

    if match_start is None:
        for i in range(len(words_norm) - n_q + 1):
            if all(
                (q_tokens[k] in words_norm[i + k].split() if len(q_tokens[k]) == 1 else q_tokens[k] in words_norm[i + k])
                for k in range(n_q)
            ):
                match_start = i
                match_end = i + n_q
                break

    # 2. Fallback: exige TODOS os tokens significativos (preservando letras isoladas como "x" em "raio x")
    if match_start is None:
        stopwords = {"de", "da", "do", "dos", "das", "para", "com", "em", "no", "na", "e", "a", "o", "as", "os"}
        sig_tokens = [t for t in q_tokens if t not in stopwords] or q_tokens
        flat_words = [w for wn in words_norm for w in wn.split()]

        def _tok_present(tok: str) -> bool:
            if len(tok) == 1:
                return any(fw == tok for fw in flat_words)
            return any(tok in fw for fw in flat_words)

        if all(_tok_present(tok) for tok in sig_tokens):
            for i, wn in enumerate(words_norm):
                parts = wn.split()
                if any((tok in parts if len(tok) == 1 else tok in wn) for tok in sig_tokens):
                    match_start = i
                    match_end = i + 1
                    break

    if match_start is None or match_end is None:
        return None

    start_idx = max(0, match_start - words_before)
    end_idx = min(len(words), match_end + words_after)

    snippet = " ".join(words[start_idx:end_idx])
    if start_idx > 0:
        snippet = "..." + snippet
    if end_idx < len(words):
        snippet = snippet + "..."
    return snippet
