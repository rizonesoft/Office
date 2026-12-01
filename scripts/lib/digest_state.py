# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Rizonesoft
"""The owner digest's delivery record (D00 T07 §3): what was delivered, the attempt in flight, and the lock that lets
one digest run at a time.

`build/automations/owner-digest.json` holds:

- `delivered`: the last period delivered, `{"start", "end", "token", "email_id", "at", "confirmed"}`, or null.
  `confirmed` is false for an attempt SMTP2GO's log could no longer decide (past `alert.SETTLE_DAYS`), which the next
  digest says may not have reached the owner.
- `attempt`: the digest being delivered, `{"token", "subject", "start", "end", "at", "stage"}`, or null. `stage` is
  `sending` (recorded before the send, so a run killed after it is settled by the log and never sent twice), `unsure`
  (the send may have gone out), or `failed` (it surely did not: the retry sends the period again).
- `open`: earlier attempts still `sending` or `unsure` when a later digest went out: each is settled by the log on
  its own, and one found not sent makes `missed_from` its start, so its period is reported again.
- `missed_from`: the earliest start of a period found not delivered after a later digest went out, or null; the next
  digest reaches back to it.
- `unconfirmed`: attempts the log could no longer decide (past `alert.SETTLE_DAYS`), each `{"at", "start", "end"}`:
  counted delivered, and named in the next digest that is delivered, then dropped.
- `tries`: `{local date: sends that day}`, so no day takes more than MAX_TRIES sends, across restarts.
- `due`: true from the moment a weekly run starts until its digest is sent, so a run that fails before the send (a
  notice queue that cannot be claimed, the day's sends spent) leaves the retry a digest to send.

Every write is a temporary file then a replace. Stdlib only.
"""
from __future__ import annotations

import datetime
import json
import os
import socket
import tempfile
import urllib.error

STATE = os.path.join("build", "automations", "owner-digest.json")
LOCK = os.path.join("build", "automations", "owner-digest.lock")
TASKS_FILE = os.path.join(".conclave", "automations", "tasks.json")
WEEKDAYS = {
    "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
    "friday": 4, "saturday": 5, "sunday": 6,
}
MAX_TRIES = 4  # sends on one local day, the weekly run's included
FIRST_DAYS = 7  # with nothing delivered yet, the first period starts this many days before the first attempt
KEYS = {"delivered", "attempt", "open", "missed_from", "unconfirmed", "tries", "due"}


class StateError(Exception):
    """The state file exists but cannot be read or does not hold a delivery record."""


def _validate_record_times(record: dict, state_label: str) -> None:
    """Validate persisted ISO date, UTC timestamp, and scheduled period fields without echoing their values."""
    for field in ("start", "end"):
        if field in record and record[field] is not None:
            if not isinstance(record[field], str):
                raise StateError(f"{state_label}: invalid delivery date")
            try:
                datetime.date.fromisoformat(record[field])
            except ValueError:
                raise StateError(f"{state_label}: invalid delivery date") from None
    if "at" in record and record["at"] is not None:
        if not isinstance(record["at"], str):
            raise StateError(f"{state_label}: invalid delivery timestamp")
        try:
            datetime.datetime.strptime(record["at"], "%Y-%m-%dT%H:%M:%SZ")
        except ValueError:
            raise StateError(f"{state_label}: invalid delivery timestamp") from None
    if "period" in record and record["period"] is not None:
        if not isinstance(record["period"], str):
            raise StateError(f"{state_label}: invalid delivery period")
        try:
            datetime.datetime.strptime(record["period"], "%Y-%m-%dT%H:%M")
        except ValueError:
            raise StateError(f"{state_label}: invalid delivery period") from None


def fresh() -> dict:
    return {"delivered": None, "attempt": None, "open": [], "missed_from": None, "unconfirmed": [], "tries": {},
            "due": False}


