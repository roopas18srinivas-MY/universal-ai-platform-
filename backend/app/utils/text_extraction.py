"""Reads the text out of an uploaded file and splits it into chunks.

Supported types: txt, csv, docx (no extra library needed) and pdf (needs pypdf).
"""

import csv
import io
import zipfile
from pathlib import Path
from xml.etree import ElementTree

SUPPORTED_EXTENSIONS = ("txt", "csv", "docx", "pdf")
MAX_TEXT_CHARS = 2_000_000  # refuse absurdly large extracted text
_MAX_DOCX_XML_BYTES = 50 * 1024 * 1024  # guards against zip bombs

_W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


class ExtractionError(Exception):
    """The file could not be read as text. The message is safe to show the user."""


def _decode(raw: bytes) -> str:
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def _read_txt(path: Path) -> str:
    return _decode(path.read_bytes())


def _read_csv(path: Path) -> str:
    reader = csv.reader(io.StringIO(_decode(path.read_bytes())))
    return "\n".join(" | ".join(cell.strip() for cell in row) for row in reader)


def _read_docx(path: Path) -> str:
    try:
        with zipfile.ZipFile(path) as archive:
            info = archive.getinfo("word/document.xml")
            if info.file_size > _MAX_DOCX_XML_BYTES:
                raise ExtractionError("The Word document is too large to read.")
            xml_bytes = archive.read("word/document.xml")
    except (zipfile.BadZipFile, KeyError):
        raise ExtractionError("This is not a valid .docx file.")
    try:
        root = ElementTree.fromstring(xml_bytes)
    except ElementTree.ParseError:
        raise ExtractionError("The Word document is damaged.")
    paragraphs = []
    for paragraph in root.iter(f"{_W_NS}p"):
        text = "".join(node.text or "" for node in paragraph.iter(f"{_W_NS}t"))
        if text.strip():
            paragraphs.append(text)
    return "\n".join(paragraphs)


def _read_pdf(path: Path) -> str:
    try:
        from pypdf import PdfReader
    except ImportError:
        raise ExtractionError(
            "PDF support is not installed on the server. Run: pip install pypdf"
        )
    try:
        reader = PdfReader(str(path))
        if reader.is_encrypted:
            raise ExtractionError("This PDF is password protected.")
        return "\n".join((page.extract_text() or "") for page in reader.pages)
    except ExtractionError:
        raise
    except Exception:
        raise ExtractionError("The PDF could not be read.")


_READERS = {"txt": _read_txt, "csv": _read_csv, "docx": _read_docx, "pdf": _read_pdf}


def extract_text(path: Path, extension: str) -> str:
    """Returns the text of the file. Raises ExtractionError if it cannot be read."""
    reader = _READERS.get(extension.lower())
    if reader is None:
        raise ExtractionError(f"Text extraction is not supported for .{extension} files.")
    text = reader(path).replace("\x00", "")
    text = "\n".join(line.rstrip() for line in text.splitlines())
    text = text.strip()
    if not text:
        raise ExtractionError("No readable text was found in this file.")
    if len(text) > MAX_TEXT_CHARS:
        raise ExtractionError("The text in this file is too long to process.")
    return text


def chunk_text(text: str, chunk_size: int, overlap: int) -> list[str]:
    """Splits text into pieces of about chunk_size characters.

    Each piece starts `overlap` characters before the previous one ended, so a
    sentence cut at the edge still appears whole in one piece. Cuts are moved
    to the nearest space or line break where possible.
    """
    if chunk_size <= 0 or overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must be smaller than chunk_size")
    chunks: list[str] = []
    start = 0
    length = len(text)
    while start < length:
        end = min(start + chunk_size, length)
        if end < length:
            cut = max(text.rfind("\n", start, end), text.rfind(" ", start, end))
            if cut > start + chunk_size // 2:
                end = cut
        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= length:
            break
        start = max(end - overlap, start + 1)
    return chunks