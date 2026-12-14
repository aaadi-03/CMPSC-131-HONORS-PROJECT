"""
calendar_version.py
Reads an event from one sentence and creates it in Apple Calendar.
"""

import subprocess
from datetime import datetime, timedelta

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

CALENDARS = [
    "Uni stuff", "SFW", "SCH StuCo", "Nittany Motorsports",
    "Alpha Chi Omega", "UYC", "Personal", "Appointments", "Work",
    "Photography", "Events", "Break/No School/Holidays", "Birthdays",
]

WEEKDAYS = {
    "monday": 0, "mon": 0,
    "tuesday": 1, "tues": 1, "tue": 1,
    "wednesday": 2, "wed": 2,
    "thursday": 3, "thurs": 3, "thu": 3,
    "friday": 4, "fri": 4,
    "saturday": 5, "sat": 5,
    "sunday": 6, "sun": 6,
}

MONTHS = {
    "january": 1, "jan": 1,
    "february": 2, "feb": 2,
    "march": 3, "mar": 3,
    "april": 4, "apr": 4,
    "may": 5,
    "june": 6, "jun": 6,
    "july": 7, "jul": 7,
    "august": 8, "aug": 8,
    "september": 9, "sep": 9, "sept": 9,
    "october": 10, "oct": 10,
    "november": 11, "nov": 11,
    "december": 12, "dec": 12,
}

CONNECTOR_WORDS = ("to", "until")

ALERT_UNIT_WORDS = {
    "minute": "minutes", "minutes": "minutes", "min": "minutes",
    "mins": "minutes",
    "hour": "hours", "hours": "hours", "hr": "hours", "hrs": "hours",
    "day": "days", "days": "days",
}

# "alert 15 min 1 hour" -> the word alert, then up to two amounts
ALERT_TRIGGERS = ("alert", "alerts")
ALERT_JOIN_WORDS = ("and", "or")

# "repeat weekly" -> the word Apple Calendar uses for how often
REPEAT_WORDS = {"weekly": "WEEKLY", "yearly": "YEARLY"}
REPEAT_TRIGGERS = ("repeat", "repeats")

# Words dropped from the title after everything else is pulled out
FILLER_WORDS = ("due", "on", "by", "next", "this", "at", "in", "remind", "me")

# Words that end a location
LOCATION_STOP_WORDS = ("due", "on", "by", "at", "in")


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def tokenize(text: str) -> list:
    """Turns text into a list of words. Commas count as spaces."""
    return text.replace(",", " ").split()


def mark_used(used: list, indices: list) -> None:
    """Marks every word at these positions as used."""
    for index in indices:
        used[index] = True


def calendar_name_words(name: str) -> list:
    """Splits a calendar name into words, skipping symbols like & and /."""
    words = []
    current_word = ""
    for character in name:
        if character.isalnum():
            current_word += character
        elif current_word != "":
            words.append(current_word)
            current_word = ""
    if current_word != "":
        words.append(current_word)
    return words


# ---------------------------------------------------------------------------
# Time helpers
# ---------------------------------------------------------------------------

def parse_time_or_bare(token: str):
    """
    Reads one word as a time, like "4", "4pm" or "4:30pm".
    Returns a dictionary with hour, minute and meridiem (None if there is
    no am/pm). Returns None if the word is not a time.
    """
    lowered = token.lower()
    meridiem = None
    number_part = lowered
    if lowered.endswith("am"):
        meridiem = "am"
        number_part = lowered[:-2]
    elif lowered.endswith("pm"):
        meridiem = "pm"
        number_part = lowered[:-2]

    if number_part == "":
        return None

    parts = number_part.split(":")
    if len(parts) > 2:
        return None
    hour_part = parts[0]
    minute_part = "0"
    if len(parts) == 2:
        minute_part = parts[1]

    if not hour_part.isdigit():
        return None
    if minute_part != "" and not minute_part.isdigit():
        return None

    hour = int(hour_part)
    minute = 0
    if minute_part != "":
        minute = int(minute_part)
    if hour < 1 or hour > 12 or minute > 59:
        return None

    return {"hour": hour, "minute": minute, "meridiem": meridiem}


