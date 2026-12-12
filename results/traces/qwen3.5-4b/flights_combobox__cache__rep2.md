# flights_combobox · cache · rep 2: **PASS** (1.71 s, 0 model calls)

- **Task:** Search flights from "Bengaluru" to "Tokyo" for "2" passengers, nonstop only
- **Start page:** /flights.html
- **Expectation checked by the engine:** `{"text": "Flight SF100"}`
- **Engine verdict:** done: replayed cached skill (path 1)
- **Ground truth (app state after the run):** `{"flight_search": {"from": "Bengaluru (BLR)", "to": "Tokyo Haneda (HND)", "date": "2023-10-01", "pax": 2, "nonstop": true}}` → PASS
- System prompt: see [SYSTEM_PROMPT.md](SYSTEM_PROMPT.md)

## Step 0: skill-cache replay, remembered path 1 (no model call)

### What the engine executed

- `[path 1/2] select ('combobox', 'From') "Bengaluru" -> e1: ok`
- `[path 1/2] select ('combobox', 'To') "Tokyo" -> e2: ok`
- `[path 1/2] fill ('textbox', 'Departure date') "2023-10-01" -> e3: ok`
- `[path 1/2] fill ('spinbutton', 'Passengers') "2" -> e4: ok`
- `[path 1/2] click ('checkbox', 'Nonstop only') "Nonstop only" -> e5: ok`
- `[path 1/2] click ('button', 'Search flights') "Search flights" -> e6: ok`
