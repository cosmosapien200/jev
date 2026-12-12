# chat_send · cache · rep 2: **PASS** (0.56 s, 0 model calls)

- **Task:** Send the message "See you at 5" to "Alice Chen"
- **Start page:** /chat.html
- **Expectation checked by the engine:** `{"text": "You: Running 10 minutes late"}`
- **Engine verdict:** done: replayed cached skill
- **Ground truth (app state after the run):** `{"sent": [{"to": "Alice Chen", "text": "See you at 5"}]}` → PASS
- System prompt: see [SYSTEM_PROMPT.md](SYSTEM_PROMPT.md)

## Step 0: skill-cache replay (no model call)

### What the engine executed

- `[cache] click ('button', 'Alice Chen') -> e3: ok`
- `[cache] fill ('textbox', 'Write a message') "See you at 5" -> e7: ok`
- `[cache] press ('button', 'Send message') "Enter" -> e8: ok`