def parse_hyphen_range_token(token: str):
    """
    Reads a range written as one word, like "3-4pm".
    Returns (start_info, end_info), or None if it is not a range.
    """
    parts = token.split("-")
    if len(parts) != 2:
        return None
    start_info = parse_time_or_bare(parts[0])
    end_info = parse_time_or_bare(parts[1])
    if start_info is None or end_info is None:
        return None
    if end_info["meridiem"] is None:
        return None
    return start_info, end_info


def is_bare_meridiem_word(token: str) -> bool:
    """Checks if the word is just "am" or "pm"."""
    return token.lower() in ("am", "pm")


def build_time(hour: int, minute: int, meridiem: str):
    """Turns a 12-hour time into a 24-hour datetime.time."""
    if meridiem == "pm" and hour != 12:
        hour += 12
    if meridiem == "am" and hour == 12:
        hour = 0
    return datetime(2000, 1, 1, hour, minute).time()


def build_range(start_info: dict, end_info: dict):
    """
    Turns start and end info into (start_time, end_time).
    If the start has no am/pm, it uses the end's ("3-4pm" -> 3pm to 4pm).
    """
    start_meridiem = start_info["meridiem"] or end_info["meridiem"]
    start_time = build_time(
        start_info["hour"], start_info["minute"], start_meridiem
    )
    end_time = build_time(
        end_info["hour"], end_info["minute"], end_info["meridiem"]
    )
    return start_time, end_time


def find_time(tokens: list, used: list):
    """
    Finds a time like "4pm" or a range like "3-4pm" or "3 to 4pm".
    Skips words already used.
    Returns (start_time, end_time, used_indices).
    end_time is None if there is no range. Both are None if no time.
    """
    # A range written as one word ("3-4pm") is checked first
    for index in range(len(tokens)):
        if used[index]:
            continue
        range_info = parse_hyphen_range_token(tokens[index])
        if range_info is not None:
            start_time, end_time = build_range(range_info[0], range_info[1])
            return start_time, end_time, [index]

    index = 0
    while index < len(tokens):
        if used[index]:
            index += 1
            continue

        start_info = parse_time_or_bare(tokens[index])
        if start_info is None:
            index += 1
            continue

        used_indices = [index]
        next_index = index + 1

        # "4 pm" written as two words
        if (start_info["meridiem"] is None
                and next_index < len(tokens)
                and not used[next_index]
                and is_bare_meridiem_word(tokens[next_index])):
            start_info["meridiem"] = tokens[next_index].lower()
            used_indices.append(next_index)
            next_index += 1

        # "3 to 4pm" uses a connector word
        has_connector = False
        if (next_index < len(tokens)
                and not used[next_index]
                and tokens[next_index].lower() in CONNECTOR_WORDS):
            has_connector = True
            used_indices.append(next_index)
            next_index += 1

        # A bare number with no am/pm and no connector could be part of a
        # date, like the 6 in "Nov 6 2pm", so skip it
        if not has_connector and start_info["meridiem"] is None:
            index += 1
            continue

        if next_index < len(tokens) and not used[next_index]:
            end_info = parse_time_or_bare(tokens[next_index])
            if end_info is not None and end_info["meridiem"] is not None:
                used_indices.append(next_index)
                start_time, end_time = build_range(start_info, end_info)
                return start_time, end_time, used_indices

        if start_info["meridiem"] is not None:
            start_time = build_time(
                start_info["hour"], start_info["minute"],
                start_info["meridiem"]
            )
            return start_time, None, used_indices

        index += 1

    return None, None, []


def find_all_day(tokens: list, used: list):
    """
    Looks for "all day" (or "allday" / "all-day").
    Returns (True or False, used_indices).
    """
    for index in range(len(tokens)):
        if used[index]:
            continue
        word = tokens[index].lower()
        if word in ("allday", "all-day"):
            return True, [index]
        if (word == "all"
                and index + 1 < len(tokens)
                and not used[index + 1]
                and tokens[index + 1].lower() == "day"):
            return True, [index, index + 1]
    return False, []


