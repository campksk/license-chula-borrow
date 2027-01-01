import time
import json
import platform
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, date, timedelta
from dotenv import load_dotenv
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support.ui import Select
from selenium.webdriver.support import expected_conditions as EC

base_dir = os.path.dirname(os.path.abspath(__file__))
env_file_path = os.path.join(base_dir, ".env")
STATE_FILE = os.path.join(base_dir, "renew_state.json")

# --dev = leave the visible Chrome window open after a one-shot run.
# --loop / RUN_FOREVER=1 = keep running and auto-renew (see run_forever()).
DEV_MODE = "--dev" in sys.argv

if os.path.exists(env_file_path):
    print(f">>> 📂 Found .env file")
    load_dotenv(dotenv_path=env_file_path, override=True)
else:
    print(f"!!! ❌ Not found .env file, Plese check your .env file")
    sys.exit(1)

LOGIN_URL = "https://licenseportal.it.chula.ac.th"
BORROW_URL = "https://licenseportal.it.chula.ac.th/Home/Borrow"
SUCCESS_URL = "https://licenseportal.it.chula.ac.th/Home/Index?code=Success&msg=%E0%B8%9A%E0%B8%B1%E0%B8%99%E0%B8%97%E0%B8%B6%E0%B8%81%E0%B8%82%E0%B9%89%E0%B8%AD%E0%B8%A1%E0%B8%B9%E0%B8%A5%E0%B8%AA%E0%B8%B3%E0%B9%80%E0%B8%A3%E0%B9%87%E0%B8%88"

_profile_dir = os.getenv("CHROME_PROFILE_DIR")
if _profile_dir:
    CHROME_PROFILE_DIR = os.path.abspath(
        _profile_dir if os.path.isabs(_profile_dir) else os.path.join(base_dir, _profile_dir)
    )
else:
    CHROME_PROFILE_DIR = os.path.join(
        os.path.expanduser("~"), ".license-chula-borrow", "chrome_profile"
    )
AUTH_WAIT_SECONDS = int(os.getenv("AUTH_WAIT_SECONDS", "600"))
CHROME_HEADLESS = os.getenv("CHROME_HEADLESS", "auto").strip().lower()
if CHROME_HEADLESS not in ("auto", "yes", "no"):
    raise ValueError("CHROME_HEADLESS must be one of: auto, yes, no")
CHROME_BINARY = os.getenv("CHROME_BINARY")
CHROMEDRIVER_PATH = os.getenv("CHROMEDRIVER_PATH")
STAY_SIGNED_IN = os.getenv("STAY_SIGNED_IN", "yes").strip().lower()
if STAY_SIGNED_IN not in ("yes", "no", "manual"):
    raise ValueError("STAY_SIGNED_IN must be one of: yes, no, manual")
RUN_FOREVER = "--loop" in sys.argv or os.getenv("RUN_FOREVER", "").lower() in ("1", "true", "yes")
USERNAME = os.getenv("USERNAME")
PASSWORD = os.getenv("PASSWORD")

# ---- Software list & per-item duration -------------------------------------
# Support multiple software IDs, each with its own duration:
#   SOFTWARE_ID=101:7,102:14,103
# Format per item is "<software_id>" or "<software_id>:<duration_days>".
# If duration is omitted for an item, falls back to DURATION_DAY below.
DURATION_DAY = os.getenv("DURATION_DAY")
DURATION_DAY = int(DURATION_DAY) if DURATION_DAY else None

TARGET_SOFTWARE_ITEMS = []  # list of (software_id, duration_day)
for raw in os.getenv("SOFTWARE_ID", "").split(","):
    raw = raw.strip()
    if not raw:
        continue
    if ":" in raw:
        sw_id, sw_duration = raw.split(":", 1)
        sw_id = sw_id.strip()
        sw_duration = int(sw_duration.strip())
    else:
        sw_id = raw
        sw_duration = DURATION_DAY
    if sw_duration is None:
        print(f"!!! ❌ No duration set for software ID {sw_id} (and no default DURATION_DAY in .env)")
        sys.exit(1)
    TARGET_SOFTWARE_ITEMS.append((sw_id, sw_duration))

if not TARGET_SOFTWARE_ITEMS:
    print("!!! ❌ SOFTWARE_ID is empty, please check your .env file")
    sys.exit(1)

