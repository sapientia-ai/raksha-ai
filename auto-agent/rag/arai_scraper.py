
"""
ARAI AIS Standards PDF Downloader

Downloads directly linked PDF documents from the ARAI
AIS downloads page for the automotive RAG knowledge base.

Run:
    python rag/arai_scraper.py
"""
import truststore
truststore.inject_into_ssl()


"""
ARAI Automotive Industry Standards (AIS) Scraper.

Downloads PDFs from the AIS table using Playwright.
Supports pagination, metadata, logging and duplicate detection.
"""

import json
import hashlib
import logging
import re
import zipfile
from io import BytesIO

from pathlib import Path
from datetime import datetime, timezone
from playwright.sync_api import sync_playwright
from urllib.parse import urljoin, urlparse, unquote

# ==========================================================
# CONFIGURATION
# ==========================================================

SOURCE_URL = "https://www.araiindia.com/downloads/ais-downloads"

PROJECT_ROOT = Path(__file__).resolve().parents[1]

BASE_DIR = PROJECT_ROOT / "data" / "knowledge_base" / "arai"

PDF_DIR = BASE_DIR / "pdfs"
EXCEL_DIR = BASE_DIR / "excel"
EXCEL_DIR.mkdir(parents=True, exist_ok=True)

WORD_DIR = BASE_DIR / "word"
WORD_DIR.mkdir(parents=True, exist_ok=True)

METADATA_FILE = BASE_DIR / "metadata.json"
LOG_FILE = BASE_DIR / "download.log"

HEADLESS = False
MAX_PAGES = 40
DOWNLOAD_TIMEOUT = 60000
WAIT_TIME = 1500

PDF_DIR.mkdir(parents=True, exist_ok=True)


# ==========================================================
# LOGGING
# ==========================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler()
    ]
)

logger = logging.getLogger(__name__)


# ==========================================================
# METADATA MANAGEMENT
# ==========================================================

def load_metadata():

    if not METADATA_FILE.exists():
        return []

    content = METADATA_FILE.read_text(
        encoding="utf-8"
    ).strip()

    if not content:
        return []

    metadata = json.loads(content)

    if not isinstance(metadata, list):
        raise ValueError("Metadata must be a JSON list")

    return metadata


