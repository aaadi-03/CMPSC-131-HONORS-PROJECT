"""
text_to_note.py

Type one sentence and this program makes an event or a task for you.
  - A clock time ("4pm", "3-4pm") or "all day" makes an EVENT in Calendar.
  - Anything else makes a TASK in Reminders.
  - A sentence with "due" or "by" in it, or that ends with a list name
    (uni, nms, me), is always a TASK, even if it has a time.

Events:
  "birthday dinner all day Saturday"
  "team meeting Monday 3-4pm at Willard repeat weekly"
  "mom's birthday all day 3/14 repeat yearly"
  "exam Friday 2pm alert 30 min 1 day"   (up to two alerts)

Tasks (end the sentence with a list name: uni, nms or me.
With no list name, the task goes in "me"):
  "finish reading ch 5 by Friday uni"
  "order shirts tomorrow nms"
  "chem report due friday 6pm"           (due at 6pm)
  "chem report friday 6pm uni"           (also a task, because of uni)
  "call the dentist Monday"              (no time, defaults to midnight)

Nothing is case-sensitive. Each run handles one item.

Shortcuts: if the sentence is passed in as a command-line argument, the
program skips the "which calendar?" question and picks the calendar by
matching the sentence instead.
"""

import sys
from calendar_version import (
    CALENDARS,
    choose_calendar,
    parse_event_text,
    create_calendar_event,
    is_event,
)
from reminders_version import (
    is_task_text,
    parse_task_text,
    create_reminder,
)


def determine_type(text: str) -> str:
    """
    Returns "task" if the sentence has "due" or "by", or ends with a list
    name (uni, nms, me). Otherwise it is an "event" if it has a time or
    "all day", else "task".
    """
    if is_task_text(text):
        return "task"
    if is_event(text):
        return "event"
    return "task"


def handle_event(text: str, interactive: bool = True) -> None:
    """Makes an event in Apple Calendar from the sentence."""
    parsed = parse_event_text(text)
    title = parsed["title"]
    location = parsed["location"]
    date = parsed["date"]
    start_time = parsed["start_time"]
    end_time = parsed["end_time"]
    alerts = parsed["alerts"]
    repeat = parsed["repeat"]

    if interactive:
        calendar_input = input(
            f'Which calendar should "{title}" go in? '
            f'({", ".join(CALENDARS)}): '
        )
    else:
        # No question is asked, so match the calendar from the sentence
        calendar_input = text

    calendar = choose_calendar(calendar_input)

    success = create_calendar_event(
        title, calendar, date, start_time, end_time, location, alerts, repeat
    )

    if not success:
        print("Something went wrong creating the event.")
        return

    if start_time and end_time:
        time_str = (f'{start_time.strftime("%I:%M %p")} - '
                    f'{end_time.strftime("%I:%M %p")}')
    elif start_time:
        time_str = start_time.strftime("%I:%M %p")
    else:
        time_str = "All Day"

    location_str = ""
    if location:
        location_str = f' ({location})'

    alerts_str = ""
    if alerts:
        minutes_list = []
        for alert in alerts:
            minutes_list.append(str(int(alert.total_seconds() // 60)))
        alerts_str = f' [alerts: {", ".join(minutes_list)} min before]'

    repeat_str = ""
    if repeat:
        repeat_str = f' [repeats {repeat.lower()}]'

    print(
        f'Event created: "{title}" on {date.strftime("%A, %B %d, %Y")} '
        f'at {time_str} in "{calendar}"{location_str}{alerts_str}'
        f'{repeat_str}.'
    )


def handle_task(text: str) -> None:
    """Makes a reminder from the sentence."""
    parsed = parse_task_text(text)
    title = parsed["title"]
    date = parsed["date"]
    due_time = parsed["time"]
    list_name = parsed["list"]

    success = create_reminder(title, date, list_name, due_time)

    if success:
        if due_time:
            time_str = f' at {due_time.strftime("%I:%M %p")}'
        else:
            time_str = ""
        print(f'Reminder created: "{title}" due '
              f'{date.strftime("%A, %B %d, %Y")}{time_str} ({list_name}).')
    else:
        print("Something went wrong creating the reminder.")


def send_to_calendar_or_reminders(text: str, interactive: bool = True) -> None:
    """Sends the sentence to the event or the task code."""
    if determine_type(text) == "event":
        handle_event(text, interactive=interactive)
    else:
        handle_task(text)


def main() -> None:
    """Gets one sentence, then makes the event or task."""
    if len(sys.argv) > 1:
        text = " ".join(sys.argv[1:]).strip()
        interactive = False
    else:
        text = input(
            'Enter a message (a time or "all day" means event, '
            'otherwise it is a task):\n'
            'event: "team meeting Friday at 4pm"\n'
            'task:  "finish reading ch 5 by Friday uni"\n>'
        ).strip()
        interactive = True

    if text == "":
        print("No message entered. Exiting.")
        return

    send_to_calendar_or_reminders(text, interactive=interactive)


if __name__ == "__main__":
    main()