# ---- Auto-renew settings ----------------------------------------------------
# How many days BEFORE the expiry date to renew (0 = renew exactly on the expiry
# date itself, as soon as that date arrives — time of day is ignored).
RENEW_BEFORE_DAY = int(os.getenv("RENEW_BEFORE_DAY", "0"))
# If a renewal attempt fails, retry after this many hours instead of waiting until next midnight.
RETRY_AFTER_HOUR = float(os.getenv("RETRY_AFTER_HOUR", "1"))


def load_state():
    """next_renew_date is stored per software as a plain DATE (no time-of-day)."""
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                raw = json.load(f)
            return {sw_id: date.fromisoformat(d) for sw_id, d in raw.items()}
        except Exception as e:
            print(f"!!! ⚠️ Could not read state file, starting fresh: {e}")
    return {}


def save_state(state):
    try:
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump({sw_id: d.isoformat() for sw_id, d in state.items()}, f, indent=2)
    except Exception as e:
        print(f"!!! ⚠️ Could not save state file: {e}")


def _resolve_executable(configured_path, command_names, fallback_paths, label):
    """Resolve a browser or driver executable without assuming one distro path."""
    if configured_path:
        resolved = shutil.which(configured_path) or configured_path
        if os.path.isfile(resolved) and os.access(resolved, os.X_OK):
            return os.path.abspath(resolved)
        raise FileNotFoundError(
            f"{label} configured by environment variable was not executable: {configured_path}"
        )

    for command in command_names:
        resolved = shutil.which(command)
        if resolved:
            return os.path.abspath(resolved)

    for candidate in fallback_paths:
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate

    raise FileNotFoundError(
        f"Could not find {label}. Set the corresponding environment variable "
        "or install the executable using your OS package manager."
    )


