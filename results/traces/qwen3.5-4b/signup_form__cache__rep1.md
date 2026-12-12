# signup_form · cache · rep 1: **PASS** (1.14 s, 0 model calls)

- **Task:** Create an account for first name "Priya", last name "Sharma", email "priya@example.com", country "India", team size "11-50", on the Pro plan, and do not subscribe to product news
- **Start page:** /signup.html
- **Expectation checked by the engine:** `{"text": "Account created"}`
- **Engine verdict:** done: replayed cached skill
- **Ground truth (app state after the run):** `{"signup": {"first": "Priya", "last": "Sharma", "email": "priya@example.com", "country": "India", "team": "11-50", "plan": "pro", "news": false}}` → PASS
- System prompt: see [SYSTEM_PROMPT.md](SYSTEM_PROMPT.md)

## Step 0: skill-cache replay (no model call)

### What the engine executed

- `[cache] fill ('textbox', 'First name') "Priya" -> e1: ok`
- `[cache] fill ('textbox', 'Last name') "Sharma" -> e2: ok`
- `[cache] fill ('textbox', 'Work email') "priya@example.com" -> e3: ok`
- `[cache] select ('combobox', 'Country') "India" -> e4: ok`
- `[cache] select ('combobox', 'Team size') "11-50" -> e5: ok`
- `[cache] click ('radio', 'Pro') "Pro" -> e7: ok`
- `[cache] uncheck ('checkbox', 'Send me product news') "Send me product news" -> e9: ok`
- `[cache] click ('checkbox', 'I agree to the Terms of Service') "I agree to the Terms of Service" -> e10: ok`
- `[cache] click ('button', 'Create account') "Create account" -> e11: ok`
