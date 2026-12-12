# wizard_multistep · cache · rep 1: **PASS** (1.23 s, 0 model calls)

- **Task:** File an expense claim of "1850" for "Meals" with description "Team lunch with client" and project code "PRJ-204", certify it and submit
- **Start page:** /wizard.html
- **Expectation checked by the engine:** `{"text": "Claim submitted"}`
- **Engine verdict:** done: replayed cached skill
- **Ground truth (app state after the run):** `{"claim": {"amount": 1850, "category": "Meals", "desc": "Team lunch with client", "project": "PRJ-204"}}` → PASS
- System prompt: see [SYSTEM_PROMPT.md](SYSTEM_PROMPT.md)

## Step 0: skill-cache replay (no model call)

### What the engine executed

- `[cache] select ('combobox', 'Category') "Meals" -> e2: ok`
- `[cache] click ('button', 'Next') "Next" -> e3: ok`
- `[cache] fill ('spinbutton', 'Amount (₹)') "1850" -> e1: ok`
- `[cache] select ('combobox', 'Category') "Meals" -> e2: ok`
- `[cache] click ('button', 'Next') "Next" -> e3: ok`
- `[cache] fill ('textbox', 'Description') "Team lunch with client" -> e4: ok`
- `[cache] fill ('textbox', 'Project code') "PRJ-204" -> e5: ok`
- `[cache] click ('button', 'Next') "Next" -> e7: ok`
- `[cache] check ('checkbox', 'I certify this expense is accurate') "I certify this expense is accurate" -> e8: ok`
- `[cache] click ('button', 'Submit claim') "Submit claim" -> e10: ok`
