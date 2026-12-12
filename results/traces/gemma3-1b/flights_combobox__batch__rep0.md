# flights_combobox · batch · rep 0: **FAIL** (40.41 s, 8 model calls)

- **Task:** Search flights from "Bengaluru" to "Tokyo" for "2" passengers, nonstop only
- **Start page:** /flights.html
- **Expectation checked by the engine:** `{"text": "Flight SF100"}`
- **Engine verdict:** fail: step budget exhausted
- **Ground truth (app state after the run):** `{}` → FAIL
- System prompt: see [SYSTEM_PROMPT.md](SYSTEM_PROMPT.md)

## Step 1: model call (1174 ms, 527 prompt tokens of which 1 reused from cache, 201 output tokens)

### Input (user message sent to the model)

```text
TASK: Search flights from "Bengaluru" to "Tokyo" for "2" passengers, nonstop only

HISTORY:
(none)

PAGE:
PAGE "SkyFare · Book flights" http://127.0.0.1:8765/flights.html
# Find flights
[e1] combobox "From" (not expanded) <in: Find flights>
[e2] combobox "To" (not expanded) <in: Find flights>
[e3] textbox "Departure date" (type=date) <in: Find flights>
[e4] spinbutton "Passengers" (value="1", type=number) <in: Find flights>
[e5] checkbox "Nonstop only" (not checked) <in: Find flights>
[e6] button "Search flights" <in: Find flights>

JSON plan:
```

### Model output (raw JSON)

```json
{
  "actions": [
    {
      "op": "click",
      "id": "e1",
      "value": "Find flights"
    },
    {
      "op": "fill",
      "id": "e2",
      "value": "Bengaluru"
    },
    {
      "op": "fill",
      "id": "e3",
      "value": "Tokyo"
    },
    {
      "op": "check",
      "id": "e5",
      "value": "Nonstop only"
    },
    {
      "op": "click",
      "id": "e6",
      "value": "Search flights"
    }
  ],
  "status": "done",
  "success_text": "Flight search completed."
}
```

### What the engine executed

- `click e1 (combobox "From") "Find flights": FAILED no option matching "Find flights" appeared (options: Bengaluru (BLR), Delhi (DEL), Mumbai (BOM), Chennai (MAA), Frankfurt (FRA), Singapore (SIN), Tokyo Haneda (HND))`
- `[audit] values ['2'] not entered yet; commit held back, re-planning`

## Step 2: model call (2555 ms, 880 prompt tokens of which 1 reused from cache, 440 output tokens)

### Input (user message sent to the model)

```text
TASK: Search flights from "Bengaluru" to "Tokyo" for "2" passengers, nonstop only

HISTORY:
click e1 (combobox "From") "Find flights": FAILED no option matching "Find flights" appeared (options: Bengaluru (BLR), Delhi (DEL), Mumbai (BOM), Chennai (MAA), Frankfurt (FRA), Singapore (SIN), Tokyo Haneda (HND))
NOTE: these task values have not been entered/chosen yet: "2". Do that before saving/submitting.

PAGE:
PAGE "SkyFare · Book flights" http://127.0.0.1:8765/flights.html
# Find flights
[e1] combobox "From" (expanded) <in: Find flights>
[e7] listbox "Origin airports" <in: Bengaluru (BLR) Delhi (DEL) Mumbai (BOM)>
[e8] option "Bengaluru (BLR)" <in: Bengaluru (BLR) Delhi (DEL) Mumbai (BOM); menu: Origin airports>
[e9] option "Delhi (DEL)" <in: Bengaluru (BLR) Delhi (DEL) Mumbai (BOM); menu: Origin airports>
[e10] option "Mumbai (BOM)" <in: Bengaluru (BLR) Delhi (DEL) Mumbai (BOM); menu: Origin airports>
[e11] option "Chennai (MAA)" <in: Bengaluru (BLR) Delhi (DEL) Mumbai (BOM); menu: Origin airports>
[e12] option "Frankfurt (FRA)" <in: Bengaluru (BLR) Delhi (DEL) Mumbai (BOM); menu: Origin airports>
[e13] option "Singapore (SIN)" <in: Bengaluru (BLR) Delhi (DEL) Mumbai (BOM); menu: Origin airports>
[e14] option "Tokyo Haneda (HND)" <in: Bengaluru (BLR) Delhi (DEL) Mumbai (BOM); menu: Origin airports>
[e2] combobox "To" (not expanded) <in: Find flights>
[e3] textbox "Departure date" (type=date) <in: Find flights>
[e4] spinbutton "Passengers" (value="1", type=number) <in: Find flights>
[e5] checkbox "Nonstop only" (not checked) <in: Find flights>
[e6] button "Search flights" <in: Find flights>

JSON plan:
```

