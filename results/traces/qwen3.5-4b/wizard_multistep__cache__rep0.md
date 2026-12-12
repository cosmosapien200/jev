# wizard_multistep · cache · rep 0: **PASS** (0.99 s, 0 model calls)

- **Task:** File an expense claim of "1850" for "Meals" with description "Team lunch with client" and project code "PRJ-204", certify it and submit
- **Start page:** /wizard.html
- **Expectation checked by the engine:** `{"text": "Claim submitted"}`
- **Engine verdict:** done: replayed cached skill (path 1)
- **Ground truth (app state after the run):** `{"claim": {"amount": 1850, "category": "Meals", "desc": "Team lunch with client", "project": "PRJ-204"}}` → PASS
- System prompt: see [SYSTEM_PROMPT.md](SYSTEM_PROMPT.md)

## Step 0: skill-cache replay, remembered path 1 (no model call)

### What the engine executed

- `[path 1/2] select ('combobox', 'Category') "Meals" -> e2: ok`
- `[path 1/2] fill ('spinbutton', 'Amount (₹)') "1850" -> e1: ok`
- `[path 1/2] click ('button', 'Next') "Next" -> e3: ok`
- `[path 1/2] fill ('textbox', 'Description') "Team lunch with client" -> e4: ok`
- `[path 1/2] fill ('textbox', 'Project code') "PRJ-204" -> e5: ok`
- `[path 1/2] click ('button', 'Next') "Next" -> e7: ok`
- `[path 1/2] check ('checkbox', 'I certify this expense is accurate') "I certify this expense is accurate" -> e8: ok`
- `[path 1/2] click ('button', 'Submit claim') "Submit claim" -> e10: ok`
