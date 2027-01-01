"""Chrome / Chromium discovery and WebDriver lifecycle."""

import os
import platform
import re
import shutil
import subprocess
import time
from typing import Optional, Sequence

from .config import Settings


def resolve_executable(
    configured_path: Optional[str],
    command_names: Sequence[str],
    fallback_paths: Sequence[str],
    label: str,
    required: bool = True,
) -> Optional[str]:
    """Resolve an executable from configuration, PATH, or common distro paths."""
    if configured_path:
        configured = os.path.expanduser(configured_path)
        resolved = shutil.which(configured) or configured
        if os.path.isfile(resolved) and os.access(resolved, os.X_OK):
            return os.path.abspath(resolved)
        raise FileNotFoundError(
            "{} configured by environment variable is not executable: {}".format(
                label, configured_path
            )
        )

    for command in command_names:
        resolved = shutil.which(command)
        if resolved:
            return os.path.abspath(resolved)

    for candidate in fallback_paths:
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate

    if required:
        raise FileNotFoundError(
            "Could not find {}. Install it or set the corresponding environment variable.".format(
                label
            )
        )
    return None


def get_binary_version(executable: str) -> str:
    try:
        result = subprocess.run(
            [executable, "--version"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        return (result.stdout or result.stderr).strip()
    except (OSError, subprocess.SubprocessError) as exc:
        return "unavailable ({})".format(exc)


def major_version(version_text: str) -> Optional[str]:
    match = re.search(r"\b(\d+)\.", version_text)
    return match.group(1) if match else None


def _headless_mode(settings: Settings, system_name: str) -> bool:
    if settings.chrome_headless == "yes":
        return True
    if settings.chrome_headless == "no":
        return False

    if system_name == "Linux":
        return not (os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY"))
    return False


def create_driver(settings: Settings):
    """Create a WebDriver. Selenium Manager is the fallback when no driver is configured."""
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options
    from selenium.webdriver.chrome.service import Service

    system_name = platform.system()
    machine = platform.machine()
    headless = _headless_mode(settings, system_name)
    print(">>> OS: {} ({})".format(system_name, machine))
    print(">>> Chrome mode: {}".format("headless" if headless else "visible"))

    if headless and system_name == "Linux" and not (
        os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY")
    ):
        print(
            "!!! No graphical display detected. Interactive Microsoft MFA requires "
            "a desktop / remote display session."
        )

    settings.chrome_profile_dir.mkdir(parents=True, exist_ok=True)
    options = Options()
    options.add_argument("--user-data-dir={}".format(settings.chrome_profile_dir))
    options.add_argument("--profile-directory=Default")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-gpu")
    options.add_argument("--window-size=1280,900")
    if headless:
        options.add_argument("--headless")

    if hasattr(os, "geteuid") and os.geteuid() == 0:
        options.add_argument("--no-sandbox")

    if settings.chrome_binary:
        options.binary_location = settings.chrome_binary

    driver_binary = None
    service_args = []
    if system_name == "Linux":
        chrome_binary = resolve_executable(
            settings.chrome_binary,
            ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable"),
            (
                "/usr/bin/chromium",
                "/usr/bin/chromium-browser",
                "/usr/lib/chromium-browser/chromium-browser",
                "/usr/bin/google-chrome",
            ),
            "Chromium / Chrome browser",
        )
        options.binary_location = chrome_binary

        driver_binary = resolve_executable(
            settings.chromedriver_path,
            ("chromedriver",),
            (
                "/usr/bin/chromedriver",
                "/usr/lib/chromium-browser/chromedriver",
            ),
            "ChromeDriver",
            required=bool(settings.chromedriver_path),
        )
        service_args = ["--verbose"]
    elif settings.chromedriver_path:
        driver_binary = resolve_executable(
            settings.chromedriver_path,
            (),
            (),
            "ChromeDriver",
        )

    if driver_binary:
        browser_version = get_binary_version(options.binary_location)
        driver_version = get_binary_version(driver_binary)
        browser_major = major_version(browser_version)
        driver_major = major_version(driver_version)
        print(">>> Browser: {} ({})".format(options.binary_location, browser_version))
        print(">>> Driver:  {} ({})".format(driver_binary, driver_version))

        if browser_major and driver_major and browser_major != driver_major:
            raise RuntimeError(
                "Chromium and ChromeDriver major versions do not match "
                "(browser {}, driver {}). Install matching packages.".format(
                    browser_major, driver_major
                )
            )
    else:
        print(">>> ChromeDriver not specified; Selenium Manager will resolve it.")

    service_log = str(settings.base_dir / "chromedriver.log")
    for attempt in range(1, 4):
        service = Service(
            executable_path=driver_binary,
            log_output=service_log,
            service_args=service_args,
        )
        try:
            return webdriver.Chrome(service=service, options=options)
        except Exception as exc:
            service.stop()
            print("!!! WebDriver startup failed ({}/3): {}".format(attempt, exc))
            if attempt == 3:
                print("!!! ChromeDriver diagnostic log: {}".format(service_log))
                raise
            time.sleep(3)