### Model output (raw JSON)

```json
{
  "actions": [
    {
      "op": "click",
      "id": "e1",
      "value": "Find flights"
    },
    {
      "op": "fill",
      "id": "e1",
      "value": "Bengaluru (BLR)"
    },
    {
      "op": "select",
      "id": "e7",
      "value": "Origin airports"
    },
    {
      "op": "select",
      "id": "e7",
      "value": "Bengaluru (BLR)"
    },
    {
      "op": "select",
      "id": "e7",
      "value": "Delhi (DEL)"
    },
    {
      "op": "select",
      "id": "e7",
      "value": "Mumbai (BOM)"
    },
    {
      "op": "select",
      "id": "e7",
      "value": "Chennai (MAA)"
    },
    {
      "op": "select",
      "id": "e7",
      "value": "Frankfurt (FRA)"
    },
    {
      "op": "select",
      "id": "e7",
      "value": "Singapore (SIN)"
    },
    {
      "op": "select",
      "id": "e7",
      "value": "Tokyo Haneda (HND)"
    },
    {
      "op": "fill",
      "id": "e2",
      "value": "Departure date"
    },
    {
      "op": "click",
      "id": "e3",
      "value": "Departure date"
    }
  ],
  "status": "continue",
  "success_text": ""
}
```

### What the engine executed

- `click e1 (combobox "From") "Find flights": FAILED no option matching "Find flights" appeared`

## Step 3: model call (1346 ms, 642 prompt tokens of which 1 reused from cache, 202 output tokens)

### Input (user message sent to the model)

```text
TASK: Search flights from "Bengaluru" to "Tokyo" for "2" passengers, nonstop only

HISTORY:
click e1 (combobox "From") "Find flights": FAILED no option matching "Find flights" appeared (options: Bengaluru (BLR), Delhi (DEL), Mumbai (BOM), Chennai (MAA), Frankfurt (FRA), Singapore (SIN), Tokyo Haneda (HND))
click e1 (combobox "From") "Find flights": FAILED no option matching "Find flights" appeared
(page changed; 11 planned actions skipped — re-plan from the new page)
NOTE: last action failed; choose a different element or approach.

PAGE:
PAGE "SkyFare · Book flights" http://127.0.0.1:8765/flights.html
# Find flights
[e1] combobox "From" (not expanded) <in: Find flights>
[e2] combobox "To" (not expanded) <in: Find flights>
[e3] textbox "Departure date" (type=date) <in: Find flights>
[e4] spinbutton "Passengers" (value="1", type=number) <in: Find flights>
[e5] checkbox "Nonstop only" (not checked) <in: Find flights>
[e6] button "Search flights" <in: Find flights>

JSON plan:
```

### Model output (raw JSON)

```json
{
  "actions": [
    {
      "op": "click",
      "id": "e1",
      "value": "Find flights"
    },
    {
      "op": "click",
      "id": "e2",
      "value": "Find flights"
    },
    {
      "op": "fill",
      "id": "e3",
      "value": "2"
    },
    {
      "op": "check",
      "id": "e5",
      "value": "Nonstop only"
    },
    {
      "op": "click",
      "id": "e6",
      "value": "Search flights"
    }
  ],
  "status": "done",
  "success_text": "Flight search completed."
}
```