def is_event(text: str) -> bool:
    """A message is an event if it has a clock time or says "all day"."""
    tokens = tokenize(text)
    used = [False] * len(tokens)
    all_day, all_day_indices = find_all_day(tokens, used)
    start_time, end_time, time_indices = find_time(tokens, used)
    return all_day or start_time is not None


# ---------------------------------------------------------------------------
# Date helpers
# ---------------------------------------------------------------------------

def parse_slash_date_token(token: str):
    """
    Reads a date like "11/6" or "11/6/2027".
    Returns (year, month, day), or None if the word is not a slash date.
    """
    slash_count = token.count("/")
    if slash_count != 1 and slash_count != 2:
        return None
    parts = token.split("/")
    for part in parts:
        if not part.isdigit():
            return None
    month = int(parts[0])
    day = int(parts[1])
    if len(parts) == 3:
        year = int(parts[2])
        if year < 100:
            year += 2000
    else:
        year = datetime.now().year
    return year, month, day


def day_token_to_number(token: str):
    """Reads a day of the month like "6" or "6th". Returns None if not."""
    lowered = token.lower()
    for suffix in ("st", "nd", "rd", "th"):
        if lowered.endswith(suffix) and lowered[:-2].isdigit():
            return int(lowered[:-2])
    if token.isdigit():
        return int(token)
    return None


def compute_weekday_date(weekday_index: int, explicit_next: bool):
    """Gets the next date that falls on the given weekday."""
    today = datetime.now()
    days_ahead = weekday_index - today.weekday()
    if days_ahead < 0:
        days_ahead += 7
    if days_ahead == 0 and explicit_next:
        days_ahead = 7
    return today + timedelta(days=days_ahead)


def find_date(tokens: list, used: list):
    """
    Finds a date. Skips words already used. Order of checking:
    slash date, month name, today/tomorrow, weekday.
    Returns (date, used_indices). With no date found, it returns today.
    """
    for index in range(len(tokens)):
        if used[index]:
            continue
        parsed = parse_slash_date_token(tokens[index])
        if parsed is not None:
            year, month, day = parsed
            return datetime(year, month, day).date(), [index]

    index = 0
    while index < len(tokens) - 1:
        if not used[index]:
            month_number = MONTHS.get(tokens[index].lower().rstrip("."))
            if month_number is not None and not used[index + 1]:
                day_number = day_token_to_number(tokens[index + 1])
                if day_number is not None:
                    used_indices = [index, index + 1]
                    year = datetime.now().year
                    year_index = index + 2
                    if (year_index < len(tokens)
                            and not used[year_index]
                            and tokens[year_index].isdigit()
                            and len(tokens[year_index]) == 4):
                        year = int(tokens[year_index])
                        used_indices.append(year_index)
                    found_date = datetime(year, month_number, day_number)
                    return found_date.date(), used_indices
        index += 1

    for index in range(len(tokens)):
        if used[index]:
            continue
        lowered = tokens[index].lower()
        if lowered == "today" or lowered == "tonight":
            return datetime.now().date(), [index]
        if lowered == "tomorrow":
            return (datetime.now() + timedelta(days=1)).date(), [index]

    for index in range(len(tokens)):
        if used[index]:
            continue
        lowered = tokens[index].lower()
        if lowered in WEEKDAYS:
            explicit_next = (index > 0
                             and not used[index - 1]
                             and tokens[index - 1].lower() == "next")
            used_indices = [index]
            if explicit_next:
                used_indices = [index - 1, index]
            found_date = compute_weekday_date(WEEKDAYS[lowered], explicit_next)
            return found_date.date(), used_indices

    return datetime.now().date(), []


# ---------------------------------------------------------------------------
# Location, alert and repeat helpers
# ---------------------------------------------------------------------------

