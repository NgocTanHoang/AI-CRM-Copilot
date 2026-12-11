"""Extract indexable text from Knowledge Base documents."""
import io
from pathlib import Path
from zipfile import BadZipFile

from docx import Document
from docx.opc.exceptions import PackageNotFoundError
from docx.text.paragraph import Paragraph
from lxml.etree import XMLSyntaxError
from pypdf import PdfReader
from pypdf.errors import PdfReadError

EXTENSIONS = {".txt", ".md", ".pdf", ".docx"}
SCAN_MESSAGE = (
    "Tài liệu PDF có vẻ là bản scan dạng ảnh (không có lớp văn bản). "
    "Hệ thống hiện hỗ trợ PDF số hóa, DOCX, MD và TXT."
)


class DocumentContentError(ValueError):
    """A document cannot supply readable text for indexing."""


def parse(name: str, raw: bytes) -> str:
    extension = Path(name).suffix.lower()
    if extension in {".txt", ".md"}:
        try:
            # This codec accepts ordinary UTF-8 and removes an optional BOM.
            return raw.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise DocumentContentError("Tệp TXT hoặc Markdown phải được lưu dưới dạng UTF-8.") from exc
    if extension == ".pdf":
        try:
            pages = [(number, (page.extract_text() or "").strip())
                     for number, page in enumerate(PdfReader(io.BytesIO(raw)).pages, 1)]
        except (PdfReadError, ValueError, KeyError, NotImplementedError) as exc:
            raise DocumentContentError("Không thể đọc tệp PDF. Hãy kiểm tra tệp có hợp lệ và không bị khóa.") from exc
        if len("\n".join(text for _, text in pages).strip()) < 30:
            raise DocumentContentError(SCAN_MESSAGE)
        return "\n\n".join(f"[Trang {number}]\n{text}" for number, text in pages if text)
    if extension == ".docx":
        try:
            blocks = []
            for block in Document(io.BytesIO(raw)).iter_inner_content():
                if isinstance(block, Paragraph):
                    if block.text.strip():
                        blocks.append(block.text.strip())
                else:
                    rows = []
                    for row in block.rows:
                        cells = [" ".join(cell.text.split()) for cell in row.cells]
                        if any(cells):
                            rows.append(" | ".join(cells))
                    if rows:
                        blocks.append("\n".join(rows))
        except (BadZipFile, PackageNotFoundError, ValueError, KeyError, XMLSyntaxError) as exc:
            raise DocumentContentError("Không thể đọc tệp DOCX. Hãy lưu lại tài liệu dưới định dạng .docx.") from exc
        return "\n\n".join(blocks)
    raise DocumentContentError("Định dạng tài liệu không được hỗ trợ.")