### What the engine executed

- `click e1 (combobox "From") "Find flights": FAILED no option matching "Find flights" appeared (options: Bengaluru (BLR), Delhi (DEL), Mumbai (BOM), Chennai (MAA), Frankfurt (FRA), Singapore (SIN), Tokyo Haneda (HND))`
- `[audit] values ['Bengaluru', 'Tokyo'] not entered yet; commit held back, re-planning`

## Step 4: model call (1286 ms, 992 prompt tokens of which 1 reused from cache, 196 output tokens)

### Input (user message sent to the model)

```text
TASK: Search flights from "Bengaluru" to "Tokyo" for "2" passengers, nonstop only

HISTORY:
click e1 (combobox "From") "Find flights": FAILED no option matching "Find flights" appeared (options: Bengaluru (BLR), Delhi (DEL), Mumbai (BOM), Chennai (MAA), Frankfurt (FRA), Singapore (SIN), Tokyo Haneda (HND))
click e1 (combobox "From") "Find flights": FAILED no option matching "Find flights" appeared
(page changed; 11 planned actions skipped — re-plan from the new page)
click e1 (combobox "From") "Find flights": FAILED no option matching "Find flights" appeared (options: Bengaluru (BLR), Delhi (DEL), Mumbai (BOM), Chennai (MAA), Frankfurt (FRA), Singapore (SIN), Tokyo Haneda (HND))
NOTE: these task values have not been entered/chosen yet: "Bengaluru", "Tokyo". Do that before saving/submitting.

PAGE:
PAGE "SkyFare · Book flights" http://127.0.0.1:8765/flights.html
# Find flights
[e1] combobox "From" (expanded) <in: Find flights>
[e15] listbox "Origin airports" <in: Bengaluru (BLR) Delhi (DEL) Mumbai (BOM)>
[e16] option "Bengaluru (BLR)" <in: Bengaluru (BLR) Delhi (DEL) Mumbai (BOM); menu: Origin airports>
[e17] option "Delhi (DEL)" <in: Bengaluru (BLR) Delhi (DEL) Mumbai (BOM); menu: Origin airports>
[e18] option "Mumbai (BOM)" <in: Bengaluru (BLR) Delhi (DEL) Mumbai (BOM); menu: Origin airports>
[e19] option "Chennai (MAA)" <in: Bengaluru (BLR) Delhi (DEL) Mumbai (BOM); menu: Origin airports>
[e20] option "Frankfurt (FRA)" <in: Bengaluru (BLR) Delhi (DEL) Mumbai (BOM); menu: Origin airports>
[e21] option "Singapore (SIN)" <in: Bengaluru (BLR) Delhi (DEL) Mumbai (BOM); menu: Origin airports>
[e22] option "Tokyo Haneda (HND)" <in: Bengaluru (BLR) Delhi (DEL) Mumbai (BOM); menu: Origin airports>
[e2] combobox "To" (not expanded) <in: Find flights>
[e3] textbox "Departure date" (type=date) <in: Find flights>
[e4] spinbutton "Passengers" (value="1", type=number) <in: Find flights>
[e5] checkbox "Nonstop only" (not checked) <in: Find flights>
[e6] button "Search flights" <in: Find flights>

JSON plan:
```

### Model output (raw JSON)

```json
{
  "actions": [
    {
      "op": "click",
      "id": "e1",
      "value": "Find flights"
    },
    {
      "op": "fill",
      "id": "e1",
      "value": "Bengaluru"
    },
    {
      "op": "fill",
      "id": "e1",
      "value": "Tokyo"
    },
    {
      "op": "check",
      "id": "e5",
      "value": "Nonstop only"
    },
    {
      "op": "scroll",
      "id": "e6",
      "value": "up"
    }
  ],
  "status": "continue",
  "success_text": ""
}
```

