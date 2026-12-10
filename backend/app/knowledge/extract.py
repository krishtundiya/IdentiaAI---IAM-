"""Validate uploaded PDF/DOCX files and extract their text.

Uploaded files are untrusted. We check the extension *and* the file signature,
enforce size/page limits, refuse encrypted files and XML with a DOCTYPE (entity
expansion), and cap the decompressed size of DOCX archives (zip bombs). Nothing in a
file is ever executed; only plain text is kept.
"""

import io
import zipfile
from dataclasses import dataclass
from xml.etree import ElementTree

from pypdf import PdfReader

ALLOWED_TYPES = {".pdf": "pdf", ".docx": "docx"}
MAX_DOCX_UNCOMPRESSED = 50 * 1024 * 1024
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


class ExtractionError(ValueError):
    """The file was rejected. The message is safe to show to the uploader."""


@dataclass
class Section:
    text: str
    page_number: int | None = None  # 1-based, PDFs only
    section: str | None = None  # nearest heading, DOCX/seeded text


def detect_type(filename: str, data: bytes) -> str:
    name = (filename or "").lower()
    ext = name[name.rfind("."):] if "." in name else ""
    if ext not in ALLOWED_TYPES:
        raise ExtractionError("Only .pdf and .docx files are accepted.")
    kind = ALLOWED_TYPES[ext]
    if kind == "pdf" and not data.startswith(b"%PDF-"):
        raise ExtractionError("The file is not a valid PDF.")
    if kind == "docx" and not data.startswith(b"PK\x03\x04"):
        raise ExtractionError("The file is not a valid DOCX document.")
    return kind


def extract_pdf(data: bytes, max_pages: int) -> tuple[list[Section], int]:
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ExtractionError("Encrypted or password-protected PDFs are not supported.")
        pages = reader.pages
        if len(pages) > max_pages:
            raise ExtractionError(f"The PDF has more than {max_pages} pages.")
        sections = []
        for number, page in enumerate(pages, start=1):
            text = (page.extract_text() or "").strip()
            if text:
                sections.append(Section(text=text, page_number=number))
        return sections, len(pages)
    except ExtractionError:
        raise
    except Exception:  # pypdf raises many error types for malformed files
        raise ExtractionError("The PDF could not be read.") from None


def extract_docx(data: bytes) -> list[Section]:
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise ExtractionError("The file is not a valid DOCX document.") from None
    with archive:
        infos = archive.infolist()
        if any(i.flag_bits & 0x1 for i in infos):
            raise ExtractionError("Encrypted DOCX files are not supported.")
        if sum(i.file_size for i in infos) > MAX_DOCX_UNCOMPRESSED:
            raise ExtractionError("The DOCX expands to more than the allowed size.")
        try:
            xml = archive.read("word/document.xml")
        except KeyError:
            raise ExtractionError("The file is not a valid DOCX document.") from None
    if b"<!DOCTYPE" in xml[:2048].upper() or b"<!ENTITY" in xml.upper():
        raise ExtractionError("The DOCX contains unsupported XML declarations.")
    try:
        root = ElementTree.fromstring(xml)
    except ElementTree.ParseError:
        raise ExtractionError("The DOCX could not be read.") from None

    sections: list[Section] = []
    heading: str | None = None
    buffer: list[str] = []

    def flush() -> None:
        if buffer:
            sections.append(Section(text="\n".join(buffer), section=heading))
            buffer.clear()

    for para in root.iter(f"{W}p"):
        text = "".join(t.text or "" for t in para.iter(f"{W}t")).strip()
        if not text:
            continue
        style = para.find(f"{W}pPr/{W}pStyle")
        style_name = (style.get(f"{W}val") or "") if style is not None else ""
        if style_name.lower().startswith(("heading", "title")):
            flush()
            heading = text[:200]
        else:
            buffer.append(text)
    flush()
    return sections


def extract(filename: str, data: bytes, max_bytes: int, max_pages: int
            ) -> tuple[str, list[Section], int | None]:
    """Return (file_type, sections, page_count). Raises ExtractionError."""
    if not data:
        raise ExtractionError("The file is empty.")
    if len(data) > max_bytes:
        raise ExtractionError(f"The file is larger than {max_bytes // (1024 * 1024)} MB.")
    kind = detect_type(filename, data)
    if kind == "pdf":
        sections, pages = extract_pdf(data, max_pages)
    else:
        sections, pages = extract_docx(data), None
    if not sum(len(s.text) for s in sections):
        raise ExtractionError(
            "No text could be extracted (scanned/image-only documents are not supported)."
        )
    return kind, sections, pages