def find_location(tokens: list, used: list):
    """
    Finds a location after "at", "in" or "@".
    It stops at a stop word, a weekday, or a word already used.
    Returns (location, used_indices).
    """
    for index in range(len(tokens)):
        if used[index]:
            continue
        if tokens[index].lower() not in ("at", "in", "@"):
            continue

        location_words = []
        used_indices = [index]
        scan_index = index + 1
        while scan_index < len(tokens):
            if used[scan_index]:
                break
            lowered = tokens[scan_index].lower()
            if lowered in LOCATION_STOP_WORDS or lowered in WEEKDAYS:
                break
            location_words.append(tokens[scan_index])
            used_indices.append(scan_index)
            scan_index += 1

        if location_words:
            return " ".join(location_words), used_indices

    return "", []


def read_alert_amount(tokens: list, used: list, index: int):
    """
    Reads an amount like "15 min" or "1 hour" at this position.
    Returns a timedelta, or None if the words there are not an amount.
    """
    if index + 1 >= len(tokens):
        return None
    if used[index] or used[index + 1]:
        return None
    if not tokens[index].isdigit():
        return None
    unit_word = tokens[index + 1].lower()
    if unit_word not in ALERT_UNIT_WORDS:
        return None
    unit = ALERT_UNIT_WORDS[unit_word]
    return timedelta(**{unit: int(tokens[index])})


def find_alerts(tokens: list, used: list):
    """
    Finds up to two alerts. They can be written two ways:
      "alert 15 min 1 hour"  (the word alert, then up to two amounts)
      "10 minutes before"
    Returns (list_of_timedeltas, used_indices).
    """
    alerts = []
    used_indices = []
    index = 0
    while index < len(tokens) and len(alerts) < 2:
        if used[index]:
            index += 1
            continue

        if tokens[index].lower() in ALERT_TRIGGERS:
            used_indices.append(index)
            scan = index + 1
            while len(alerts) < 2:
                start = scan
                # allow "alert 15 min and 1 hour"
                if (alerts
                        and start < len(tokens)
                        and not used[start]
                        and tokens[start].lower() in ALERT_JOIN_WORDS):
                    start += 1
                amount = read_alert_amount(tokens, used, start)
                if amount is None:
                    break
                alerts.append(amount)
                used_indices += list(range(scan, start + 2))
                scan = start + 2
            index = scan
            continue

        amount = read_alert_amount(tokens, used, index)
        if (amount is not None
                and index + 2 < len(tokens)
                and not used[index + 2]
                and tokens[index + 2].lower() == "before"):
            alerts.append(amount)
            used_indices += [index, index + 1, index + 2]
            index += 3
            continue

        index += 1
    return alerts, used_indices


def find_repeat(tokens: list, used: list):
    """
    Finds "repeat weekly" or "repeat yearly".
    Returns ("WEEKLY" or "YEARLY" or "", used_indices).
    """
    for index in range(len(tokens) - 1):
        if used[index] or used[index + 1]:
            continue
        if (tokens[index].lower() in REPEAT_TRIGGERS
                and tokens[index + 1].lower() in REPEAT_WORDS):
            return REPEAT_WORDS[tokens[index + 1].lower()], [index, index + 1]
    return "", []


# ---------------------------------------------------------------------------
# Title and full event parser
# ---------------------------------------------------------------------------

def build_title(tokens: list, used: list) -> str:
    """Joins the words that are not used and not filler words."""
    kept_words = []
    for index in range(len(tokens)):
        if used[index]:
            continue
        if tokens[index].lower() in FILLER_WORDS:
            continue
        kept_words.append(tokens[index])
    title = " ".join(kept_words).strip()
    if title == "":
        title = " ".join(tokens)
    return title


def parse_event_text(raw: str) -> dict:
    """
    Reads one sentence and pulls out the event details.
    Example: "chem lab Friday at 4pm in Willard alert 15 min 1 hour"
    The details can come in any order. Returns a dictionary with:
    title, location, date, start_time, end_time, alerts, repeat.
    """
    tokens = tokenize(raw)
    used = [False] * len(tokens)

    # Repeat and alerts go first so a location can't swallow them
    repeat, repeat_indices = find_repeat(tokens, used)
    mark_used(used, repeat_indices)

    alerts, alert_indices = find_alerts(tokens, used)
    mark_used(used, alert_indices)

    event_date, date_indices = find_date(tokens, used)
    mark_used(used, date_indices)

    # "all day" means no start or end time
    all_day, all_day_indices = find_all_day(tokens, used)
    mark_used(used, all_day_indices)

    start_time = None
    end_time = None
    if not all_day:
        start_time, end_time, time_indices = find_time(tokens, used)
        mark_used(used, time_indices)

    location, location_indices = find_location(tokens, used)
    mark_used(used, location_indices)

    return {
        "title": build_title(tokens, used),
        "location": location,
        "date": event_date,
        "start_time": start_time,
        "end_time": end_time,
        "alerts": alerts,
        "repeat": repeat,
    }


