# drag-single-shape__s0: **FAIL** (reward -1, 1.45 s, 1 model calls)

- **Instruction:** Drag the item down then press Submit.
- **Result:** wrong answer (episode ended with reward <= 0); page says done=True, reason=None
- **Engine verdict:** done: expectation met
- **Screenshots / HTML:** [start](../pages/drag-single-shape__s0/start.png) · [end](../pages/drag-single-shape__s0/end.png) · [start html](../pages/drag-single-shape__s0/start.html)
- System prompt: see [SYSTEM_PROMPT.md](SYSTEM_PROMPT.md)

## Step 1: model call (1169 ms, 394 prompt tokens, 315 cached, 92 output tokens)

### Input

```text
TASK: Drag the item down then press Submit.

HISTORY:
(none)

PAGE:
PAGE "Drag Single Shape Task" http://127.0.0.1:8766/miniwob/drag-single-shape.html
[e1] button "Submit"

JSON plan:
```

### Model output

```json
{
 "actions": [
  {
   "op": "scroll",
   "id": "",
   "value": "down"
  },
  {
   "op": "click",
   "id": "e1",
   "value": "Submit"
  }
 ],
 "status": "continue",
 "success_text": "Item moved down"
}
```

### Executed

- `scroll  "down": ok`
- `click e1 (button "Submit") "Submit": ok`

## Browser console (last lines)

```text
log: reward: -1 (raw: -1)
```
