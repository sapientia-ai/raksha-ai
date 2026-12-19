
"""
Multi-format document loader for the ARAI knowledge base.

Supported formats:
    PDF, DOCX, XLSX, XLS

Converts source documents into LangChain Document objects
while preserving source metadata.
"""

import json
import logging

from pathlib import Path

import fitz
import openpyxl
import xlrd

from docx import Document as WordDocument
from langchain_core.documents import Document


# ==========================================================
# CONFIGURATION
# ==========================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

BASE_DIR = (
    PROJECT_ROOT / "data" / "knowledge_base" / "arai"
)

METADATA_FILE = BASE_DIR / "metadata.json"

OUTPUT_DIR = PROJECT_ROOT / "data" / "processed"

OUTPUT_FILE = OUTPUT_DIR / "arai_documents.jsonl"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


# ==========================================================
# LOGGING
# ==========================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger(__name__)


# ==========================================================
# LOAD SOURCE METADATA
# ==========================================================

def load_metadata():

    if not METADATA_FILE.exists():

        raise FileNotFoundError(
            f"Metadata not found: {METADATA_FILE}"
        )

    with open(
        METADATA_FILE, "r", encoding="utf-8"
    ) as file:

        metadata = json.load(file)

    if not isinstance(metadata, list):
        raise ValueError("Expected a metadata list")

    return metadata


# ==========================================================
# COMMON METADATA
# ==========================================================

def build_metadata(record):

    return {
        "document_id": record.get("document_id", ""),
        "ais_code": record.get("ais_code", ""),
        "title": record.get("title", ""),
        "source": record.get("source", "ARAI"),
        "source_url": record.get(
            "download_url",
            record.get("source_url", "")
        ),
        "source_page": record.get("source_page", ""),
        "filename": record.get("filename", ""),
        "sha256": record.get("sha256", ""),
        "jurisdiction": record.get(
            "jurisdiction", "India"
        ),
        "domain": record.get("domain", "Automotive"),
        "publication_status": record.get(
            "publication_status", "Unknown"
        ),
        "document_type": record.get(
            "document_type",
            "Automotive Industry Standard"
        )
    }


# ==========================================================
# PDF LOADER
# ==========================================================

def load_pdf(file_path, metadata):

    documents = []

    with fitz.open(file_path) as pdf:

        for page_index, page in enumerate(pdf):

            text = page.get_text(
                "text", sort=True
            ).strip()

            if not text:

                logger.warning(
                    "Empty or scanned page: %s | Page %s",
                    file_path.name,
                    page_index + 1
                )

                continue

            documents.append(
                Document(
                    page_content=text,
                    metadata={
                        **metadata,
                        "file_type": "PDF",
                        "page_number": page_index + 1
                    }
                )
            )

    return documents


# ==========================================================
# WORD LOADER
# ==========================================================

def load_word(file_path, metadata):

    word = WordDocument(file_path)

    documents = []

    paragraphs = [
        paragraph.text.strip()
        for paragraph in word.paragraphs
        if paragraph.text.strip()
    ]

    if paragraphs:

        documents.append(
            Document(
                page_content="\n".join(paragraphs),
                metadata={
                    **metadata,
                    "file_type": "Word",
                    "section_type": "paragraphs"
                }
            )
        )

    # Extract technical specification tables separately
    for table_index, table in enumerate(word.tables):

        rows = []

        for row in table.rows:

            values = [
                cell.text.strip().replace("\n", " ")
                for cell in row.cells
            ]

            if any(values):
                rows.append(" | ".join(values))

        if rows:

            documents.append(
                Document(
                    page_content="\n".join(rows),
                    metadata={
                        **metadata,
                        "file_type": "Word",
                        "section_type": "table",
                        "table_number": table_index + 1
                    }
                )
            )

    return documents


# ==========================================================
# EXCEL XLSX LOADER
# ==========================================================

def load_xlsx(file_path, metadata):

    documents = []

    workbook = openpyxl.load_workbook(
        file_path,
        read_only=True,
        data_only=True
    )

    try:

        for sheet in workbook.worksheets:

            rows = []

            for row_number, row in enumerate(
                sheet.iter_rows(values_only=True),
                start=1
            ):

                values = [
                    str(value).strip()
                    if value is not None
                    else ""
                    for value in row
                ]

                if any(values):

                    rows.append(
                        f"Row {row_number}: "
                        + " | ".join(values)
                    )

            if rows:

                documents.append(
                    Document(
                        page_content="\n".join(rows),
                        metadata={
                            **metadata,
                            "file_type": "Excel",
                            "sheet_name": sheet.title
                        }
                    )
                )

    finally:

        workbook.close()

    return documents