# ---------------------------------------------------------------------------
# Calendar matching
# ---------------------------------------------------------------------------

def acronym(name: str) -> str:
    """Makes an acronym from a calendar name: "Alpha Chi Omega" -> "aco"."""
    letters = ""
    for word in calendar_name_words(name):
        letters += word[0]
    return letters.lower()


def choose_calendar(user_input: str) -> str:
    """
    Matches what the user typed to a calendar. Checks in this order:
    exact name, acronym, starts with, then contains. Ignores capitals.
    Returns "Personal" if nothing matches.
    """
    cleaned_input = user_input.strip().lower()
    if cleaned_input == "":
        return "Personal"

    for calendar in CALENDARS:
        if calendar.lower() == cleaned_input:
            return calendar

    for calendar in CALENDARS:
        if acronym(calendar) == cleaned_input:
            return calendar

    for calendar in CALENDARS:
        if calendar.lower().startswith(cleaned_input):
            return calendar

    for calendar in CALENDARS:
        if cleaned_input in calendar.lower() or calendar.lower() in cleaned_input:
            return calendar

    return "Personal"


# ---------------------------------------------------------------------------
# AppleScript (not part of the course)
# ---------------------------------------------------------------------------

def escape_quotes(text: str) -> str:
    """Puts a backslash before quotes so AppleScript doesn't break."""
    return text.replace('"', '\\"')


def create_calendar_event(title: str, calendar: str, event_date, start_time,
                          end_time=None, location: str = "", alerts=None,
                          repeat: str = "") -> bool:
    """
    Creates the event in Apple Calendar. With no start_time it is all day.
    repeat is "WEEKLY", "YEARLY", or "" for no repeat.
    Returns True if it worked.
    """
    if alerts is None:
        alerts = []

    if start_time:
        start_dt = datetime.combine(event_date, start_time)
        if end_time:
            end_dt = datetime.combine(event_date, end_time)
            if end_dt <= start_dt:
                end_dt += timedelta(days=1)
        else:
            end_dt = start_dt + timedelta(hours=1)
        date_format = "%A, %B %d, %Y %I:%M:%S %p"
        date_properties = (
            f'start date:date "{start_dt.strftime(date_format)}", '
            f'end date:date "{end_dt.strftime(date_format)}"'
        )
        all_day_line = ""
    else:
        start_str = event_date.strftime("%A, %B %d, %Y")
        date_properties = f'start date:date "{start_str}"'
        all_day_line = "set allday event of newEvent to true"

    location_property = ""
    if location:
        location_property = f', location:"{escape_quotes(location)}"'

    repeat_property = ""
    if repeat:
        repeat_property = f', recurrence:"FREQ={repeat};INTERVAL=1"'

    alert_lines = ""
    for alert in alerts:
        minutes_before = int(alert.total_seconds() // 60)
        alert_lines += (
            f'\n            make new display alarm at end of newEvent '
            f'with properties {{trigger interval:-{minutes_before}}}'
        )

    safe_title = escape_quotes(title)
    script = f'''
    tell application "Calendar"
        tell calendar "{calendar}"
            set newEvent to make new event with properties {{summary:"{safe_title}", {date_properties}{location_property}{repeat_property}}}
            {all_day_line}{alert_lines}
        end tell
    end tell
    '''

    result = subprocess.run(["osascript", "-e", script],
                            capture_output=True, text=True)
    if result.returncode != 0:
        print("AppleScript error (calendar):", result.stderr.strip())
        return False
    return True