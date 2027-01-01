"""Safe persistence for Auto-renew state."""

import json
import os
import shutil
import tempfile
from datetime import date, datetime
from pathlib import Path
from typing import Dict


class StateFileError(RuntimeError):
    """Raised when renewal state is invalid and requires manual review."""


def load_state(state_file: Path) -> Dict[str, date]:
    """Load renewal dates. A corrupt state is backed up and stops Auto-renew."""
    state_file = Path(state_file)
    if not state_file.exists():
        return {}

    try:
        with state_file.open("r", encoding="utf-8") as handle:
            raw_state = json.load(handle)
        if not isinstance(raw_state, dict):
            raise ValueError("state file root must be a JSON object")

        state: Dict[str, date] = {}
        for software_id, date_text in raw_state.items():
            if not isinstance(software_id, str) or not isinstance(date_text, str):
                raise ValueError("state entries must map software IDs to ISO date strings")
            state[software_id] = date.fromisoformat(date_text)
        return state
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup_path = state_file.with_name(
            "{}.corrupt-{}".format(state_file.name, timestamp)
        )
        try:
            shutil.move(str(state_file), str(backup_path))
        except OSError as backup_exc:
            raise StateFileError(
                "Renewal state is invalid and could not be backed up: {}".format(
                    backup_exc
                )
            ) from exc
        raise StateFileError(
            "Renewal state is invalid. Backed it up to {}. Review the backup before "
            "restarting Auto-renew.".format(backup_path)
        ) from exc


def save_state(state_file: Path, state: Dict[str, date]) -> None:
    """Write state atomically so an interrupted write cannot truncate the live file."""
    state_file = Path(state_file)
    state_file.parent.mkdir(parents=True, exist_ok=True)
    serialized = {
        software_id: renewal_date.isoformat()
        for software_id, renewal_date in state.items()
    }

    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=str(state_file.parent),
            prefix=state_file.name + ".",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temporary_path = Path(handle.name)
            json.dump(serialized, handle, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())

        os.replace(str(temporary_path), str(state_file))
    finally:
        if temporary_path and temporary_path.exists():
            try:
                temporary_path.unlink()
            except OSError:
                pass
