"""Exercise the production PDF readers with real PDF streams and page numbers."""

from pathlib import Path

import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app.api.demo.demo_pipeline import extract_text_from_file
from app.modules.core.documents.document_processing import DocumentProcessor
from app.modules.core.documents.loaders.pdf_loader import PDFLoader


@pytest.mark.asyncio
async def test_real_pdf_preserves_text_and_original_page_numbers(tmp_path: Path) -> None:
    labels = ["Shipping fee 5000 KRW", "", "Approval within 3 days"]
    path = tmp_path / "terms.pdf"
    writer = PdfWriter()
    for label in labels:
        page = writer.add_blank_page(width=300, height=200)
        if not label:
            continue
        font = DictionaryObject({
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        })
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})
        })
        contents = DecodedStreamObject()
        contents.set_data(f"BT /F1 12 Tf 30 90 Td ({label}) Tj ET".encode("ascii"))
        page[NameObject("/Contents")] = contents
    with path.open("wb") as stream:
        writer.write(stream)

    pages = await PDFLoader().load(path)
    assert [page.page_content for page in pages] == labels
    assert [page.metadata["page_number"] for page in pages] == [1, 2, 3]
    assert pages[1].metadata["scanned_page"] is True
    assert "no_extractable_text" in pages[1].metadata["extraction_warnings"]

    indexed = await DocumentProcessor({})._load_pdf(path)
    assert [doc.metadata["page_number"] for doc in indexed] == [1, 3]
    assert [doc.page_content.strip() for doc in indexed] == [labels[0], labels[2]]
    demo = await extract_text_from_file(str(path), "pdf")
    assert [line.strip() for line in demo.splitlines() if line.strip()] == [labels[0], labels[2]]


@pytest.mark.asyncio
async def test_invalid_pdf_does_not_return_empty_success(tmp_path: Path) -> None:
    path = tmp_path / "invalid.pdf"
    path.write_bytes(b"plain text")
    with pytest.raises(ValueError, match="Failed to load PDF file"):
        await PDFLoader().load(path)