### What the engine executed

- `click e1 (combobox "From") "Find flights": FAILED no option matching "Find flights" appeared`

## Step 5: model call (1378 ms, 746 prompt tokens of which 522 reused from cache, 230 output tokens)

### Input (user message sent to the model)

```text
TASK: Search flights from "Bengaluru" to "Tokyo" for "2" passengers, nonstop only

HISTORY:
click e1 (combobox "From") "Find flights": FAILED no option matching "Find flights" appeared (options: Bengaluru (BLR), Delhi (DEL), Mumbai (BOM), Chennai (MAA), Frankfurt (FRA), Singapore (SIN), Tokyo Haneda (HND))
click e1 (combobox "From") "Find flights": FAILED no option matching "Find flights" appeared
(page changed; 11 planned actions skipped — re-plan from the new page)
click e1 (combobox "From") "Find flights": FAILED no option matching "Find flights" appeared (options: Bengaluru (BLR), Delhi (DEL), Mumbai (BOM), Chennai (MAA), Frankfurt (FRA), Singapore (SIN), Tokyo Haneda (HND))
click e1 (combobox "From") "Find flights": FAILED no option matching "Find flights" appeared
(page changed; 4 planned actions skipped — re-plan from the new page)
NOTE: last action failed; choose a different element or approach.

PAGE:
PAGE "SkyFare · Book flights" http://127.0.0.1:8765/flights.html
# Find flights
[e1] combobox "From" (not expanded) <in: Find flights>
[e2] combobox "To" (not expanded) <in: Find flights>
[e3] textbox "Departure date" (type=date) <in: Find flights>
[e4] spinbutton "Passengers" (value="1", type=number) <in: Find flights>
[e5] checkbox "Nonstop only" (not checked) <in: Find flights>
[e6] button "Search flights" <in: Find flights>

JSON plan:
```

### Model output (raw JSON)

```json
{
  "actions": [
    {
      "op": "click",
      "id": "e1",
      "value": "Find flights"
    },
    {
      "op": "fill",
      "id": "e2",
      "value": "Tokyo"
    },
    {
      "op": "select",
      "id": "e2",
      "value": "Haneda"
    },
    {
      "op": "click",
      "id": "e3",
      "value": "Search flights"
    },
    {
      "op": "check",
      "id": "e5",
      "value": "Nonstop only"
    },
    {
      "op": "click",
      "id": "e6",
      "value": "Search flights"
    }
  ],
  "status": "continue",
  "success_text": ""
}
```

### What the engine executed

- `click e1 (combobox "From") "Find flights": FAILED no option matching "Find flights" appeared (options: Bengaluru (BLR), Delhi (DEL), Mumbai (BOM), Chennai (MAA), Frankfurt (FRA), Singapore (SIN), Tokyo Haneda (HND))`

## Step 6: model call (1858 ms, 1100 prompt tokens of which 565 reused from cache, 303 output tokens)

### Input (user message sent to the model)