def save_metadata(metadata):

    temp_file = METADATA_FILE.with_suffix(".tmp")

    temp_file.write_text(
        json.dumps(
            metadata,
            indent=4,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )

    temp_file.replace(METADATA_FILE)


def safe_filename(value):

    value = re.sub(
        r'[<>:"/\\|?*\x00-\x1f]',
        "_",
        value
    )

    value = re.sub(r"\s+", "_", value)

    return value.strip("._")[:100] or "AIS_document"


def calculate_hash(file_path):

    sha256 = hashlib.sha256()

    with open(file_path, "rb") as file:

        for chunk in iter(
            lambda: file.read(8192), b""
        ):
            sha256.update(chunk)

    return sha256.hexdigest()


# ==========================================================
# LOCATE AIS TABLE
# ==========================================================

def get_ais_table(page):

    table = page.locator("table").filter(
        has_text=re.compile(
            r"ATTACHED\s+FILES",
            re.IGNORECASE
        )
    ).first

    table.wait_for(
        state="visible",
        timeout=30000
    )

    return table


def get_page_signature(page):

    table = get_ais_table(page)

    return table.locator("tbody").inner_text()


# ==========================================================
# DOWNLOAD INDIVIDUAL PDF
# ==========================================================

def download_document(page, row, metadata, page_number):

    cells = row.locator("td")

    if cells.count() < 4:
        return "skipped"

    serial_number = cells.nth(0).inner_text().strip()
    ais_code = cells.nth(1).inner_text().strip()
    title = cells.nth(2).inner_text().strip()

    document_key = hashlib.sha256(
        f"{ais_code}|{title}|Published".encode("utf-8")
    ).hexdigest()[:16]

    # Skip previously downloaded documents
    for item in metadata:

        if item.get("document_key") == document_key:

            existing_file = (
                BASE_DIR
                / item.get("folder", "pdfs")
                / item["filename"]
            )

            if existing_file.exists():

                logger.info(
                    "Already downloaded: %s", ais_code
                )

                return "skipped"

    logger.info("Downloading: %s | %s", ais_code, title)

    attachment_cell = cells.nth(3)

    response = None
    temp_path = None

    try:

        # ==========================================
        # EXTRACT ACTUAL ATTACHMENT URL
        # ==========================================

        attachment_link = attachment_cell.locator(
            "a[href]"
        ).first

        attachment_link.wait_for(
            state="attached",
            timeout=5000
        )

        href = attachment_link.get_attribute("href")

        if not href:
            raise ValueError("Attachment URL is missing")

        download_url = urljoin(page.url, href)

        parsed_url = urlparse(download_url)

        if (
            parsed_url.scheme != "https"
            or parsed_url.hostname not in {
                "hmr.araiindia.com",
                "www.araiindia.com",
                "araiindia.com"
            }
        ):
            raise ValueError(
                f"Untrusted attachment URL: {download_url}"
            )

        original_filename = unquote(
            Path(parsed_url.path).name
        )

        extension = Path(
            original_filename
        ).suffix.lower()

        logger.info("Attachment URL: %s", download_url)
        logger.info("Original file: %s", original_filename)

        # ==========================================
        # DOWNLOAD DIRECTLY
        # ==========================================

        response = page.context.request.get(
            download_url,
            timeout=DOWNLOAD_TIMEOUT,
            headers={
                "Referer": page.url
            },
            max_redirects=0
        )

        if not response.ok:

            raise RuntimeError(
                f"HTTP error: {response.status}"
            )

        file_content = response.body()

        if not file_content:
            raise ValueError("Empty attachment")
        
# ==========================================
# IDENTIFY AND VALIDATE FILE FORMAT
# ==========================================

        if file_content.startswith(b"%PDF-"):

            extension = ".pdf"
            target_dir = PDF_DIR
            folder = "pdfs"
            file_type = "PDF"

        elif extension in {".xlsx", ".docx"}:

            # Modern Microsoft Office files are ZIP containers
            if not zipfile.is_zipfile(BytesIO(file_content)):
                raise ValueError("Invalid Microsoft Office file")

            with zipfile.ZipFile(BytesIO(file_content)) as archive:
                contents = set(archive.namelist())

            if (
                extension == ".xlsx"
                and "xl/workbook.xml" in contents
            ):

                target_dir = EXCEL_DIR
                folder = "excel"
                file_type = "Excel"

            elif (
                extension == ".docx"
                and "word/document.xml" in contents
            ):

                target_dir = WORD_DIR
                folder = "word"
                file_type = "Word"

            else:

                raise ValueError(
                    f"Invalid Office document: {original_filename}"
                )

        elif (
            extension == ".xls"
            and file_content.startswith(
                b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
            )
        ):

            target_dir = EXCEL_DIR
            folder = "excel"
            file_type = "Excel"

        elif (
            extension == ".doc"
            and file_content.startswith(
                b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
            )
        ):

            target_dir = WORD_DIR
            folder = "word"
            file_type = "Word"

        else:

            raise ValueError(
                f"Unsupported or invalid file: {original_filename}"
            )


        # ==========================================
        # DUPLICATE DETECTION
        # ==========================================

        file_hash = hashlib.sha256(
            file_content
        ).hexdigest()

        for item in metadata:

            if item.get("sha256") == file_hash:

                existing_file = (
                    BASE_DIR
                    / item.get("folder", "pdfs")
                    / item["filename"]
                )

                if existing_file.exists():

                    logger.info(
                        "Duplicate document: %s",
                        ais_code
                    )

                    return "duplicate"

        # ==========================================
        # SAVE FILE
        # ==========================================

        filename = (
            f"{safe_filename(ais_code)}_"
            f"{document_key}{extension}"
        )

        final_path = target_dir / filename
        temp_path = target_dir / f"{filename}.part"

        temp_path.write_bytes(file_content)
        temp_path.replace(final_path)

        # ==========================================
        # SAVE METADATA
        # ==========================================

        record = {
            "document_id": file_hash[:16],
            "document_key": document_key,
            "serial_number": serial_number,
            "ais_code": ais_code,
            "title": title,
            "filename": filename,
            "original_filename": original_filename,
            "folder": folder,
            "file_type": file_type,
            "file_extension": extension,
            "source": "ARAI",
            "source_page": SOURCE_URL,
            "download_url": download_url,
            "document_type": "Automotive Industry Standard",
            "publication_status": "Published",
            "jurisdiction": "India",
            "domain": "Automotive",
            "page_number": page_number,
            "sha256": file_hash,
            "file_size_bytes": final_path.stat().st_size,
            "downloaded_at": datetime.now(
                timezone.utc
            ).isoformat()
        }

        metadata.append(record)
        save_metadata(metadata)

        logger.info(
            "Saved %s: %s",
            file_type,
            filename
        )

        return "downloaded"

    except Exception as error:

        logger.error(
            "Download failed for %s: %s",
            ais_code,
            error
        )

        return "failed"

    finally:

        if response is not None:
            response.dispose()

        if temp_path is not None:
            temp_path.unlink(missing_ok=True)



# ==========================================================
# PAGINATION
# ==========================================================

def go_to_next_page(page):

    selectors = [
        "button[aria-label='Next page']",
        "button[aria-label='Next']",
        "a[aria-label='Next page']",
        "a[aria-label='Next']",
        "button[title='Next page']",
        "button[title='Next']",
        "a[rel='next']",
        ".pagination .next button",
        ".pagination .next a",
        "button:has-text('Next')",
        "a:has-text('Next')"
    ]

    for selector in selectors:

        candidates = page.locator(selector)

        for index in range(candidates.count()):

            button = candidates.nth(index)

            if not button.is_visible():
                continue

            if not button.is_enabled():
                continue

            if button.get_attribute(
                "aria-disabled"
            ) == "true":
                continue

            disabled_parent = button.locator(
                "xpath=ancestor-or-self::*"
                "[contains(concat(' ', "
                "normalize-space(@class), ' '), "
                "' disabled ')]"
            )

            if disabled_parent.count() > 0:
                continue

            old_signature = get_page_signature(page)

            button.scroll_into_view_if_needed()

            button.click()

            # Wait for table content to change.
            for _ in range(30):

                page.wait_for_timeout(500)

                new_signature = get_page_signature(page)

                if (
                    new_signature.strip()
                    and new_signature != old_signature
                ):

                    logger.info(
                        "Successfully navigated to next page"
                    )

                    return True

            logger.warning(
                "Pagination clicked but table did not change"
            )

            return False

    logger.info(
        "No enabled Next button found"
    )

    return False


# ==========================================================
# MAIN SCRAPER
# ==========================================================

def main():

    metadata = load_metadata()

    stats = {
        "downloaded": 0,
        "skipped": 0,
        "duplicate": 0,
        "failed": 0
    }

    visited_pages = set()

    with sync_playwright() as playwright:

        browser = playwright.chromium.launch(
            headless=HEADLESS
        )

        context = browser.new_context(
            accept_downloads=True,
            ignore_https_errors=False
        )

        page = context.new_page()

        try:

            logger.info("Opening ARAI website")

            page.goto(
                SOURCE_URL,
                wait_until="domcontentloaded",
                timeout=60000
            )

            # Select Published standards.
            published_tab = page.get_by_text(
                "Published",
                exact=True
            ).first

            published_tab.wait_for(
                state="visible",
                timeout=30000
            )

            published_tab.click()

            page.wait_for_timeout(WAIT_TIME)

            page_number = 1

            while page_number <= MAX_PAGES:

                table = get_ais_table(page)

                signature = get_page_signature(page)

                if signature in visited_pages:

                    logger.warning(
                        "Repeated page detected. Stopping."
                    )

                    break

                visited_pages.add(signature)

                rows = table.locator("tbody tr")

                row_count = rows.count()

                logger.info(
                    "Page %s | Found %s rows",
                    page_number,
                    row_count
                )

                for index in range(row_count):

                    row = rows.nth(index)

                    result = download_document(
                        page,
                        row,
                        metadata,
                        page_number
                    )

                    stats[result] += 1

                    # Avoid excessive server requests.
                    page.wait_for_timeout(WAIT_TIME)

                if not go_to_next_page(page):
                    break

                page_number += 1

            if page_number > MAX_PAGES:

                logger.warning(
                    "Maximum page limit reached"
                )

        except Exception:

            logger.exception("Scraper execution failed")

            page.screenshot(
                path=str(BASE_DIR / "error.png")
            )

            raise

        finally:

            context.close()
            browser.close()

    print("\n" + "=" * 50)
    print("ARAI DOWNLOAD SUMMARY")
    print("=" * 50)

    for key, value in stats.items():

        print(f"{key.capitalize():15}: {value}")

    print(f"Pages visited  : {len(visited_pages)}")
    print(f"PDF directory  : {PDF_DIR}")
    print(f"Metadata file  : {METADATA_FILE}")


if __name__ == "__main__":

    main()
