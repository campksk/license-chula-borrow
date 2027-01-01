"""Environment loading and application configuration."""

import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

from dotenv import load_dotenv


SoftwareItem = Tuple[str, int]


class ConfigurationError(ValueError):
    """Raised when application configuration is missing or invalid."""


@dataclass(frozen=True)
class Settings:
    base_dir: Path
    state_file: Path
    username: str
    password: str
    target_software_items: Tuple[SoftwareItem, ...]
    auth_wait_seconds: int
    chrome_headless: str
    chrome_profile_dir: Path
    chrome_binary: Optional[str]
    chromedriver_path: Optional[str]
    stay_signed_in: str
    renew_before_day: int
    retry_after_hour: float
    run_forever: bool
    dev_mode: bool
    login_url: str = "https://licenseportal.it.chula.ac.th"
    borrow_url: str = "https://licenseportal.it.chula.ac.th/Home/Borrow"


def _parse_positive_int(name: str, value: str, allow_zero: bool = False) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError) as exc:
        raise ConfigurationError("{} must be an integer.".format(name)) from exc

    minimum = 0 if allow_zero else 1
    if parsed < minimum:
        comparator = "zero or greater" if allow_zero else "greater than zero"
        raise ConfigurationError("{} must be {}.".format(name, comparator))
    return parsed


def parse_software_items(value: str, default_duration: Optional[int]) -> Tuple[SoftwareItem, ...]:
    """Parse SOFTWARE_ID entries such as '101:7,102:14,103'."""
    items: List[SoftwareItem] = []
    seen = set()

    for raw_item in value.split(","):
        raw_item = raw_item.strip()
        if not raw_item:
            continue

        if ":" in raw_item:
            parts = raw_item.split(":")
            if len(parts) != 2:
                raise ConfigurationError(
                    "Invalid SOFTWARE_ID entry {!r}; expected ID or ID:DAYS.".format(raw_item)
                )
            software_id, duration_text = parts[0].strip(), parts[1].strip()
            if not software_id:
                raise ConfigurationError("SOFTWARE_ID contains an empty software ID.")
            duration = _parse_positive_int("Duration for {}".format(software_id), duration_text)
        else:
            software_id = raw_item
            duration = default_duration
            if duration is None:
                raise ConfigurationError(
                    "No duration set for software ID {}. Set ID:DAYS or DURATION_DAY.".format(
                        software_id
                    )
                )

        if software_id in seen:
            raise ConfigurationError("Duplicate software ID: {}".format(software_id))
        seen.add(software_id)
        items.append((software_id, duration))

    if not items:
        raise ConfigurationError("SOFTWARE_ID is empty.")
    return tuple(items)


def load_settings(
    base_dir: Optional[Path] = None,
    argv: Optional[List[str]] = None,
) -> Settings:
    """Load .env and build validated settings without import-time side effects."""
    project_dir = Path(base_dir or Path(__file__).resolve().parent.parent).resolve()
    env_file = project_dir / ".env"
    if not env_file.is_file():
        raise ConfigurationError(
            "Could not find .env at {}. Copy .env.example to .env and configure it.".format(
                env_file
            )
        )

    load_dotenv(dotenv_path=str(env_file), override=True)

    username = os.getenv("USERNAME", "").strip()
    password = os.getenv("PASSWORD", "")
    if not username or not password:
        raise ConfigurationError("USERNAME and PASSWORD must be set in .env.")

    duration_text = os.getenv("DURATION_DAY", "").strip()
    default_duration = (
        _parse_positive_int("DURATION_DAY", duration_text) if duration_text else None
    )
    target_items = parse_software_items(
        os.getenv("SOFTWARE_ID", ""),
        default_duration,
    )

    auth_wait_seconds = _parse_positive_int(
        "AUTH_WAIT_SECONDS",
        os.getenv("AUTH_WAIT_SECONDS", "600"),
    )

    chrome_headless = os.getenv("CHROME_HEADLESS", "auto").strip().lower()
    if chrome_headless not in ("auto", "yes", "no"):
        raise ConfigurationError("CHROME_HEADLESS must be one of: auto, yes, no.")

    stay_signed_in = os.getenv("STAY_SIGNED_IN", "yes").strip().lower()
    if stay_signed_in not in ("yes", "no", "manual"):
        raise ConfigurationError("STAY_SIGNED_IN must be one of: yes, no, manual.")

    renew_before_day = _parse_positive_int(
        "RENEW_BEFORE_DAY",
        os.getenv("RENEW_BEFORE_DAY", "0"),
        allow_zero=True,
    )
    try:
        retry_after_hour = float(os.getenv("RETRY_AFTER_HOUR", "1"))
    except ValueError as exc:
        raise ConfigurationError("RETRY_AFTER_HOUR must be a number.") from exc
    if retry_after_hour <= 0:
        raise ConfigurationError("RETRY_AFTER_HOUR must be greater than zero.")

    profile_value = os.getenv("CHROME_PROFILE_DIR", "").strip()
    if profile_value:
        profile_path = Path(profile_value).expanduser()
        if not profile_path.is_absolute():
            profile_path = project_dir / profile_path
    else:
        profile_path = Path.home() / ".license-chula-borrow" / "chrome_profile"

    args = list(sys.argv[1:] if argv is None else argv)
    run_forever = "--loop" in args or os.getenv("RUN_FOREVER", "").strip().lower() in (
        "1",
        "true",
        "yes",
    )

    return Settings(
        base_dir=project_dir,
        state_file=project_dir / "renew_state.json",
        username=username,
        password=password,
        target_software_items=target_items,
        auth_wait_seconds=auth_wait_seconds,
        chrome_headless=chrome_headless,
        chrome_profile_dir=profile_path.resolve(),
        chrome_binary=os.getenv("CHROME_BINARY") or None,
        chromedriver_path=os.getenv("CHROMEDRIVER_PATH") or None,
        stay_signed_in=stay_signed_in,
        renew_before_day=renew_before_day,
        retry_after_hour=retry_after_hour,
        run_forever=run_forever,
        dev_mode="--dev" in args,
    )
