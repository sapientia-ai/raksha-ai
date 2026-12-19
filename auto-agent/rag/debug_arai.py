
from playwright.sync_api import sync_playwright
import re

URL = "https://www.araiindia.com/downloads/ais-downloads"

with sync_playwright() as p:

    browser = p.chromium.launch(headless=False)

    context = browser.new_context(
        accept_downloads=True
    )

    page = context.new_page()

    page.goto(URL, wait_until="domcontentloaded")

    page.get_by_text(
        "Published", exact=True
    ).first.click()

    for page_number in range(1, 4):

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

        rows = table.locator("tbody tr")

        rows.first.wait_for(
            state="visible",
            timeout=30000
        )

        page.wait_for_timeout(2000)

        print("\n" + "=" * 80)
        print(f"PAGE {page_number}")
        print(f"TOTAL ROWS: {rows.count()}")
        print("=" * 80)

        for i in range(rows.count()):

            cells = rows.nth(i).locator("td")

            print(f"\nROW {i + 1}")
            print(f"Number of columns: {cells.count()}")

            if cells.count() < 4:
                continue

            ais_code = cells.nth(1).inner_text()
            title = cells.nth(2).inner_text()
            attachment = cells.nth(3)

            print("AIS CODE:", ais_code)
            print("TITLE:", title)

            print("ATTACHMENT HTML:")
            print(attachment.inner_html())

            print("-" * 80)

        if page_number < 3:

            print("\nManually click Next Page in browser.")
            input("Press Enter after the table changes...")

    browser.close()
