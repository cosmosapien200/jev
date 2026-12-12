# table_role · cache · rep 2: **PASS** (0.39 s, 0 model calls)

- **Task:** Change the role of "Eve Moss" to "Editor"
- **Start page:** /users.html
- **Expectation checked by the engine:** `{"text": "Role updated"}`
- **Engine verdict:** done: replayed cached skill
- **Ground truth (app state after the run):** `{"roles": {"Alice Chen": "Admin", "Bob Kumar": "Editor", "Carol Diaz": "Viewer", "Dan Wu": "Editor", "Eve Moss": "Editor", "Frank Ode": "Viewer"}}` → PASS
- System prompt: see [SYSTEM_PROMPT.md](SYSTEM_PROMPT.md)

## Step 0: skill-cache replay (no model call)

### What the engine executed

- `[cache] click ('button', 'Edit') -> e18: ok`
- `[cache] select ('combobox', 'Role') "Editor" -> e17: ok`
- `[cache] press ('button', 'Edit') "Enter" -> e18: ok`
