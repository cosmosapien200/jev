"""Run a natural-language browser task with an Ollama model through JEV."""
from __future__ import annotations

import argparse
import asyncio
import os
import re
from dataclasses import dataclass
from pathlib import Path

from playwright.async_api import async_playwright

from .engine import Engine, TaskReport
from .llm import make_llm
from .runlog import RunLogger
from .skills import SkillCache


_SEND_TASK = re.compile(
    r'^\s*(?:send|text|message)(?:\s+a\s+message)?\s+'
    r'["“](?P<body>.+?)["”]\s+to\s+["“](?P<recipient>.+?)["”]\s*[.!]?\s*$',
    re.IGNORECASE,
)
_SEND_GROUP = re.compile(
    r'^\s*(?:send|text|message)(?:\s+a\s+message)?\s+'
    r'["“](?P<body>.+?)["”]\s+to\s+'
    r'(?P<recipient>everyone(?:\s+in\s+the\s+page)?|all\s+contacts|all\s+of\s+them)\s*[.!]?\s*$',
    re.IGNORECASE,
)
_SEND_GROUP_NATURAL = re.compile(
    r"^\s*(?:send|text)\s+(?:a\s+)?message\s+to\s+"
    r"(?P<recipient>everyone(?:\s+in\s+the\s+page)?|all\s+contacts|all\s+of\s+them)\s+"
    r"(?P<body>.+?)\s*[.!]?\s*$",
    re.IGNORECASE,
)


@dataclass
class MessageRequest:
    recipient: str | None
    body: str = ""
    draft: str | None = None


_GROUP_NAMES = ("everyone in the page", "all contacts", "all of them", "everyone")


def _question_body(body: str, ask_if: bool = False) -> str:
    body = body.strip().rstrip(".!?")
    if ask_if:
        substitutions = (
            (r"^(?:they|he|she) are\s+", "Are you "),
            (r"^(?:they|he|she) is\s+", "Are you "),
            (r"^(?:they|he|she) can\s+", "Can you "),
            (r"^(?:they|he|she) will\s+", "Will you "),
            (r"^(?:they|he|she) have\s+", "Have you "),
            (r"^(?:they|he|she) do\s+", "Do you "),
        )
        for pattern, replacement in substitutions:
            if re.search(pattern, body, re.IGNORECASE):
                body = re.sub(pattern, replacement, body, count=1, flags=re.IGNORECASE)
                break
        else:
            body = f"Could you let me know if {body}?"
            return body
    else:
        body = re.sub(r"^to\s+", "", body, flags=re.IGNORECASE)
        if not re.match(r"^(could|can|would|will|are|do|please)\b", body, re.IGNORECASE):
            body = f"Could you {body}"
    body = body[0].upper() + body[1:] if body else body
    return body if body.endswith("?") else f"{body}?"


def _about_body(body: str) -> str:
    body = body.strip().rstrip(".!?")
    body = re.sub(r"^(?:a\s+)?follow[- ]?up\s+(?:on|about)\s+", "", body, flags=re.IGNORECASE)
    body = re.sub(r"^about\s+", "", body, flags=re.IGNORECASE)
    return f"Could we follow up on {body}?"


def _reminder_body(body: str) -> str:
    body = body.strip().rstrip(".!?")
    for pattern, prefix in (
        (r"^(?:please\s+)?reminding them of\s+", "Reminder about "),
        (r"^(?:please\s+)?remind(?:ing)? everyone of\s+", "Reminder about "),
        (r"^(?:please\s+)?reminding them to\s+", "Reminder to "),
    ):
        if re.search(pattern, body, re.IGNORECASE):
            body = re.sub(pattern, "", body, count=1, flags=re.IGNORECASE)
            return f"{prefix}{body[0].lower() + body[1:] if body else body}."
    return f"Reminder: {body}."


async def _conversation_contacts(page) -> list[str]:
    navs = page.get_by_role("navigation", name=re.compile(r"conversation|contact|chat", re.IGNORECASE))
    if await navs.count() != 1:
        return []
    buttons = await navs.get_by_role("button").all()
    names = [(await button.inner_text()).strip() for button in buttons]
    return list(dict.fromkeys(name for name in names if name))