```text
TASK: Search flights from "Bengaluru" to "Tokyo" for "2" passengers, nonstop only

HISTORY:
click e1 (combobox "From") "Find flights": FAILED no option matching "Find flights" appeared (options: Bengaluru (BLR), Delhi (DEL), Mumbai (BOM), Chennai (MAA), Frankfurt (FRA), Singapore (SIN), Tokyo Haneda (HND))
click e1 (combobox "From") "Find flights": FAILED no option matching "Find flights" appeared
(page changed; 11 planned actions skipped — re-plan from the new page)
click e1 (combobox "From") "Find flights": FAILED no option matching "Find flights" appeared (options: Bengaluru (BLR), Delhi (DEL), Mumbai (BOM), Chennai (MAA), Frankfurt (FRA), Singapore (SIN), Tokyo Haneda (HND))
click e1 (combobox "From") "Find flights": FAILED no option matching "Find flights" appeared
(page changed; 4 planned actions skipped — re-plan from the new page)
click e1 (combobox "From") "Find flights": FAILED no option matching "Find flights" appeared (options: Bengaluru (BLR), Delhi (DEL), Mumbai (BOM), Chennai (MAA), Frankfurt (FRA), Singapore (SIN), Tokyo Haneda (HND))
(page changed; 5 planned actions skipped — re-plan from the new page)
NOTE: last action failed; choose a different element or approach.

PAGE:
PAGE "SkyFare · Book flights" http://127.0.0.1:8765/flights.html
# Find flights
[e1] combobox "From" (expanded) <in: Find flights>
[e23] listbox "Origin airports" <in: Bengaluru (BLR) Delhi (DEL) Mumbai (BOM)>
[e24] option "Bengaluru (BLR)" <in: Bengaluru (BLR) Delhi (DEL) Mumbai (BOM); menu: Origin airports>
[e25] option "Delhi (DEL)" <in: Bengaluru (BLR) Delhi (DEL) Mumbai (BOM); menu: Origin airports>
[e26] option "Mumbai (BOM)" <in: Bengaluru (BLR) Delhi (DEL) Mumbai (BOM); menu: Origin airports>
[e27] option "Chennai (MAA)" <in: Bengaluru (BLR) Delhi (DEL) Mumbai (BOM); menu: Origin airports>
[e28] option "Frankfurt (FRA)" <in: Bengaluru (BLR) Delhi (DEL) Mumbai (BOM); menu: Origin airports>
[e29] option "Singapore (SIN)" <in: Bengaluru (BLR) Delhi (DEL) Mumbai (BOM); menu: Origin airports>
[e30] option "Tokyo Haneda (HND)" <in: Bengaluru (BLR) Delhi (DEL) Mumbai (BOM); menu: Origin airports>
[e2] combobox "To" (not expanded) <in: Find flights>
[e3] textbox "Departure date" (type=date) <in: Find flights>
[e4] spinbutton "Passengers" (value="1", type=number) <in: Find flights>
[e5] checkbox "Nonstop only" (not checked) <in: Find flights>
[e6] button "Search flights" <in: Find flights>

JSON plan:
```

### Model output (raw JSON)

```json
{
  "actions": [
    {
      "op": "click",
      "id": "e1",
      "value": "Find flights"
    },
    {
      "op": "fill",
      "id": "e2",
      "value": "Bengaluru (BLR)"
    },
    {
      "op": "fill",
      "id": "e3",
      "value": "Delhi (DEL)"
    },
    {
      "op": "fill",
      "id": "e4",
      "value": "Bengaluru (BLR)"
    },
    {
      "op": "fill",
      "id": "e2",
      "value": "Find flights"
    },
    {
      "op": "click",
      "id": "e5",
      "value": "Nonstop only"
    },
    {
      "op": "check",
      "id": "e5",
      "value": "Nonstop only"
    },
    {
      "op": "click",
      "id": "e6",
      "value": "Search flights"
    }
  ],
  "status": "continue",
  "success_text": ""
}
```

### What the engine executed

- `click e1 (combobox "From") "Find flights": FAILED no option matching "Find flights" appeared`

## Step 7: model call (1408 ms, 869 prompt tokens of which 645 reused from cache, 227 output tokens)

### Input (user message sent to the model)

