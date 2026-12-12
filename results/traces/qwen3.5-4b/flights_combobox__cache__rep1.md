# flights_combobox · cache · rep 1: **PASS** (1.58 s, 0 model calls)

- **Task:** Search flights from "Bengaluru" to "Tokyo" for "2" passengers, nonstop only
- **Start page:** /flights.html
- **Expectation checked by the engine:** `{"text": "Flight SF100"}`
- **Engine verdict:** done: replayed cached skill
- **Ground truth (app state after the run):** `{"flight_search": {"from": "Bengaluru (BLR)", "to": "Tokyo Haneda (HND)", "date": "", "pax": 2, "nonstop": true}}` → PASS
- System prompt: see [SYSTEM_PROMPT.md](SYSTEM_PROMPT.md)

## Step 0: skill-cache replay (no model call)

### What the engine executed

- `[cache] select ('combobox', 'From') "Bengaluru" -> e1: ok`
- `[cache] select ('combobox', 'To') "Tokyo" -> e2: ok`
- `[cache] click ('checkbox', 'Nonstop only') -> e5: ok`
- `[cache] fill ('spinbutton', 'Passengers') "2" -> e4: ok`
- `[cache] click ('button', 'Search flights') "Search flights" -> e6: ok`