def load(root) -> dict:
    """The record; a fresh one when the file is missing (the first run); StateError when it is broken."""
    path = os.path.join(str(root), STATE)
    state_label = STATE.replace(os.sep, "/")
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        return fresh()
    except OSError as error:
        raise StateError(f"{state_label} cannot be read ({type(error).__name__})") from None
    except ValueError:
        raise StateError(f"{state_label} is not JSON") from None
    if (not isinstance(data, dict) or set(data) != KEYS or not isinstance(data["tries"], dict)
            or not all(isinstance(data[k], list) and all(isinstance(a, dict) for a in data[k])
                       for k in ("open", "unconfirmed"))):
        raise StateError(f"{state_label} is not a delivery record")
    for part in ("delivered", "attempt"):
        if data[part] is not None and not isinstance(data[part], dict):
            raise StateError(f"{state_label}: {part} is not an object")
    if data["missed_from"] is not None:
        if not isinstance(data["missed_from"], str):
            raise StateError(f"{state_label}: invalid missed_from date")
        try:
            datetime.date.fromisoformat(data["missed_from"])
        except ValueError:
            raise StateError(f"{state_label}: invalid missed_from date") from None
    for record in [data["delivered"], data["attempt"], *data["open"], *data["unconfirmed"]]:
        if record is not None:
            _validate_record_times(record, state_label)
    return data


def save(root, state: dict) -> None:
    """Write the record: a temporary file in its folder, then a replace. OSError when it cannot be written."""
    path = os.path.join(str(root), STATE)
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".owner-digest.", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(state, handle, indent=1, sort_keys=True)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def period_start(state: dict, today: datetime.date) -> datetime.date:
    """Where the next digest's period starts: a failed attempt's own start (kept through every retry); otherwise the
    last day of the newest period already sent or still being settled (inclusive: a receipt holds only its date, so a
    section can show twice, never not at all), else FIRST_DAYS before today; and never after `missed_from`, a period
    found not delivered after a later digest went out."""
    attempt = state["attempt"]
    if attempt and attempt["stage"] == "failed":
        start = datetime.date.fromisoformat(attempt["start"])
    else:
        ends = [datetime.date.fromisoformat(a["end"]) for a in
                [state["delivered"], attempt, *state["open"]] if a]
        start = max(ends) if ends else today - datetime.timedelta(days=FIRST_DAYS)
    if state["missed_from"]:
        start = min(start, datetime.date.fromisoformat(state["missed_from"]))
    return start


def load_schedule(root=None) -> tuple[int, int, int]:
    """Return `(weekday, hour, minute)` for `office-owner-digest` from `.conclave/automations/tasks.json`."""
    candidates = []
    if root is not None:
        candidates.append(os.path.join(str(root), TASKS_FILE))
    repo_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    candidates.append(os.path.join(repo_root, TASKS_FILE))
    label = TASKS_FILE.replace(os.sep, "/")
    for path in candidates:
        if not os.path.exists(path):
            continue
        try:
            with open(path, encoding="utf-8") as handle:
                manifest = json.load(handle)
        except (OSError, ValueError) as error:
            raise StateError(f"{label} cannot be read ({type(error).__name__})") from None
        for task in manifest.get("tasks", []):
            if task.get("name") == "office-owner-digest":
                trigger = task.get("trigger")
                if trigger is None:
                    break
                if not isinstance(trigger, dict):
                    raise StateError(f"{label}: office-owner-digest weekly trigger is missing or invalid")
                day_name = str(trigger.get("weekly", "")).strip().lower()
                at_text = str(trigger.get("at", "")).strip()
                if day_name in WEEKDAYS and len(at_text) == 5 and at_text[2] == ":":
                    try:
                        hour, minute = int(at_text[:2]), int(at_text[3:])
                    except ValueError:
                        raise StateError(
                            f"{label}: office-owner-digest weekly trigger is missing or invalid"
                        ) from None
                    if 0 <= hour <= 23 and 0 <= minute <= 59:
                        return WEEKDAYS[day_name], hour, minute
                raise StateError(f"{label}: office-owner-digest weekly trigger is missing or invalid")
    raise StateError(f"{label}: office-owner-digest weekly trigger is missing or invalid")


def scheduled_period(moment: datetime.datetime, schedule: tuple[int, int, int] | None = None, root=None) -> str:
    """The weekly local-time scheduled occurrence owning `moment` (`YYYY-MM-DDTHH:MM`).

    Reads the weekly weekday and local time from `.conclave/automations/tasks.json` so the guard and Task
    Scheduler share one trigger definition. A late `StartWhenAvailable` run and its Task Scheduler restarts across
    midnight share one period identity, while the next scheduled occurrence begins a new period (D00 T07 §6)."""
    weekday, hour, minute = schedule if schedule is not None else load_schedule(root)
    local = moment.astimezone() if moment.tzinfo is not None else moment
    days_since = (local.weekday() - weekday) % 7
    slot = local.replace(hour=hour, minute=minute, second=0, microsecond=0) - datetime.timedelta(days=days_since)
    if local < slot:
        slot -= datetime.timedelta(days=7)
    return slot.strftime("%Y-%m-%dT%H:%M")