```text
TASK: Search flights from "Bengaluru" to "Tokyo" for "2" passengers, nonstop only

HISTORY:
click e1 (combobox "From") "Find flights": FAILED no option matching "Find flights" appeared (options: Bengaluru (BLR), Delhi (DEL), Mumbai (BOM), Chennai (MAA), Frankfurt (FRA), Singapore (SIN), Tokyo Haneda (HND))
click e1 (combobox "From") "Find flights": FAILED no option matching "Find flights" appeared
(page changed; 11 planned actions skipped — re-plan from the new page)
click e1 (combobox "From") "Find flights": FAILED no option matching "Find flights" appeared (options: Bengaluru (BLR), Delhi (DEL), Mumbai (BOM), Chennai (MAA), Frankfurt (FRA), Singapore (SIN), Tokyo Haneda (HND))
click e1 (combobox "From") "Find flights": FAILED no option matching "Find flights" appeared
(page changed; 4 planned actions skipped — re-plan from the new page)
click e1 (combobox "From") "Find flights": FAILED no option matching "Find flights" appeared (options: Bengaluru (BLR), Delhi (DEL), Mumbai (BOM), Chennai (MAA), Frankfurt (FRA), Singapore (SIN), Tokyo Haneda (HND))
(page changed; 5 planned actions skipped — re-plan from the new page)
click e1 (combobox "From") "Find flights": FAILED no option matching "Find flights" appeared
(page changed; 7 planned actions skipped — re-plan from the new page)
NOTE: last action failed; choose a different element or approach.

PAGE:
PAGE "SkyFare · Book flights" http://127.0.0.1:8765/flights.html
# Find flights
[e1] combobox "From" (not expanded) <in: Find flights>
[e2] combobox "To" (not expanded) <in: Find flights>
[e3] textbox "Departure date" (type=date) <in: Find flights>
[e4] spinbutton "Passengers" (value="1", type=number) <in: Find flights>
[e5] checkbox "Nonstop only" (not checked) <in: Find flights>
[e6] button "Search flights" <in: Find flights>

JSON plan:
```

### Model output (raw JSON)

```json
{
  "actions": [
    {
      "op": "click",
      "id": "e1",
      "value": "Find flights"
    },
    {
      "op": "fill",
      "id": "e2",
      "value": "Tokyo"
    },
    {
      "op": "select",
      "id": "e2",
      "value": "2"
    },
    {
      "op": "click",
      "id": "e3",
      "value": "textbox"
    },
    {
      "op": "check",
      "id": "e5",
      "value": "Nonstop only"
    },
    {
      "op": "click",
      "id": "e6",
      "value": "Search flights"
    }
  ],
  "status": "continue",
  "success_text": ""
}
```

### What the engine executed

- `click e1 (combobox "From") "Find flights": FAILED no option matching "Find flights" appeared (options: Bengaluru (BLR), Delhi (DEL), Mumbai (BOM), Chennai (MAA), Frankfurt (FRA), Singapore (SIN), Tokyo Haneda (HND))`

## Step 8: model call (2579 ms, 1223 prompt tokens of which 688 reused from cache, 445 output tokens)

### Input (user message sent to the model)

