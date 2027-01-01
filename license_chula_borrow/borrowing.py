"""Software license borrowing operations."""

from datetime import date, timedelta
from urllib.parse import parse_qs, urlparse

from .authentication import PORTAL_HOST
from .config import Settings


def is_borrow_success_url(url: str) -> bool:
    """Validate the portal success route without comparing an encoded full URL."""
    try:
        parsed = urlparse(url)
        port = parsed.port
    except ValueError:
        return False

    query = parse_qs(parsed.query)
    return (
        parsed.scheme.lower() == "https"
        and (parsed.hostname or "").lower() == PORTAL_HOST
        and port in (None, 443)
        and parsed.path == "/Home/Index"
        and query.get("code") == ["Success"]
    )


def borrow_software(
    driver,
    wait,
    settings: Settings,
    software_id: str,
    duration_day: int,
) -> bool:
    """Borrow one software license for an inclusive range of calendar dates."""
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support import expected_conditions as EC
    from selenium.webdriver.support.ui import Select

    if duration_day < 1:
        raise ValueError("duration_day must be greater than zero.")

    print(
        ">>> Loading borrow page for software ID: {} ({} day(s))".format(
            software_id, duration_day
        )
    )
    driver.get(settings.borrow_url)
    wait.until(EC.presence_of_element_located((By.ID, "ProgramLicenseID")))

    software_select = Select(driver.find_element(By.ID, "ProgramLicenseID"))
    software_select.select_by_value(str(software_id))

    start_date = date.today()
    end_date = start_date + timedelta(days=duration_day - 1)
    start_text = start_date.strftime("%d/%m/%Y")
    end_text = end_date.strftime("%d/%m/%Y")
    print(">>> Borrow dates: {} - {}".format(start_text, end_text))

    for element_id, value in (
        ("BorrowDateStr", start_text),
        ("ExpiryDateStr", end_text),
    ):
        date_input = driver.find_element(By.ID, element_id)
        driver.execute_script(
            """
            arguments[0].removeAttribute('readonly');
            arguments[0].value = arguments[1];
            arguments[0].dispatchEvent(new Event('input', { bubbles: true }));
            arguments[0].dispatchEvent(new Event('change', { bubbles: true }));
            """,
            date_input,
            value,
        )

    submit_button = wait.until(
        EC.element_to_be_clickable((By.XPATH, "//button[@type='submit']"))
    )
    driver.execute_script(
        "arguments[0].scrollIntoView({block: 'center'});",
        submit_button,
    )
    submit_button.click()

    wait.until(lambda current_driver: is_borrow_success_url(current_driver.current_url))
    print(">>> Borrow success! (software ID: {})".format(software_id))
    return True
