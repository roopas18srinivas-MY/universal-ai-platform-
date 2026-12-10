"""Reads the text out of an uploaded file and splits it into chunks.

Supported types: txt, csv, docx, xlsx (no extra library needed) and pdf (needs pypdf).
"""

import csv
import io
import posixpath
import zipfile
import zlib
from pathlib import Path
from xml.etree import ElementTree

SUPPORTED_EXTENSIONS = ("txt", "csv", "docx", "xlsx", "pdf")
MAX_TEXT_CHARS = 2_000_000  # refuse absurdly large extracted text
_MAX_OFFICE_XML_BYTES = 50 * 1024 * 1024  # guards against zip bombs

_W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_X_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_R_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_PKG_REL_NS = "{http://schemas.openxmlformats.org/package/2006/relationships}"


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
    try:
        reader = csv.reader(io.StringIO(_decode(path.read_bytes())))
        return "\n".join(
            " | ".join(cell.strip() for cell in row) for row in reader
        )
    except csv.Error as exc:
        raise ExtractionError("The CSV file could not be read.") from exc


def _read_docx(path: Path) -> str:
    try:
        with zipfile.ZipFile(path) as archive:
            info = archive.getinfo("word/document.xml")
            if info.file_size > _MAX_OFFICE_XML_BYTES:
                raise ExtractionError("The Word document is too large to read.")
            if sum(item.file_size for item in archive.infolist()) > _MAX_OFFICE_XML_BYTES:
                raise ExtractionError("The Word document is too large to read.")
            xml_bytes = archive.read("word/document.xml")
    except (
        zipfile.BadZipFile,
        KeyError,
        EOFError,
        NotImplementedError,
        RuntimeError,
        zlib.error,
    ):
        raise ExtractionError("This is not a valid .docx file.")
    try:
        root = ElementTree.fromstring(xml_bytes)
    except ElementTree.ParseError:
        raise ExtractionError("The Word document is damaged.")
    body = root.find(f"{_W_NS}body")
    if body is None:
        raise ExtractionError("The Word document does not contain readable content.")

    content = []
    for element in body:
        if element.tag == f"{_W_NS}p":
            paragraph = "".join(node.text or "" for node in element.iter(f"{_W_NS}t"))
            if paragraph.strip():
                content.append(paragraph)
        elif element.tag == f"{_W_NS}tbl":
            rows = []
            for row in element.findall(f"{_W_NS}tr"):
                cells = [
                    "".join(node.text or "" for node in cell.iter(f"{_W_NS}t"))
                    for cell in row.findall(f"{_W_NS}tc")
                ]
                if any(cell.strip() for cell in cells):
                    rows.append(" | ".join(cells))
            if rows:
                content.append("\n".join(rows))
    return "\n".join(content)


def _column_index(cell_reference: str) -> int:
    letters = "".join(character for character in cell_reference if character.isalpha())
    if not letters:
        raise ValueError("Invalid spreadsheet cell reference.")
    column = 0
    for character in letters.upper():
        column = column * 26 + ord(character) - ord("A") + 1
    return column - 1


def _read_xlsx(path: Path) -> str:
    try:
        with zipfile.ZipFile(path) as archive:
            if sum(item.file_size for item in archive.infolist()) > _MAX_OFFICE_XML_BYTES:
                raise ExtractionError("The Excel workbook is too large to read.")
            names = set(archive.namelist())
            workbook_xml = archive.read("xl/workbook.xml")
            relationships_xml = archive.read("xl/_rels/workbook.xml.rels")
            workbook = ElementTree.fromstring(workbook_xml)
            relationships = ElementTree.fromstring(relationships_xml)
            shared_strings = []
            if "xl/sharedStrings.xml" in names:
                shared_root = ElementTree.fromstring(
                    archive.read("xl/sharedStrings.xml")
                )
                shared_strings = [
                    "".join(node.text or "" for node in item.iter(f"{_X_NS}t"))
                    for item in shared_root.findall(f"{_X_NS}si")
                ]

            targets = {
                item.attrib["Id"]: item.attrib["Target"]
                for item in relationships.findall(f"{_PKG_REL_NS}Relationship")
            }
            sheets = workbook.findall(f"{_X_NS}sheets/{_X_NS}sheet")
            content = []
            for sheet in sheets:
                sheet_name = sheet.attrib.get("name", "Sheet")
                relation_id = sheet.attrib.get(f"{_R_NS}id")
                target = targets.get(relation_id or "")
                if target is None:
                    raise ValueError("A worksheet reference is missing.")
                target = target.replace("\\", "/")
                member = (
                    target.lstrip("/")
                    if target.startswith("/")
                    else posixpath.normpath(posixpath.join("xl", target))
                )
                if not member.startswith("xl/") or ".." in member.split("/"):
                    raise ValueError("Invalid worksheet path.")
                sheet_root = ElementTree.fromstring(archive.read(member))
                rows = []
                for row in sheet_root.iter(f"{_X_NS}row"):
                    values = []
                    next_column = 0
                    for cell in row.findall(f"{_X_NS}c"):
                        reference = cell.attrib.get("r")
                        column = (
                            _column_index(reference)
                            if reference
                            else next_column
                        )
                        while len(values) <= column:
                            values.append("")
                        cell_type = cell.attrib.get("t")
                        value_node = cell.find(f"{_X_NS}v")
                        if cell_type == "inlineStr":
                            value = "".join(
                                node.text or "" for node in cell.iter(f"{_X_NS}t")
                            )
                        elif value_node is None or value_node.text is None:
                            value = ""
                        elif cell_type == "s":
                            value = shared_strings[int(value_node.text)]
                        else:
                            value = value_node.text
                        values[column] = value
                        next_column = column + 1
                    if any(value.strip() for value in values):
                        rows.append(" | ".join(values).rstrip())
                if rows:
                    content.append(f"Sheet: {sheet_name}")
                    content.extend(rows)
            return "\n".join(content)
    except ExtractionError:
        raise
    except (
        zipfile.BadZipFile,
        KeyError,
        EOFError,
        IndexError,
        NotImplementedError,
        RuntimeError,
        ValueError,
        ElementTree.ParseError,
        zlib.error,
    ) as exc:
        raise ExtractionError("This is not a valid or readable .xlsx file.") from exc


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
        text = "\n".join((page.extract_text() or "") for page in reader.pages)
        if not text.strip():
            raise ExtractionError(
                "This PDF has no selectable text. OCR is required for scanned PDFs, "
                "but OCR is not available."
            )
        return text
    except ExtractionError:
        raise
    except Exception:
        raise ExtractionError("The PDF could not be read.")


_READERS = {
    "txt": _read_txt,
    "csv": _read_csv,
    "docx": _read_docx,
    "pdf": _read_pdf,
    "xlsx": _read_xlsx,
}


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