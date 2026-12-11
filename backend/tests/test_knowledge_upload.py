import io

import pytest
from docx import Document
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from conftest import auth


def upload(client, headers, name, data):
    return client.post("/api/knowledge/upload", headers=headers, files={"file": (name, data)})


def chunks(client, headers, name):
    response = client.get(f"/api/knowledge/documents/{name}/chunks", headers=headers)
    assert response.status_code == 200
    return [item["content"] for item in response.json()]


def make_pdf(*texts: str) -> bytes:
    writer = PdfWriter()
    for text in texts:
        page = writer.add_blank_page(width=595, height=842)
        if text:
            font = DictionaryObject({
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            })
            page[NameObject("/Resources")] = DictionaryObject({
                NameObject("/Font"): DictionaryObject({NameObject("/F1"): font}),
            })
            stream = DecodedStreamObject()
            stream.set_data(f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("ascii"))
            page.replace_contents(stream)
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


@pytest.mark.parametrize(("name", "encoding"), [("upload-note.md", "utf-8"), ("upload-note.txt", "utf-8-sig")])
def test_upload_text_formats(client, name, encoding):
    headers = auth(client, "ai_engineer")
    text = "# Chính sách pin\nQuy trình thay pin cho thiết bị đang trong kỳ bảo hành."
    response = upload(client, headers, name, text.encode(encoding))
    assert response.status_code == 200, response.text
    [content] = chunks(client, headers, name)
    assert "Quy trình thay pin" in content and "\ufeff" not in content
    assert ("# Chính sách pin" in content) == name.endswith(".txt")


def test_upload_docx_keeps_paragraphs_and_table_rows(client, tmp_path):
    headers = auth(client, "ai_engineer")
    file = tmp_path / "upload-price.docx"
    document = Document()
    document.add_paragraph("Bảng giá thiết bị doanh nghiệp.")
    table = document.add_table(rows=2, cols=2)
    for row, values in zip(table.rows, [("Sản phẩm", "Đơn giá"), ("Hub Ugreen", "1.150.000 ₫")]):
        for cell, value in zip(row.cells, values):
            cell.text = value
    document.add_paragraph("Áp dụng cho đơn hàng tháng này.")
    document.save(file)
    response = upload(client, headers, file.name, file.read_bytes())
    assert response.status_code == 200, response.text
    assert chunks(client, headers, file.name) == [
        "Bảng giá thiết bị doanh nghiệp.",
        "Sản phẩm | Đơn giá\nHub Ugreen | 1.150.000 ₫",
        "Áp dụng cho đơn hàng tháng này.",
    ]
    found = client.post("/api/knowledge/playground", headers=headers, json={"query": "Hub Ugreen đơn giá"})
    assert any(row["source_file"] == file.name and "1.150.000" in row["content"] for row in found.json())


def test_upload_digital_pdf_keeps_original_page_numbers(client):
    headers = auth(client, "ai_engineer")
    name = "upload-policy.pdf"
    data = make_pdf("Laptop warranty applies for twelve months from purchase.", "",
                    "Extended support is available for approved business clients.")
    response = upload(client, headers, name, data)
    assert response.status_code == 200, response.text
    assert chunks(client, headers, name) == [
        "[Trang 1]\nLaptop warranty applies for twelve months from purchase.",
        "[Trang 3]\nExtended support is available for approved business clients.",
    ]


@pytest.mark.parametrize("text", ["", "Only a short header"])
def test_upload_pdf_without_enough_text_rejected(client, text):
    headers = auth(client, "ai_engineer")
    name = "upload-scan.pdf"
    response = upload(client, headers, name, make_pdf(text))
    assert response.status_code == 422
    assert response.json()["detail"] == (
        "Tài liệu PDF có vẻ là bản scan dạng ảnh (không có lớp văn bản). "
        "Hệ thống hiện hỗ trợ PDF số hóa, DOCX, MD và TXT."
    )
    assert chunks(client, headers, name) == []
    assert not (client.app.state.config.knowledge_path / name).exists()


def test_upload_legacy_doc_rejected(client):
    response = upload(client, auth(client, "ai_engineer"), "legacy.DOC", b"old Word")
    assert response.status_code == 400
    assert ".docx" in response.json()["detail"]


def test_upload_oversize_rejected(client):
    response = upload(client, auth(client, "ai_engineer"), "oversize.txt", b"x" * (10 * 1024 * 1024 + 1))
    assert response.status_code == 413
    assert "10 MB" in response.json()["detail"]