async def _send_one_message(engine: Engine, page, recipient: str, body: str) -> TaskReport:
    """Send one exact message only after verifying the selected conversation and field."""
    report = TaskReport()
    snap = await engine.ex.observe()
    contacts = [e for e in snap.elements
                if e["role"] in ("button", "link", "tab")
                and (e["name"] or "").strip().casefold() == recipient.strip().casefold()]
    if len(contacts) != 1:
        report.reason = f'expected one exact contact named "{recipient}", found {len(contacts)}'
        return report

    stage = await engine.run_actions([{"op": "click", "id": contacts[0]["id"]}], repair=False)
    report.actions += stage.actions
    if stage.status != "done":
        report.status, report.reason, report.pending = stage.status, stage.reason, stage.pending
        return report

    try:
        await page.get_by_role("heading", name=re.compile(re.escape(recipient), re.IGNORECASE)).first.wait_for(timeout=3000)
    except Exception:
        report.reason = f'could not verify a conversation heading for "{recipient}"'
        return report

    snap = await engine.ex.observe()
    fields = [e for e in snap.elements if e["role"] == "textbox"
              and re.search(r"message|compose", f'{e["name"]} {e.get("ctx", "")}', re.IGNORECASE)]
    if len(fields) != 1:
        report.reason = f'expected one message field in "{recipient}" conversation, found {len(fields)}'
        return report

    stage = await engine.run_actions([{"op": "fill", "id": fields[0]["id"], "value": body}], repair=False)
    report.actions += stage.actions
    if stage.status != "done":
        report.status, report.reason, report.pending = stage.status, stage.reason, stage.pending
        return report

    field = engine.ex._locator(snap, fields[0]["id"])
    entered = await field.evaluate("el => el.isContentEditable ? el.innerText : el.value")
    if entered.strip() != body:
        report.reason = "message field did not retain the exact requested text"
        return report

    send_buttons = [e for e in snap.elements if e["role"] == "button"
                    and re.search(r"\bsend\b", e["name"] or "", re.IGNORECASE)]
    if len(send_buttons) != 1:
        report.reason = f'expected one Send button in "{recipient}" conversation, found {len(send_buttons)}'
        return report

    sent = await engine.run_actions(
        [{"op": "click", "id": send_buttons[0]["id"], "confirmed": True}],
        expect={"text": body}, repair=False
    )
    sent.actions = report.actions + sent.actions
    if sent.status == "done":
        sent.reason = f'message sent to "{recipient}"; {sent.reason}'
    return sent


async def _send_message(engine: Engine, page, recipient: str | None, body: str) -> TaskReport:
    """Send to one exact contact, or to every contact in an accessible Conversations/Chats nav."""
    recipients = [recipient] if recipient else []
    if not recipient:
        recipients = await _conversation_contacts(page)
        if not recipients:
            return TaskReport(reason="could not identify contacts in one accessible conversations list")

    all_actions: list[str] = []
    sent_count = 0
    for name in recipients:
        result = await _send_one_message(engine, page, name, body)
        all_actions.extend(result.actions)
        if result.status != "done":
            result.actions = all_actions
            result.reason = f'failed on recipient "{name}" after sending to {sent_count} of {len(recipients)}: {result.reason}'
            return result
        sent_count += 1
    return TaskReport(status="done", reason=f"message sent to {sent_count} contact(s)", actions=all_actions)


async def _compose_message(llm, intent: str) -> str:
    schema = {
        "type": "object",
        "properties": {"body": {"type": "string"}},
        "required": ["body"],
    }
    call = await llm.chat_json(
        [
            {"role": "system", "content": (
                "Write only the requested short message body. Do not add a greeting, explanation, "
                "date, reason, policy, or other facts that the user did not provide."
            )},
            {"role": "user", "content": intent},
        ],
        schema,
        max_tokens=180,
    )
    body = str(call.content.get("body", "")).strip()
    if not body:
        raise ValueError("Ollama returned an empty message draft")
    return body


def _known_group(value: str) -> bool:
    return value.strip().strip('"“”').casefold() in _GROUP_NAMES


def _contact_prefix(text: str, contacts: list[str]) -> tuple[str, str] | None:
    words = text.strip().split()
    found: list[tuple[int, str, str]] = []
    for n in range(1, len(words) + 1):
        typed = " ".join(words[:n]).strip('"“” ,')
        tail = " ".join(words[n:]).strip()
        if len(typed) < 3:
            continue
        matches = [name for name in contacts if name.casefold().startswith(typed.casefold())]
        if len(matches) == 1:
            found.append((n, matches[0], tail))
    if not found:
        return None
    _, name, tail = max(found, key=lambda item: item[0])
    return name, tail


def _contact_suffix(text: str, contacts: list[str]) -> tuple[str, str] | None:
    found: list[tuple[int, str, str]] = []
    for name in contacts:
        words = name.split()
        for n in range(1, len(words) + 1):
            typed = " ".join(words[:n])
            match = re.search(rf"\bto\s+[\"“]?{re.escape(typed)}[\"”]?\s*[.!]?\s*$", text, re.IGNORECASE)
            if match:
                found.append((n, name, text[:match.start()].strip()))
    if not found:
        return None
    _, name, body = max(found, key=lambda item: item[0])
    return name, body


def _clean_quoted(text: str) -> str:
    text = text.strip()
    if len(text) >= 2 and text[0] in '"“' and text[-1] in '"”':
        return text[1:-1].strip()
    return text


