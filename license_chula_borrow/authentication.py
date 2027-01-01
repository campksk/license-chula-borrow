"""License Portal and Microsoft SSO authentication."""

from urllib.parse import urlparse

from .config import Settings


MICROSOFT_AUTH_HOSTS = frozenset({"login.microsoftonline.com"})
PORTAL_HOST = "licenseportal.it.chula.ac.th"


def is_https_host(url: str, expected_host: str) -> bool:
    """Require HTTPS and an exact hostname match; reject lookalike domains."""
    try:
        parsed = urlparse(url)
        port = parsed.port
    except ValueError:
        return False

    return (
        parsed.scheme.lower() == "https"
        and (parsed.hostname or "").lower() == expected_host
        and port in (None, 443)
        and parsed.username is None
        and parsed.password is None
    )


def is_microsoft_sign_in_page(url: str) -> bool:
    return any(is_https_host(url, host) for host in MICROSOFT_AUTH_HOSTS)


def is_portal_page(url: str) -> bool:
    return is_https_host(url, PORTAL_HOST)


def login(driver, settings: Settings) -> None:
    """Submit portal credentials, handle Microsoft password, MFA, and SSO prompt."""
    from selenium.common.exceptions import TimeoutException
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support import expected_conditions as EC
    from selenium.webdriver.support.ui import WebDriverWait

    if not settings.username or not settings.password:
        raise RuntimeError("USERNAME and PASSWORD must be configured in .env.")

    print(">>> Opening the original License Portal login...")
    driver.get(settings.login_url)

    portal_wait = WebDriverWait(driver, 20)
    username_input = portal_wait.until(
        EC.presence_of_element_located((By.ID, "UserName"))
    )
    password_input = portal_wait.until(
        EC.presence_of_element_located((By.ID, "Password"))
    )
    username_input.clear()
    username_input.send_keys(settings.username)
    password_input.clear()
    password_input.send_keys(settings.password)

    submit_button = portal_wait.until(
        EC.element_to_be_clickable((By.XPATH, "//button[@type='submit']"))
    )
    submit_button.click()
    print(">>> Portal sign-in submitted; waiting for Microsoft SSO...")

    auth_wait = WebDriverWait(driver, settings.auth_wait_seconds)

    def returned_to_portal(current_driver):
        return is_portal_page(current_driver.current_url)

    def visible_microsoft_password(current_driver):
        if not is_microsoft_sign_in_page(current_driver.current_url):
            return False

        for locator in (
            (By.ID, "i0118"),
            (By.NAME, "passwd"),
            (By.CSS_SELECTOR, "input[type='password']"),
        ):
            for element in current_driver.find_elements(*locator):
                try:
                    if element.is_displayed() and element.is_enabled():
                        return element
                except Exception:
                    continue
        return False

    def stay_signed_in_prompt(current_driver):
        if not is_microsoft_sign_in_page(current_driver.current_url):
            return False
        try:
            page_text = current_driver.find_element(By.TAG_NAME, "body").text.lower()
            if "stay signed in" not in page_text:
                return False
            yes_button = current_driver.find_elements(By.ID, "idSIButton9")
            no_button = current_driver.find_elements(By.ID, "idBtn_Back")
            return bool(
                yes_button
                and no_button
                and yes_button[0].is_displayed()
                and no_button[0].is_displayed()
            )
        except Exception:
            return False

    try:
        first_step = auth_wait.until(
            lambda current_driver: visible_microsoft_password(current_driver)
            or returned_to_portal(current_driver)
        )

        if first_step is not True:
            print(">>> Microsoft password prompt detected; using PASSWORD from .env.")
            first_step.clear()
            first_step.send_keys(settings.password)

            microsoft_submit = WebDriverWait(driver, 20).until(
                EC.element_to_be_clickable((By.ID, "idSIButton9"))
            )
            microsoft_submit.click()

        print(">>> Complete any Microsoft MFA / verification in the browser window.")
        next_step = auth_wait.until(
            lambda current_driver: stay_signed_in_prompt(current_driver)
            or returned_to_portal(current_driver)
        )

        if next_step is True and stay_signed_in_prompt(driver):
            if settings.stay_signed_in == "manual":
                print(">>> Choose Stay signed in? manually in the browser window.")
                auth_wait.until(returned_to_portal)
            else:
                button_id = (
                    "idSIButton9" if settings.stay_signed_in == "yes" else "idBtn_Back"
                )
                choice_button = WebDriverWait(driver, 20).until(
                    EC.element_to_be_clickable((By.ID, button_id))
                )
                print(
                    ">>> Microsoft Stay signed in? choice: {}".format(
                        settings.stay_signed_in.upper()
                    )
                )
                choice_button.click()
                auth_wait.until(returned_to_portal)

        driver.get(settings.borrow_url)
        auth_wait.until(
            EC.presence_of_element_located((By.ID, "ProgramLicenseID"))
        )
    except TimeoutException as exc:
        raise TimeoutError(
            "Microsoft SSO was not completed or the protected Borrow page did not "
            "become available within {} seconds. Current URL: {}".format(
                settings.auth_wait_seconds, driver.current_url
            )
        ) from exc

    print(">>> Portal login and Microsoft SSO succeeded; Borrow page is ready.")
