"""One-shot borrowing and scheduled Auto-renew orchestration."""

import time
from datetime import date, datetime, time as datetime_time, timedelta
from typing import Dict, Iterable, List, Tuple

from .authentication import login
from .borrowing import borrow_software
from .browser import create_driver
from .config import Settings
from .state import load_state, save_state


def calculate_next_renewal_date(
    today: date,
    duration_day: int,
    renew_before_day: int,
) -> date:
    """Return the next renewal day for an inclusive borrow date range.

    The portal receives start=today and end=today + duration - 1. Renewal is
    therefore due on that end date, adjusted by RENEW_BEFORE_DAY. A one-day
    minimum prevents a one-day license (or a large early-renew setting) from
    causing an immediate repeated borrow in the same Auto-renew loop iteration.
    """
    if duration_day < 1:
        raise ValueError("duration_day must be greater than zero.")
    if renew_before_day < 0:
        raise ValueError("renew_before_day cannot be negative.")

    days_until_renewal = max(duration_day - 1 - renew_before_day, 1)
    return today + timedelta(days=days_until_renewal)


def run_renewal_pass(
    settings: Settings,
    due_items: Iterable[Tuple[str, int]],
) -> Dict[str, bool]:
    """Log in once and process each due software item in one browser session."""
    due_items = tuple(due_items)
    driver = None
    results: Dict[str, bool] = {}

    try:
        driver = create_driver(settings)
        login(driver, settings)

        from selenium.webdriver.support.ui import WebDriverWait

        borrow_wait = WebDriverWait(driver, 20)
        for software_id, duration_day in due_items:
            try:
                borrow_software(
                    driver,
                    borrow_wait,
                    settings,
                    software_id,
                    duration_day,
                )
                results[software_id] = True
            except Exception as exc:
                print(
                    "!!! Error borrowing software ID {}: {}".format(
                        software_id, exc
                    )
                )
                results[software_id] = False
                try:
                    screenshot = settings.base_dir / "error_log_{}.png".format(
                        software_id
                    )
                    driver.save_screenshot(str(screenshot))
                    print(">>> Screenshot saved: {}".format(screenshot))
                except Exception:
                    pass
    except Exception as exc:
        print("!!! Fatal error during login / browser setup: {}".format(exc))
        if driver:
            try:
                driver.save_screenshot(str(settings.base_dir / "error_log.png"))
            except Exception:
                pass
        for software_id, _ in due_items:
            results.setdefault(software_id, False)
    finally:
        if driver and (settings.run_forever or not settings.dev_mode):
            driver.quit()
            print(">>> Browser closed; persistent Microsoft session profile preserved.")
        elif driver:
            print(">>> DEV mode: leaving browser window open for inspection.")

    return results


def run_once(settings: Settings) -> bool:
    print(">>> Borrowing {} software item(s):".format(len(settings.target_software_items)))
    for software_id, duration_day in settings.target_software_items:
        print("    - {}: {} day(s)".format(software_id, duration_day))

    results = run_renewal_pass(settings, settings.target_software_items)
    print(">>> Summary:")
    for software_id, _ in settings.target_software_items:
        print(
            "    - {}: {}".format(
                software_id,
                "SUCCESS" if results.get(software_id, False) else "FAILED",
            )
        )
    return bool(results) and all(results.values())


def run_forever(settings: Settings) -> None:
    """Run Auto-renew at midnight, retrying failed items after the configured delay."""
    print(">>> Starting Auto-renew loop")
    if settings.renew_before_day > 0:
        print(
            "    - Renew {} day(s) before the expiry date".format(
                settings.renew_before_day
            )
        )
    else:
        print("    - Renew on the inclusive expiry date")
    for software_id, duration_day in settings.target_software_items:
        print("    - {}: {} day(s)".format(software_id, duration_day))

    state = load_state(settings.state_file)

    while True:
        today = date.today()
        due_items: List[Tuple[str, int]] = [
            (software_id, duration_day)
            for software_id, duration_day in settings.target_software_items
            if software_id not in state or today >= state[software_id]
        ]

        any_failed = False
        if due_items:
            print(
                ">>> {} - renewing {} item(s): {}".format(
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    len(due_items),
                    ", ".join(software_id for software_id, _ in due_items),
                )
            )
            results = run_renewal_pass(settings, due_items)

            for software_id, duration_day in due_items:
                if results.get(software_id, False):
                    state[software_id] = calculate_next_renewal_date(
                        today,
                        duration_day,
                        settings.renew_before_day,
                    )
                else:
                    any_failed = True
                    state[software_id] = today

            save_state(settings.state_file, state)
        else:
            print(
                ">>> {} - nothing due yet".format(
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                )
            )

        now = datetime.now()
        next_midnight = datetime.combine(
            today + timedelta(days=1),
            datetime_time.min,
        )
        if any_failed:
            wake_at = min(
                next_midnight,
                now + timedelta(hours=settings.retry_after_hour),
            )
        else:
            wake_at = next_midnight

        sleep_seconds = max((wake_at - now).total_seconds(), 1)
        print(
            "    -> Sleeping until {} ({:.2f} hour(s))".format(
                wake_at.strftime("%Y-%m-%d %H:%M:%S"),
                sleep_seconds / 3600,
            )
        )
        time.sleep(sleep_seconds)
