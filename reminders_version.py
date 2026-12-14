"""
reminders_version.py
Reads a task from one sentence and creates it in Apple Reminders.
"""

import subprocess
from datetime import datetime
from calendar_version import tokenize, find_date, find_time, mark_used

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# What you type at the end -> the exact list name in Apple Reminders.
# To add a list, add a line here.
REMINDER_LISTS = {
    "uni": "uni",
    "nms": "nms",
    "me": "me",
}

# Used when the sentence doesn't end with a list name
DEFAULT_LIST = "me"

# A sentence with one of these words is a task, like "report due friday"
TASK_WORDS = ("due", "by")

# Words dropped from the title after everything else is pulled out
FILLER_WORDS = ("due", "on", "by", "next", "this")


# ---------------------------------------------------------------------------
# Parsing helpers
# ---------------------------------------------------------------------------

def find_list(tokens: list, used: list):
    """
    Checks if the LAST word is a list name, like "uni".
    Returns (list_name, used_indices). Uses the default list if not.
    """
    last_index = len(tokens) - 1
    if last_index >= 0 and not used[last_index]:
        last_word = tokens[last_index].lower()
        if last_word in REMINDER_LISTS:
            return REMINDER_LISTS[last_word], [last_index]
    return REMINDER_LISTS[DEFAULT_LIST], []


def is_task_text(text: str) -> bool:
    """
    Checks if the sentence is clearly a task: it has "due" or "by" in it,
    or it ends with a list name like "uni".
    """
    tokens = tokenize(text)
    if len(tokens) == 0:
        return False
    if tokens[-1].lower() in REMINDER_LISTS:
        return True
    for token in tokens:
        if token.lower() in TASK_WORDS:
            return True
    return False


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


def parse_task_text(raw: str) -> dict:
    """
    Reads one sentence and pulls out the task details.
    Example: "chem lab report friday 6pm uni"
    Returns a dictionary with: title, date, time, list.
    time is None when no time was given.
    """
    tokens = tokenize(raw)
    used = [False] * len(tokens)

    list_name, list_indices = find_list(tokens, used)
    mark_used(used, list_indices)

    task_date, date_indices = find_date(tokens, used)
    mark_used(used, date_indices)

    due_time, unused_end, time_indices = find_time(tokens, used)
    mark_used(used, time_indices)

    # remove the "at" in "friday at 6pm"
    if len(time_indices) > 0:
        before_index = time_indices[0] - 1
        if (before_index >= 0
                and not used[before_index]
                and tokens[before_index].lower() == "at"):
            used[before_index] = True

    return {
        "title": build_title(tokens, used),
        "date": task_date,
        "time": due_time,
        "list": list_name,
    }


# ---------------------------------------------------------------------------
# AppleScript (not part of the course)
# ---------------------------------------------------------------------------

def escape_quotes(text: str) -> str:
    """Puts a backslash before quotes so AppleScript doesn't break."""
    return text.replace('"', '\\"')


def create_reminder_item(title: str, due_str: str, list_name: str) -> bool:
    """Makes the reminder in the given list with a due date."""
    safe_title = escape_quotes(title)

    script = f'''
    tell application "Reminders"
        tell list "{list_name}"
            make new reminder with properties {{name:"{safe_title}", due date:date "{due_str}"}}
        end tell
    end tell
    '''

    result = subprocess.run(["osascript", "-e", script],
                            capture_output=True, text=True)
    if result.returncode != 0:
        print("AppleScript error (reminders - create):",
              result.stderr.strip())
        return False
    return True


def create_reminder(title: str, due_date, list_name: str,
                    due_time=None) -> bool:
    """Makes the reminder in the given list, at due_time if there is one."""
    if due_time is None:
        due_str = due_date.strftime("%A, %B %d, %Y")
    else:
        due_dt = datetime.combine(due_date, due_time)
        due_str = due_dt.strftime("%A, %B %d, %Y %I:%M:%S %p")
    return create_reminder_item(title, due_str, list_name)