def _parse_verb_message(task: str, contacts: list[str]) -> MessageRequest | None:
    verb_match = re.match(r"^\s*(send|text|message|notify|tell)\s+", task, re.IGNORECASE)
    if not verb_match:
        return None
    verb = verb_match.group(1).lower()
    rest = task[verb_match.end():].strip().rstrip(".!?")

    # Exact message text, with a named contact or group at the end.
    match = _SEND_GROUP.fullmatch(task) or _SEND_TASK.fullmatch(task)
    if match:
        recipient, body = match.group("recipient"), match.group("body")
        return MessageRequest(None if _known_group(recipient) else recipient, body)

    # Group notices such as "notify everyone that ..." and reminders about an event.
    for group in _GROUP_NAMES:
        prefix = re.match(rf'^["“]?{re.escape(group)}["”]?\s+(that|about|reminding)\s+(.+)$', rest, re.IGNORECASE)
        if prefix:
            connector, body = prefix.groups()
            if connector.lower() == "that":
                return MessageRequest(None, _clean_quoted(body))
            return MessageRequest(None, _reminder_body(body))

    natural_group = _SEND_GROUP_NATURAL.fullmatch(task)
    if natural_group:
        return MessageRequest(None, _reminder_body(natural_group.group("body")))

    # Parse contact-first commands: "send Dan Wu a notice" or "notify Alice that ...".
    leading = _contact_prefix(rest, contacts)
    if leading:
        recipient, clause = leading
        clause = clause.strip()
        if not clause:
            return None
        connector = re.match(r"^(?:saying|that)\s+(.+)$", clause, re.IGNORECASE)
        if connector:
            return MessageRequest(recipient, _clean_quoted(connector.group(1)))
        about = re.match(r"^(?:about|regarding)\s+(.+)$", clause, re.IGNORECASE)
        if about:
            return MessageRequest(recipient, draft=f"Write a concise message to {recipient} about {about.group(1)}")
        clause = re.sub(r"^(?:a\s+)?message\s+", "", clause, flags=re.IGNORECASE)
        if clause.startswith(('"', '“')):
            return MessageRequest(recipient, _clean_quoted(clause))
        return MessageRequest(recipient, draft=f"Write a concise message to {recipient} with this intent: {clause}")

    # Parse description-first commands: "send a termination notice to Alice Chen".
    trailing = _contact_suffix(rest, contacts)
    if trailing:
        recipient, description = trailing
        description = re.sub(r"^(?:a\s+)?message\s+", "", description, flags=re.IGNORECASE)
        if description.startswith(('"', '“')):
            return MessageRequest(recipient, _clean_quoted(description))
        return MessageRequest(recipient, draft=f"Write a concise message to {recipient} with this intent: {description}")

    if _known_group(rest.split()[0] if rest.split() else ""):
        return MessageRequest(None, draft=f"Write a concise group message for this intent: {rest}")
    return None


def _task_details(task: str, contacts: list[str]) -> tuple[dict | None, MessageRequest | None]:
    message = _parse_verb_message(task, contacts)
    if message:
        return None, message
    details = _parse_ask(task, contacts)
    if details:
        recipient, body = details
        return {"text": body}, MessageRequest(recipient, body)
    if re.search(r"\b(send|text|message|notify|tell)\b|^\s*ask\b", task, re.IGNORECASE):
        raise ValueError("could not identify the recipient and message; name a contact shown in the Conversations list")
    return None, None


def _parse_ask(task: str, contacts: list[str]) -> tuple[str | None, str] | None:
    text = task.strip()
    if not re.match(r"^ask\b", text, re.IGNORECASE):
        return None
    tail = re.sub(r"^ask\s+", "", text, count=1, flags=re.IGNORECASE).strip()

    # A group recipient can be at the front: "ask everyone if ...".
    group = re.match(r"^(everyone|all contacts|all of them)\s+(to|if|about|whether)\s+(.+)$", tail, re.IGNORECASE)
    if group:
        _, connector, body = group.groups()
        if connector.lower() == "if":
            return None, _question_body(body, ask_if=True)
        if connector.lower() in ("about", "whether"):
            return None, _about_body(body)
        return None, _question_body(body)

    # Match an exact or uniquely shortened visible contact before parsing the request clause.
    words = tail.split()
    candidates = []
    for n in range(1, len(words) + 1):
        typed_name = " ".join(words[:n]).strip(",")
        remainder = " ".join(words[n:]).strip()
        if len(typed_name) < 3:
            continue
        clause = re.match(r"^(to|if|about|whether|regarding)\s+(.+)$", remainder, re.IGNORECASE)
        if not clause:
            continue
        matching = [name for name in contacts if name.casefold().startswith(typed_name.casefold())]
        if len(matching) == 1:
            candidates.append((n, matching[0], clause.group(1).lower(), clause.group(2)))
    if candidates:
        _, recipient, connector, body = max(candidates, key=lambda c: c[0])
        if connector == "if":
            return recipient, _question_body(body, ask_if=True)
        if connector in ("about", "whether", "regarding"):
            return recipient, _about_body(body)
        return recipient, _question_body(body)

    # Also accept "ask <request> to <contact>" where the recipient is at the end.
    suffix_matches = []
    for name in contacts:
        for n in range(1, len(name.split()) + 1):
            typed_name = " ".join(name.split()[:n])
            suffix = re.search(rf"\b(to|about|regarding)\s+{re.escape(typed_name)}\s*$", tail, re.IGNORECASE)
            if suffix:
                request = tail[:suffix.start()].strip()
                if request:
                    suffix_matches.append((n, name, suffix.group(1).lower(), request))
    if suffix_matches:
        _, recipient, _, request = max(suffix_matches, key=lambda c: c[0])
        return recipient, _about_body(request)
    return None