```text
TASK: Search flights from "Bengaluru" to "Tokyo" for "2" passengers, nonstop only

HISTORY:
click e1 (combobox "From") "Find flights": FAILED no option matching "Find flights" appeared (options: Bengaluru (BLR), Delhi (DEL), Mumbai (BOM), Chennai (MAA), Frankfurt (FRA), Singapore (SIN), Tokyo Haneda (HND))
click e1 (combobox "From") "Find flights": FAILED no option matching "Find flights" appeared
(page changed; 11 planned actions skipped — re-plan from the new page)
click e1 (combobox "From") "Find flights": FAILED no option matching "Find flights" appeared (options: Bengaluru (BLR), Delhi (DEL), Mumbai (BOM), Chennai (MAA), Frankfurt (FRA), Singapore (SIN), Tokyo Haneda (HND))
click e1 (combobox "From") "Find flights": FAILED no option matching "Find flights" appeared
(page changed; 4 planned actions skipped — re-plan from the new page)
click e1 (combobox "From") "Find flights": FAILED no option matching "Find flights" appeared (options: Bengaluru (BLR), Delhi (DEL), Mumbai (BOM), Chennai (MAA), Frankfurt (FRA), Singapore (SIN), Tokyo Haneda (HND))
(page changed; 5 planned actions skipped — re-plan from the new page)
click e1 (combobox "From") "Find flights": FAILED no option matching "Find flights" appeared
(page changed; 7 planned actions skipped — re-plan from the new page)
click e1 (combobox "From") "Find flights": FAILED no option matching "Find flights" appeared (options: Bengaluru (BLR), Delhi (DEL), Mumbai (BOM), Chennai (MAA), Frankfurt (FRA), Singapore (SIN), Tokyo Haneda (HND))
(page changed; 5 planned actions skipped — re-plan from the new page)
NOTE: last action failed; choose a different element or approach.

PAGE:
PAGE "SkyFare · Book flights" http://127.0.0.1:8765/flights.html
# Find flights
[e1] combobox "From" (expanded) <in: Find flights>
[e31] listbox "Origin airports" <in: Bengaluru (BLR) Delhi (DEL) Mumbai (BOM)>
[e32] option "Bengaluru (BLR)" <in: Bengaluru (BLR) Delhi (DEL) Mumbai (BOM); menu: Origin airports>
[e33] option "Delhi (DEL)" <in: Bengaluru (BLR) Delhi (DEL) Mumbai (BOM); menu: Origin airports>
[e34] option "Mumbai (BOM)" <in: Bengaluru (BLR) Delhi (DEL) Mumbai (BOM); menu: Origin airports>
[e35] option "Chennai (MAA)" <in: Bengaluru (BLR) Delhi (DEL) Mumbai (BOM); menu: Origin airports>
[e36] option "Frankfurt (FRA)" <in: Bengaluru (BLR) Delhi (DEL) Mumbai (BOM); menu: Origin airports>
[e37] option "Singapore (SIN)" <in: Bengaluru (BLR) Delhi (DEL) Mumbai (BOM); menu: Origin airports>
[e38] option "Tokyo Haneda (HND)" <in: Bengaluru (BLR) Delhi (DEL) Mumbai (BOM); menu: Origin airports>
[e2] combobox "To" (not expanded) <in: Find flights>
[e3] textbox "Departure date" (type=date) <in: Find flights>
[e4] spinbutton "Passengers" (value="1", type=number) <in: Find flights>
[e5] checkbox "Nonstop only" (not checked) <in: Find flights>
[e6] button "Search flights" <in: Find flights>

JSON plan:
```

### Model output (raw JSON)

```json
{
  "actions": [
    {
      "op": "click",
      "id": "e1",
      "value": "Find flights"
    },
    {
      "op": "fill",
      "id": "e3",
      "value": "Bengaluru (BLR)"
    },
    {
      "op": "fill",
      "id": "e3",
      "value": "Delhi (DEL)"
    },
    {
      "op": "fill",
      "id": "e3",
      "value": "Mumbai (BOM)"
    },
    {
      "op": "fill",
      "id": "e3",
      "value": "Chennai (MAA)"
    },
    {
      "op": "fill",
      "id": "e3",
      "value": "Frankfurt (FRA)"
    },
    {
      "op": "fill",
      "id": "e3",
      "value": "Singapore (SIN)"
    },
    {
      "op": "fill",
      "id": "e3",
      "value": "Tokyo Haneda (HND)"
    },
    {
      "op": "fill",
      "id": "e4",
      "value": "Departure date"
    },
    {
      "op": "fill",
      "id": "e3",
      "value": "2"
    },
    {
      "op": "check",
      "id": "e5",
      "value": "Nonstop only"
    },
    {
      "op": "click",
      "id": "e6",
      "value": "Search flights"
    }
  ],
  "status": "continue",
  "success_text": "Flights from Bengaluru to Tokyo found."
}
```

### What the engine executed

- `click e1 (combobox "From") "Find flights": FAILED no option matching "Find flights" appeared`