def current_period(today: datetime.date, now: datetime.datetime | None = None,
                   root=None, schedule: tuple[int, int, int] | None = None) -> str:
    """Scheduled-period identity for the current invocation `(today, now)`."""
    sched = schedule if schedule is not None else load_schedule(root)
    _, hour, minute = sched
    if now is not None:
        now_local = now.astimezone() if now.tzinfo is not None else now
        if abs((today - now_local.date()).days) <= 1:
            return scheduled_period(now_local, schedule=sched)
    return scheduled_period(datetime.datetime(today.year, today.month, today.day, hour, minute), schedule=sched)


def _record_period(record: dict, schedule: tuple[int, int, int]) -> str | None:
    """Scheduled-period identity for a persisted delivery or attempt record.

    Uses the persisted `period` recorded when the attempt began so a host time-zone change cannot reclassify a
    past delivery; falls back to `at`/`end` for legacy records written before `period` was persisted."""
    persisted = record.get("period")
    if isinstance(persisted, str) and persisted:
        return persisted
    end_raw = record.get("end")
    if not end_raw:
        return None
    end_date = datetime.date.fromisoformat(end_raw)
    at_raw = record.get("at")
    if at_raw:
        at_utc = datetime.datetime.strptime(at_raw, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
        at_local = at_utc.astimezone()
        if abs((end_date - at_local.date()).days) <= 1:
            return scheduled_period(at_local, schedule=schedule)
    _, hour, minute = schedule
    return scheduled_period(datetime.datetime(end_date.year, end_date.month, end_date.day, hour, minute),
                            schedule=schedule)


def sent_in_period(state: dict, today: datetime.date, now: datetime.datetime | None = None,
                   root=None, schedule: tuple[int, int, int] | None = None) -> bool:
    """Whether a digest for the current scheduled period has gone out or may have: delivered, open, or still being
    settled (`sending`/`unsure`). A weekly relaunch that finds one (including Task Scheduler restarts crossing
    midnight after a post-delivery failure, D00 T07 §4 and §6) declares nothing due."""
    sched = schedule if schedule is not None else load_schedule(root)
    current = current_period(today, now, schedule=sched)
    attempt = state["attempt"]
    candidates = [state["delivered"], *state["open"]]
    if attempt and attempt["stage"] in ("sending", "unsure"):
        candidates.append(attempt)
    return any(a and _record_period(a, sched) == current for a in candidates)


def sent_today(state: dict, today: datetime.date, now: datetime.datetime | None = None,
               root=None, schedule: tuple[int, int, int] | None = None) -> bool:
    """Backwards-compatible alias for `sent_in_period`."""
    return sent_in_period(state, today, now, root=root, schedule=schedule)


def supersede(state: dict) -> None:
    """A digest goes out while the last attempt is still being settled: that attempt joins `open`, settled on its
    own, and the new digest starts after its period."""
    if state["attempt"] and state["attempt"]["stage"] in ("sending", "unsure"):
        state["open"].append(state["attempt"])
        state["attempt"] = None

def tries_today(state: dict, today: datetime.date) -> int:
    return int(state["tries"].get(today.isoformat(), 0))


def count_try(state: dict, today: datetime.date) -> None:
    """Count a send on `today`, keeping only today's count (an earlier day's limit is spent)."""
    state["tries"] = {today.isoformat(): tries_today(state, today) + 1}


def definite(error: BaseException, refused: type) -> bool:
    """Whether a failed send surely did not go out: SMTP2GO's own refusal (`refused`, the alert module's Refused, or
    an HTTP error status it answered with), or a failure before anything was sent (the name did not resolve, the
    connection was refused). Anything else (a timeout, a reset, a cut connection, an unreadable answer) may have
    gone out after the request was sent."""
    if isinstance(error, (refused, urllib.error.HTTPError)):
        return True
    reason = error.reason if isinstance(error, urllib.error.URLError) else error
    return isinstance(reason, (socket.gaierror, ConnectionRefusedError))


def settle(state: dict, ask, now: datetime.datetime, young_minutes: int, settle_days: int, refused: type) -> list:
    """Settle every attempt in `sending` or `unsure` (the current one and the open ones) by SMTP2GO's log
    (`ask(subject, since)` is `alert.delivery`), on the rules D00 T03 §53's claims follow; the lines saying what
    happened. The record is changed in place."""
    said = []
    for attempt in [state["attempt"], *list(state["open"])]:
        if not attempt or attempt["stage"] not in ("sending", "unsure"):
            continue
        verdict, email_id = _judge(attempt, ask, now, young_minutes, settle_days, refused)
        day = attempt["at"][:10]
        current = attempt is state["attempt"]
        if verdict == "wait":
            continue
        if verdict == "sent":
            said.append(f"the digest of {day} was delivered (SMTP2GO's log)")
            if current:
                deliver(state, email_id=email_id, confirmed=True, at=attempt["at"])  # SMTP2GO's id, from its log
            else:
                state["open"].remove(attempt)
        elif verdict == "failed":
            said.append(f"the digest of {day} did not go out (SMTP2GO's log); its period is sent again")
            if current:
                attempt["stage"] = "failed"
            else:
                state["open"].remove(attempt)
                state["missed_from"] = min(filter(None, [state["missed_from"], attempt["start"]]))
        else:  # expired: no evidence can come any more; that digest itself is named in the next one
            said.append(f"the digest of {day} could not be confirmed; counted delivered, and said so")
            state["unconfirmed"].append({"at": attempt["at"], "start": attempt["start"], "end": attempt["end"]})
            if current:
                deliver(state, email_id="", confirmed=False, at=attempt["at"])
            else:
                state["open"].remove(attempt)
    return said


def _judge(attempt, ask, now, young_minutes, settle_days, refused) -> tuple:
    """(sent | failed | expired | wait, SMTP2GO's email id when the log gave one). `ask` answers the word alone or
    (word, id), as `alert.delivery` does with `with_id`."""
    at = datetime.datetime.strptime(attempt["at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
    age = now - at
    since = (at - datetime.timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        answer = ask(attempt["subject"], since)
    except refused:
        answer = None  # the log cannot be read now: asked again at the next run, unless its history has passed
    answer, email_id = answer if isinstance(answer, tuple) else (answer, "")
    if answer == "sent":
        return "sent", email_id
    if answer == "not-sent":
        return "failed", email_id  # rejected or bounced: the log's own record of a failure
    if age > datetime.timedelta(days=settle_days):
        return "expired", ""  # past the log's history its silence proves nothing: an absence is not a failure
    if answer == "absent" and age > datetime.timedelta(minutes=young_minutes):
        return "failed", ""
    return "wait", ""  # pending, young and absent, or the log unreadable


def deliver(state: dict, email_id: str, confirmed: bool, at: str) -> None:
    """Move the attempt's period to `delivered` and clear the attempt; a reported period that reached back to
    `missed_from` clears it."""
    attempt = state["attempt"]
    delivered = {"start": attempt["start"], "end": attempt["end"], "token": attempt["token"],
                 "email_id": email_id, "at": at, "confirmed": confirmed}
    if attempt.get("period"):
        delivered["period"] = attempt["period"]
    state["delivered"] = delivered
    state["attempt"] = None
    if state["missed_from"] and attempt["start"] <= state["missed_from"]:
        state["missed_from"] = None

class Lock:
    """One digest run at a time: an operating-system lock on an open handle (`msvcrt.locking` on Windows, `flock`
    elsewhere), released by the system when its holder dies, so a killed run never leaves it held."""

    def __init__(self, root):
        self.path = os.path.join(str(root), LOCK)
        self.fd = None

    def acquire(self) -> bool:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self.fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
        try:
            if os.name == "nt":
                import msvcrt
                os.lseek(self.fd, 0, os.SEEK_SET)
                msvcrt.locking(self.fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            os.close(self.fd)
            self.fd = None
            return False

    def release(self) -> None:
        if self.fd is None:
            return
        try:
            if os.name == "nt":
                import msvcrt
                os.lseek(self.fd, 0, os.SEEK_SET)
                msvcrt.locking(self.fd, msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.fd, fcntl.LOCK_UN)
        finally:
            os.close(self.fd)
            self.fd = None
