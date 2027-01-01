# License Chula Borrow

A Selenium automation utility for borrowing and renewing software licenses through the Chulalongkorn License Portal.

## Requirements

- Python 3.9 or newer
- Google Chrome or Chromium
- A compatible ChromeDriver, or Selenium Manager access to download one
- A graphical desktop / remote display for interactive Microsoft MFA

## Installation

1. Create and activate a virtual environment.
2. Install dependencies with python -m pip install -r requirements.txt.
3. Copy .env.example to .env.
4. Fill in the License Portal username, password, software IDs, and borrowing durations.

Never commit .env, Chrome profile data, screenshots containing account information, or renewal state files.

## Run once

    python borrow.py

## Auto-renew

    python borrow.py --loop

Auto-renew checks at midnight and retries failed items after RETRY_AFTER_HOUR. Its schedule is based on inclusive calendar dates: a seven-day borrow starts today and ends six calendar days later. RENEW_BEFORE_DAY=0 schedules the next renewal on that end date. A minimum one-day interval prevents one-day licenses from being submitted repeatedly in the same loop.

The renewal state is stored in renew_state.json. If that file is invalid, the program backs it up and stops Auto-renew. Review the backup before restarting; it does not silently assume every license is due.

## Microsoft sign-in

The script first submits the original License Portal credentials, then enters the same password only on the exact HTTPS hostname login.microsoftonline.com. Complete MFA manually when prompted. The STAY_SIGNED_IN setting controls the Microsoft prompt.

CHROME_HEADLESS=auto uses a visible browser when a Linux display is available and headless mode when it is not. Headless mode cannot support interactive MFA unless authentication is already satisfied by the saved browser profile.

The browser profile contains session cookies and must be treated as sensitive data. Do not copy it to other machines or share it.