async def _run(args: argparse.Namespace, first_task: str) -> int:
    logger = RunLogger()
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=not args.show_browser)
        page = await (await browser.new_context(viewport={"width": 1280, "height": 900})).new_page()
        llm = make_llm(f"ollama:{args.model}")
        llm.on_event = logger.record
        engine = Engine(
            page,
            llm,
            skills=SkillCache(Path(os.environ.get("JEV_SKILLS", Path.home() / ".cache" / "jev_skills.json"))),
            guard="block",
            on_event=logger.record,
        )
        try:
            await page.goto(args.url, wait_until="domcontentloaded")
            await engine.ex.settle()
            logger.record("browser.navigate", {"input": {"url": args.url},
                                                 "output": {"url": page.url, "title": await page.title()}})
            task = first_task
            while True:
                if not task:
                    try:
                        task = input("\nJEV is ready. Next request (blank or 'quit' closes the browser): ").strip()
                    except EOFError:
                        break
                if not task or task.lower() in ("quit", "exit"):
                    break
                logger.record("user.request", {"task": task})
                try:
                    expect, message = _task_details(task, await _conversation_contacts(page))
                except ValueError as ex:
                    logger.record("request.rejected", {"task": task, "reason": str(ex)})
                    print(f"Can't run that request: {ex}")
                    task = ""
                    continue

                if message:
                    try:
                        if message.draft:
                            message.body = await _compose_message(llm, message.draft)
                        target = message.recipient or "all contacts"
                        logger.record("message.plan", {"recipient": target, "body": message.body,
                                                       "draft_intent": message.draft})
                        print(f'Sending to {target}: {message.body}')
                        report = await _send_message(engine, page, message.recipient, message.body)
                    except Exception as ex:
                        logger.record("message.error", {"task": task, "error": str(ex)})
                        print(f"Message not sent: {ex}")
                        task = ""
                        continue
                else:
                    report = await engine.run_task(task, expect=expect, max_steps=args.max_steps)
                while report.status == "needs_confirmation":
                    print("JEV paused before a send/delete/pay action.")
                    if message:
                        print(f'Target: {message.recipient or "all contacts"} | Message: {message.body}')
                    print("Check the recipient and message in the browser before approving.")
                    if input("Allow this action? [y/N] ").strip().lower() != "y":
                        break
                    pending = [dict(a) for a in report.pending]
                    if not pending:
                        report.status, report.reason = "fail", "confirmation had no pending action to resume"
                        break
                    pending[0]["confirmed"] = True
                    previous_actions = report.actions
                    report = await engine.run_actions(pending, expect)
                    report.actions = previous_actions + report.actions
                print(f"Status: {report.status} — {report.reason}")
                for action in report.actions:
                    print(f"  {action}")
                task = ""
            print("Closing JEV browser session.")
            return 0
        finally:
            try:
                await llm.aclose()
            except asyncio.CancelledError:
                pass
            try:
                await browser.close()
            except asyncio.CancelledError:
                pass
            logger.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Ask an Ollama model to carry out a browser task with JEV.")
    parser.add_argument("--model", required=True, help="installed Ollama model name, as shown by `ollama list`")
    parser.add_argument("--url", default="http://127.0.0.1:8765/chat.html", help="page for JEV to open")
    parser.add_argument("--show-browser", action="store_true", help="show the controlled browser window")
    parser.add_argument("--max-steps", type=int, default=8)
    parser.add_argument("task", nargs="*", help="task text; omit to be prompted")
    args = parser.parse_args()
    task = " ".join(args.task).strip()
    try:
        result = asyncio.run(_run(args, task))
    except KeyboardInterrupt:
        print("\nClosing JEV browser session.")
        return
    raise SystemExit(result)


if __name__ == "__main__":
    main()