# ==========================================================
# LEGACY EXCEL XLS LOADER
# ==========================================================

def load_xls(file_path, metadata):

    documents = []

    workbook = xlrd.open_workbook(
        str(file_path),
        on_demand=True
    )

    try:

        for sheet in workbook.sheets():

            rows = []

            for row_index in range(sheet.nrows):

                values = [
                    str(value).strip()
                    for value in sheet.row_values(row_index)
                ]

                if any(values):

                    rows.append(
                        f"Row {row_index + 1}: "
                        + " | ".join(values)
                    )

            if rows:

                documents.append(
                    Document(
                        page_content="\n".join(rows),
                        metadata={
                            **metadata,
                            "file_type": "Excel",
                            "sheet_name": sheet.name
                        }
                    )
                )

    finally:

        workbook.release_resources()

    return documents


# ==========================================================
# DOCUMENT ROUTING
# ==========================================================

def load_document(file_path, metadata):

    extension = file_path.suffix.lower()

    loaders = {
        ".pdf": load_pdf,
        ".docx": load_word,
        ".xlsx": load_xlsx,
        ".xls": load_xls
    }

    loader = loaders.get(extension)

    if loader is None:

        raise ValueError(
            f"Unsupported format: {extension}"
        )

    return loader(file_path, metadata)


# ==========================================================
# LOAD ENTIRE KNOWLEDGE BASE
# ==========================================================


def load_knowledge_base(limit=None, test_mode=False):

    records = load_metadata()

    # Select sample files for testing
    if test_mode:

        sample_records = []

        for extension in [".pdf", ".docx", ".xlsx", ".xls"]:

            matching_records = [
                record for record in records
                if Path(record["filename"]).suffix.lower()
                == extension
            ]

            selected = matching_records[:2]

            sample_records.extend(selected)

            logger.info(
                "Format: %s | Available: %s | Selected: %s",
                extension,
                len(matching_records),
                len(selected)
            )

        records = sample_records

    elif limit is not None:

        records = records[:limit]

    # Initialize document collection and statistics
    all_documents = []

    stats = {
        "total_files": len(records),
        "loaded_files": 0,
        "failed_files": 0,
        "empty_files": 0,
        "document_units": 0
    }

    # Process selected documents
    for record in records:

        try:

            folder = record.get("folder", "pdfs")

            file_path = (
                BASE_DIR / folder / record["filename"]
            ).resolve()

            # Validate local file path
            if not file_path.is_relative_to(
                BASE_DIR.resolve()
            ):
                raise ValueError("Invalid source file path")

            if not file_path.is_file():
                raise FileNotFoundError(file_path)

            logger.info(
                "Loading: %s",
                file_path.name
            )

            metadata = build_metadata(record)

            documents = load_document(
                file_path, metadata
            )

            if not documents:

                stats["empty_files"] += 1

                logger.warning(
                    "No text extracted: %s",
                    file_path.name
                )

                continue

            all_documents.extend(documents)

            stats["loaded_files"] += 1

            logger.info(
                "Extracted %s document units",
                len(documents)
            )

        except Exception as error:

            stats["failed_files"] += 1

            logger.error(
                "Failed to load %s: %s",
                record.get("filename", "Unknown"),
                error
            )

    stats["document_units"] = len(all_documents)

    return all_documents, stats


# ==========================================================
# SAVE EXTRACTED DOCUMENTS
# ==========================================================

def save_documents(documents):

    temp_file = OUTPUT_FILE.with_suffix(".tmp")

    with open(
        temp_file, "w", encoding="utf-8"
    ) as file:

        for document in documents:

            record = {
                "page_content": document.page_content,
                "metadata": document.metadata
            }

            file.write(
                json.dumps(
                    record,
                    ensure_ascii=False
                ) + "\n"
            )

    temp_file.replace(OUTPUT_FILE)

    logger.info(
        "Extracted documents saved to: %s",
        OUTPUT_FILE
    )


# ==========================================================
# MAIN
# ==========================================================

def main():

    # Initially test with the first five files ( test_mode=True))
    documents, stats = load_knowledge_base(test_mode=False)

    save_documents(documents)

    print("\n" + "=" * 60)
    print("DOCUMENT INGESTION SUMMARY")
    print("=" * 60)

    for key, value in stats.items():

        print(f"{key:25}: {value}")

    if documents:

        print("\nSAMPLE EXTRACTED DOCUMENT")
        print("-" * 60)

        print(documents[0].page_content[:1000])

        print("\nMETADATA:")

        print(
            json.dumps(
                documents[0].metadata,
                indent=4
            )
        )


if __name__ == "__main__":

    main()