def _get_binary_version(executable):
    try:
        result = subprocess.run(
            [executable, "--version"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        return (result.stdout or result.stderr).strip()
    except Exception as exc:
        return f"unavailable ({exc})"


def _major_version(version_text):
    match = re.search(r"\b(\d+)\.", version_text)
    return match.group(1) if match else None


def get_driver():
    system_name = platform.system()
    machine = platform.machine()
    print(f">>> 🖥️ OS System: {system_name} ({machine})")

    if CHROME_HEADLESS == "auto":
        headless = (
            system_name != "Windows"
            and not os.getenv("DISPLAY")
            and not os.getenv("WAYLAND_DISPLAY")
        )
    else:
        headless = CHROME_HEADLESS == "yes"

    if headless:
        print(">>> 🌐 Chrome mode: headless")
        if system_name != "Windows" and not os.getenv("DISPLAY") and not os.getenv("WAYLAND_DISPLAY"):
            print("!!! ⚠️ No graphical display detected. Microsoft MFA cannot be completed interactively in headless mode.")
    else:
        print(">>> 🌐 Chrome mode: visible")

    chrome_options = Options()
    os.makedirs(CHROME_PROFILE_DIR, exist_ok=True)
    chrome_options.add_argument(f"--user-data-dir={os.path.abspath(CHROME_PROFILE_DIR)}")
    chrome_options.add_argument("--profile-directory=Default")
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")
    chrome_options.add_argument("--disable-gpu")
    chrome_options.add_argument("--window-size=1280,900")
    if headless:
        chrome_options.add_argument("--headless")

    user_agent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    chrome_options.add_argument(f"user-agent={user_agent}")

    service_log = os.path.join(base_dir, "chromedriver.log")

    if system_name == "Windows":
        if CHROME_BINARY:
            chrome_options.binary_location = CHROME_BINARY
        from webdriver_manager.chrome import ChromeDriverManager
        driver_binary = ChromeDriverManager().install()
        service_args = []
    else:
        chrome_binary = _resolve_executable(
            CHROME_BINARY,
            ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable"),
            (
                "/usr/bin/chromium",
                "/usr/bin/chromium-browser",
                "/usr/lib/chromium-browser/chromium-browser",
                "/usr/bin/google-chrome",
            ),
            "Chromium / Chrome browser",
        )
        driver_binary = _resolve_executable(
            CHROMEDRIVER_PATH,
            ("chromedriver",),
            (
                "/usr/bin/chromedriver",
                "/usr/lib/chromium-browser/chromedriver",
            ),
            "ChromeDriver",
        )
        chrome_options.binary_location = chrome_binary

        browser_version = _get_binary_version(chrome_binary)
        driver_version = _get_binary_version(driver_binary)
        browser_major = _major_version(browser_version)
        driver_major = _major_version(driver_version)

        print(f">>> 🔎 Browser: {chrome_binary} ({browser_version})")
        print(f">>> 🔎 Driver:  {driver_binary} ({driver_version})")

        if browser_major and driver_major and browser_major != driver_major:
            raise RuntimeError(
                "Chromium and ChromeDriver major versions do not match "
                f"(browser {browser_major}, driver {driver_major}). "
                "Install matching chromium and chromium-driver packages."
            )

        service_args = ["--verbose"]

    MAX_RETRIES = 3
    for attempt in range(1, MAX_RETRIES + 1):
        service = Service(
            driver_binary,
            log_output=service_log,
            service_args=service_args,
        )
        try:
            return webdriver.Chrome(service=service, options=chrome_options)
        except Exception as exc:
            service.stop()
            print(f"!!! ⚠️ Driver start failed (attempt {attempt}/{MAX_RETRIES}): {exc}")
            if attempt < MAX_RETRIES:
                time.sleep(3)
            else:
                print(f"!!! ChromeDriver diagnostic log: {service_log}")
                raise


def login(driver, wait):
    """Submit the original portal login, then handle the Microsoft password step.

    The existing portal username/password remain in .env. The same PASSWORD
    value is also entered on Microsoft's password prompt when it appears.
    MFA remains manual; the Stay signed in choice follows STAY_SIGNED_IN.
    """
    if not USERNAME or not PASSWORD:
        raise RuntimeError(
            "USERNAME and PASSWORD must be set in .env for the existing portal login"
        )

    print(">>> 🔐 Opening the original License Portal login...")
    driver.get(LOGIN_URL)

    portal_wait = WebDriverWait(driver, 20)
    username_input = portal_wait.until(
        EC.presence_of_element_located((By.ID, "UserName"))
    )
    password_input = portal_wait.until(
        EC.presence_of_element_located((By.ID, "Password"))
    )

    username_input.clear()
    username_input.send_keys(USERNAME)
    password_input.clear()
    password_input.send_keys(PASSWORD)
    driver.find_element(By.XPATH, "//button[@type='submit']").click()

    print(">>> 🔐 Portal sign-in submitted; waiting for Microsoft SSO...")

    def visible_microsoft_password(d):
        current_url = d.current_url.lower()
        if "microsoft" not in current_url and "live.com" not in current_url:
            return False

        for locator in (
            (By.ID, "i0118"),
            (By.NAME, "passwd"),
            (By.CSS_SELECTOR, "input[type='password']"),
        ):
            for element in d.find_elements(*locator):
                try:
                    if element.is_displayed() and element.is_enabled():
                        return element
                except Exception:
                    continue
        return False

    def returned_to_portal(d):
        return d.current_url.lower().startswith(LOGIN_URL.lower())

    def stay_signed_in_prompt(d):
        current_url = d.current_url.lower()
        if "microsoft" not in current_url and "live.com" not in current_url:
            return False

        try:
            page_text = d.find_element(By.TAG_NAME, "body").text.lower()
            if "stay signed in" not in page_text:
                return False

            yes_button = d.find_elements(By.ID, "idSIButton9")
            no_button = d.find_elements(By.ID, "idBtn_Back")
            if yes_button and no_button:
                if yes_button[0].is_displayed() and no_button[0].is_displayed():
                    return True
        except Exception:
            pass
        return False

    try:
        sso_step = wait.until(
            lambda d: visible_microsoft_password(d) or returned_to_portal(d)
        )

        if sso_step is not True:
            print(">>> 🔐 Microsoft password prompt detected; using PASSWORD from .env.")
            sso_step.clear()
            sso_step.send_keys(PASSWORD)

            def visible_microsoft_submit(d):
                for locator in (
                    (By.ID, "idSIButton9"),
                    (By.CSS_SELECTOR, "input[type='submit']"),
                    (By.CSS_SELECTOR, "button[type='submit']"),
                ):
                    for element in d.find_elements(*locator):
                        try:
                            if element.is_displayed() and element.is_enabled():
                                return element
                        except Exception:
                            continue
                return False

            microsoft_submit = WebDriverWait(driver, 20).until(
                visible_microsoft_submit
            )
            microsoft_submit.click()

        print(">>> 👤 Complete any Microsoft MFA / verification in the Chrome window.")

        next_step = wait.until(
            lambda d: stay_signed_in_prompt(d) or returned_to_portal(d)
        )
        if next_step is True and stay_signed_in_prompt(driver):
            if STAY_SIGNED_IN == "manual":
                print(">>> Choose Stay signed in? manually in the Chrome window.")
            else:
                button_id = "idSIButton9" if STAY_SIGNED_IN == "yes" else "idBtn_Back"
                choice = WebDriverWait(driver, 20).until(
                    EC.element_to_be_clickable((By.ID, button_id))
                )
                print(f">>> Microsoft Stay signed in? choice: {STAY_SIGNED_IN.upper()}")
                choice.click()

        wait.until(returned_to_portal)
        driver.get(BORROW_URL)
        wait.until(
            EC.presence_of_element_located((By.ID, "ProgramLicenseID"))
        )
    except Exception as exc:
        raise TimeoutError(
            "Microsoft SSO was not completed or the protected Borrow page "
            f"did not become available within {AUTH_WAIT_SECONDS} seconds. "
            f"Current URL: {driver.current_url}"
        ) from exc

    print("    -> Portal login and Microsoft SSO success; Borrow page is ready")

def borrow_software(driver, wait, software_id, duration_day):
    """Borrow (or extend) a single software license for duration_day days. Returns True on success."""
    print(f">>> 📦 Load borrow page for software ID: {software_id} ({duration_day} day(s))")
    driver.get(BORROW_URL)

    wait.until(EC.presence_of_element_located((By.ID, "ProgramLicenseID")))
    select = Select(driver.find_element(By.ID, "ProgramLicenseID"))
    select.select_by_value(software_id)

    today = datetime.now()
    exp = today + timedelta(days=duration_day - 1)
    str_start = today.strftime("%d/%m/%Y")
    str_end = exp.strftime("%d/%m/%Y")

    print(f">>> 📅 Enter date: {str_start} - {str_end}")
    start_input = driver.find_element(By.ID, "BorrowDateStr")
    driver.execute_script("arguments[0].removeAttribute('readonly', 0);", start_input)
    driver.execute_script("arguments[0].value = arguments[1];", start_input, str_start)
    driver.execute_script("arguments[0].dispatchEvent(new Event('change'));", start_input)

    end_input = driver.find_element(By.ID, "ExpiryDateStr")
    driver.execute_script("arguments[0].removeAttribute('readonly', 0);", end_input)
    driver.execute_script("arguments[0].value = arguments[1];", end_input, str_end)
    driver.execute_script("arguments[0].dispatchEvent(new Event('change'));", end_input)

    print(">>> 👆 Submit...")
    time.sleep(3)
    # Dismiss any leftover popup/overlay (e.g. datepicker, dropdown) that might be
    # covering the submit button before we click it.
    try:
        driver.find_element(By.TAG_NAME, "body").click()
    except Exception:
        pass

    submit_btn = wait.until(EC.presence_of_element_located((By.XPATH, "//button[@type='submit']")))
    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", submit_btn)
    time.sleep(0.5)
    # Click via JS instead of a native click so an overlapping element can't intercept it.
    driver.execute_script("arguments[0].click();", submit_btn)

    time.sleep(5)
    if driver.current_url == SUCCESS_URL:
        print(f">>> ✅ Borrow success! (software ID: {software_id})")
        return True
    else:
        raise Exception(f"Borrow error (software ID: {software_id})")


def run_renewal_pass(due_items):
    """Open one browser session, log in once, and (re)borrow every due item.
    Returns a dict {software_id: True/False}."""
    driver = None
    pass_results = {}
    try:
        driver = get_driver()
        login_wait = WebDriverWait(driver, AUTH_WAIT_SECONDS)
        login(driver, login_wait)
        wait = WebDriverWait(driver, 20)

        for software_id, duration_day in due_items:
            try:
                borrow_software(driver, wait, software_id, duration_day)
                pass_results[software_id] = True
            except Exception as e:
                print(f"!!! ❌ Error borrowing software ID {software_id}: {e}")
                pass_results[software_id] = False
                try:
                    driver.save_screenshot(f"error_log_{software_id}.png")
                    print(f">>> 📸 Screenshot saved at error_log_{software_id}.png")
                except Exception:
                    pass

    except Exception as e:
        print(f"!!! ❌ Fatal error during login/setup: {e}")
        if driver:
            try:
                driver.save_screenshot("error_log.png")
            except Exception:
                pass
        # Anything not yet attempted in this pass counts as failed, so it retries soon.
        for software_id, _ in due_items:
            pass_results.setdefault(software_id, False)

    finally:
        if driver and (RUN_FOREVER or not DEV_MODE):
            # Close only this WebDriver session; the persistent profile keeps the SSO cookies.
            driver.quit()
            print(">>> 👋 Closed browser; Microsoft session profile preserved")
        elif driver:
            print(">>> 🛠️  DEV mode: leaving browser window open for inspection")

    return pass_results


def run_once():
    """One-shot mode: borrow every configured software item right now (original behavior)."""
    print(f">>> 📋 Borrowing {len(TARGET_SOFTWARE_ITEMS)} software item(s):")
    for software_id, duration_day in TARGET_SOFTWARE_ITEMS:
        print(f"    - {software_id}: {duration_day} day(s)")

    results = run_renewal_pass(TARGET_SOFTWARE_ITEMS)

    print(">>> 📊 Summary:")
    for software_id, _ in TARGET_SOFTWARE_ITEMS:
        ok = results.get(software_id, False)
        print(f"    - {software_id}: {'✅ Success' if ok else '❌ Failed'}")

    return bool(results) and all(results.values())


def run_forever():
    """Keep running in the background and auto-renew each software item as soon as
    its expiry DATE arrives (time of day is ignored). Wakes up exactly at midnight
    each day to check, instead of polling on a fixed interval."""
    print(">>> ♾️  Starting auto-renew loop")
    if RENEW_BEFORE_DAY > 0:
        print(f"    - Renew {RENEW_BEFORE_DAY} day(s) before the expiry date")
    else:
        print(f"    - Renew on the expiry date itself (time of day ignored)")
    print(f"    - Wakes up at midnight every day to check")
    for software_id, duration_day in TARGET_SOFTWARE_ITEMS:
        print(f"    - {software_id}: {duration_day} day(s) borrow length")

    state = load_state()  # software_id -> next_renew_date (date, no time-of-day)

    while True:
        today = date.today()
        due_items = [
            (sw_id, duration)
            for sw_id, duration in TARGET_SOFTWARE_ITEMS
            if sw_id not in state or today >= state[sw_id]
        ]

        any_failed = False

        if due_items:
            print(f">>> 🔁 {datetime.now():%Y-%m-%d %H:%M:%S} - Renewing {len(due_items)} item(s): "
                  f"{', '.join(sw_id for sw_id, _ in due_items)}")
            results = run_renewal_pass(due_items)

            for sw_id, duration_day in due_items:
                if results.get(sw_id):
                    # Successful borrow: schedule next renewal date before this borrow period ends.
                    days_until_renew = max(duration_day - RENEW_BEFORE_DAY, 0)
                    state[sw_id] = today + timedelta(days=days_until_renew)
                else:
                    any_failed = True
                    # Keep today's date so it's still considered "due" and gets retried soon.
                    state[sw_id] = today

            save_state(state)
        else:
            print(f">>> 💤 {datetime.now():%Y-%m-%d %H:%M:%S} - Nothing due yet")

        now = datetime.now()
        next_midnight = datetime.combine(today + timedelta(days=1), datetime.min.time())

        if any_failed:
            # Retry sooner than next midnight, but never later than next midnight.
            wake_at = min(next_midnight, now + timedelta(hours=RETRY_AFTER_HOUR))
        else:
            wake_at = next_midnight

        sleep_seconds = max((wake_at - now).total_seconds(), 1)
        print(f"    -> Sleeping until {wake_at:%Y-%m-%d %H:%M:%S} "
              f"({sleep_seconds / 3600:.2f} hour(s))")
        time.sleep(sleep_seconds)


if __name__ == "__main__":
    if RUN_FOREVER:
        run_forever()
    else:
        success = run_once()
        sys.exit(0 if success else 1)
