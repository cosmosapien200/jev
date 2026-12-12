"""Unit tests for the deterministic parts of JEV (no browser, no model)."""
from jev.engine import _on_page, missing_values
from jev.executor import canonicalize
from jev.observer import Snapshot, render
from jev.resolver import Target, resolve
from jev.skills import SkillCache, template


def snap(elements, texts=()):
    return Snapshot("http://x/p", "T", elements, list(texts), {}, "doc1")


def el(id, role, name, ctx="", **state):
    return {"id": id, "role": role, "name": name, "ctx": ctx, "state": state, "inView": True}


USERS = snap([
    el("e1", "button", "Delete", "row: Alice Chen | alice@acme.io"),
    el("e2", "button", "Delete", "row: Carol Diaz | carol@acme.io"),
    el("e3", "button", "Edit", "row: Carol Diaz | carol@acme.io"),
    el("e4", "textbox", "Write a message"),
    el("e5", "button", "Send message"),
    el("e6", "combobox", "Country", options=["Select…", "India", "Japan"], value="Select…"),
])


def test_target_parse():
    t = Target.parse('button "Delete" near "Carol Diaz"')
    assert (t.role, t.name, t.near) == ("button", "Delete", "Carol Diaz")
    assert Target.parse('"Send"').role is None
    assert Target.parse("dropdown Country").role == "combobox"
    assert Target.parse({"role": "input", "name": "Email"}).role == "textbox"


def test_resolve_exact_and_prefix():
    assert resolve(USERS, 'textbox "Write a message"').id == "e4"
    assert resolve(USERS, 'button "Send"').id == "e5"  # prefix of "Send message"


def test_resolve_ambiguous_without_near():
    r = resolve(USERS, 'button "Delete"')
    assert r.id is None and "ambiguous" in r.reason and len(r.candidates) >= 2


def test_resolve_near_disambiguates():
    assert resolve(USERS, 'button "Delete" near "Carol Diaz"').id == "e2"
    assert resolve(USERS, 'button "Delete" near "Alice"').id == "e1"


def test_resolve_no_match():
    assert resolve(USERS, 'button "Launch rocket"').id is None


def test_skill_template_and_replay_slots(tmp_path):
    tpl, vals = template('Send "hi" to "Bob Kumar"')
    assert tpl == "send {0} to {1}" and vals == ["hi", "Bob Kumar"]
    sc = SkillCache(tmp_path / "s.json")
    sc.store("http://h/chat.html", 'Send "hi" to "Bob Kumar"', [
        {"op": "click", "value": "", "key": ("button", "Bob Kumar", "")},
        {"op": "fill", "value": "hi", "key": ("textbox", "Write a message", "")},
    ])
    steps = SkillCache(tmp_path / "s.json").lookup("http://h/chat.html", 'Send "yo" to "Ann Lee"')
    assert steps[0]["key"] == ("button", "Ann Lee", "")
    assert steps[1]["value"] == "yo"
    assert sc.lookup("http://h/other.html", 'Send "yo" to "Ann Lee"') is None


def test_missing_values_detects_forgotten_field():
    task = 'Add "2" of them in color "White"'
    s = snap([el("e1", "combobox", "Quantity", options=["1", "2", "3"], value="1"),
              el("e2", "combobox", "Color", options=["Black", "White"], value="Black"),
              el("e3", "button", "Add to cart")])
    plan = [{"op": "select", "id": "e2", "value": "White"}, {"op": "click", "id": "e3", "value": ""}]
    assert missing_values(task, [], plan, s) == ["2"]
    assert _on_page("2", s)
    plan.insert(0, {"op": "select", "id": "e1", "value": "2"})
    assert missing_values(task, [], plan, s) == []


def test_missing_values_counts_row_context():
    # "Carol Diaz" is satisfied by clicking the Delete button in Carol's row
    assert missing_values('Delete the user "Carol Diaz"', [], [{"op": "click", "id": "e2", "value": ""}], USERS) == []


def test_canonicalize():
    cb = el("x", "checkbox", "Nonstop only")
    assert canonicalize("click", cb, "checked") == "check"
    assert canonicalize("click", cb, "Nonstop only") == "click"  # value echoes name: plain click
    assert canonicalize("click", el("x", "spinbutton", "Passengers"), "2") == "fill"
    assert canonicalize("fill", el("x", "combobox", "From"), "Bengaluru") == "select"
    assert canonicalize("fill", USERS.by_id["e6"], "India") == "select"
    assert canonicalize("check", el("x", "button", "OK"), "") == "click"


def test_render_compresses_by_relevance():
    many = snap([el(f"e{i}", "link", f"Footer link {i}") for i in range(200)]
                + [el("e999", "link", "Quantum batteries charge faster")])
    out = render(many, 'Open the article about "quantum batteries"', max_elements=20)
    assert "[e999]" in out and "omitted" in out and out.count("\n") < 30


def test_skill_context_drops_old_row_details(tmp_path):
    sc = SkillCache()
    sc.store("http://h/users.html", 'Delete the user "Carol Diaz"', [
        {"op": "click", "value": "", "key": ("button", "Delete", "row: Carol Diaz | carol@acme.io")}])
    steps = sc.lookup("http://h/users.html", 'Delete the user "Frank Ode"')
    assert steps[0]["key"] == ("button", "Delete", "Frank Ode")
    rows = snap([el("e1", "button", "Delete", "row: Carol Diaz | carol@acme.io"),
                 el("e2", "button", "Delete", "row: Frank Ode | frank@acme.io")])
    from jev.resolver import resolve_key
    assert resolve_key(rows, steps[0]["key"]) == "e2"


def test_canonicalize_radio_and_dropdown_slips():
    assert canonicalize("select", el("x", "radio", "Pro"), "Pro") == "check"
    qty = el("x", "combobox", "Quantity", options=["1", "2"], value="1")
    assert canonicalize("check", qty, "2") == "select"
    assert canonicalize("click", qty, "2") == "select"


def test_audit_not_fooled_by_value_on_wrong_op():
    s = snap([el("e1", "combobox", "Quantity", options=["1", "2"], value="1"),
              el("e2", "link", "Cart"), el("e3", "button", "Add to cart")])
    # value "2" attached to a click on a link does not enter anything
    assert missing_values('Add "2" to cart', [], [{"op": "click", "id": "e2", "value": "2"}], s) == ["2"]
    assert missing_values('Add "2" to cart', [], [{"op": "check", "id": "e1", "value": "2"}], s) == []


def test_clean_trajectory_keeps_final_attempt():
    from jev.engine import clean_trajectory
    k = lambda n: ("button", n, "")
    steps = [{"op": "fill", "value": "earbuds", "key": k("Search")},
             {"op": "click", "value": "", "key": k("Cart")},
             {"op": "fill", "value": "earbuds", "key": k("Search")},
             {"op": "click", "value": "", "key": k("Go")},
             {"op": "click", "value": "", "key": k("Go")}]
    assert [s["key"][1] for s in clean_trajectory(steps)] == ["Search", "Go"]


def test_typed_schema_restricts_targets():
    from jev.planner import plan_schema
    s = snap([el("e1", "button", "Bob"), el("e2", "textbox", "Message"),
              el("e3", "radio", "Pro"), el("e4", "combobox", "Country", options=["India"])])
    br = {tuple(b["properties"]["op"]["enum"]): b["properties"]["id"]["enum"]
          for b in plan_schema(s)["properties"]["actions"]["items"]["anyOf"]}
    assert br[("fill",)] == ["e2", "e4"] and br[("select",)] == ["e4"] and br[("check", "uncheck")] == ["e3"]
    assert "e1" in br[("click", "hover")]
    no_text = plan_schema(snap([el("e1", "button", "Bob")]))["properties"]["actions"]["items"]["anyOf"]
    assert not any("fill" in b["properties"]["op"]["enum"] for b in no_text)


def test_value_names_other_toggle():
    from jev.executor import value_names_other_toggle
    s = snap([el("e1", "radio", "Free"), el("e2", "radio", "Pro"), el("e3", "radio", "Enterprise")])
    assert value_names_other_toggle(s, s.by_id["e3"], "check", "Pro")["id"] == "e2"
    assert value_names_other_toggle(s, s.by_id["e3"], "check", "checked") is None
    assert value_names_other_toggle(s, s.by_id["e3"], "check", "Enterprise") is None


def test_press_value_into_field_is_fill():
    sp = el("x", "spinbutton", "Passengers", value="1")
    assert canonicalize("press", sp, "2") == "fill"
    assert canonicalize("press", sp, "Enter") == "press"
    assert canonicalize("press", el("x", "button", "Go"), "2") == "press"


def test_cache_keeps_full_run_when_trim_loses_a_value():
    k = lambda n: ("button", n, "")
    steps = [{"op": "select", "value": "Meals", "key": ("combobox", "Category", "")},
             {"op": "click", "value": "", "key": k("Next")},
             {"op": "fill", "value": "1850", "key": ("spinbutton", "Amount", "")},
             {"op": "select", "value": "Meals", "key": ("combobox", "Category", "")},
             {"op": "click", "value": "", "key": k("Next")}]
    from jev.engine import clean_trajectory, dedupe_consecutive, missing_values
    task = 'Claim "1850" for "Meals"'
    empty = Snapshot("", "", [], [], {})
    assert missing_values(task, clean_trajectory(steps), [], empty) == ["1850"]
    assert missing_values(task, dedupe_consecutive(steps), [], empty) == []


def test_partial_name_overlap_is_not_a_match():
    from jev.resolver import resolve, resolve_key
    els = [{"id": f"e{i}", "role": "button", "name": n, "ctx": "", "state": {}, "inView": True}
           for i, n in enumerate(["Alice Chen", "Bob Kumar", "Dan Wu"])]
    snap = Snapshot("u", "t", els, [], {})
    assert resolve(snap, 'button "Omar Wu"').id is None          # shares only "Wu" with Dan Wu
    assert resolve_key(snap, ("button", "Omar Wu", "")) is None   # replay waits instead of guessing
    assert resolve_key(snap, ("button", "Dan Wu", "in: Recent")) == "e2"  # context may differ, name may not


def test_search_hint_names_absent_values_only_when_a_search_box_exists():
    from jev.engine import search_hint
    el = lambda i, role, name: {"id": i, "role": role, "name": name, "ctx": "", "state": {}, "inView": True}
    task = 'Send the message "hi" to "Priya Nair"'
    with_box = Snapshot("u", "t", [el("e1", "searchbox", "Search contacts"), el("e2", "button", "Bob Kumar")], [], {})
    h = search_hint(task, with_box, [])
    assert '"Priya Nair"' in h and "[e1] searchbox" in h and '"hi"' not in h  # message text is not searched for
    assert search_hint(task, Snapshot("u", "t", [el("e2", "button", "Bob Kumar")], [], {}), []) == ""
    listed = Snapshot("u", "t", [el("e1", "searchbox", "Search contacts"), el("e2", "button", "Priya Nair")], [], {})
    assert '"Priya Nair"' not in search_hint(task, listed, [])


def test_value_typed_into_the_wrong_field_is_not_remembered():
    from jev.engine import clean_trajectory
    sb, box = ("searchbox", "Search contacts", ""), ("textbox", "Write a message", "")
    steps = [{"op": "click", "value": "", "key": ("button", "Bob Kumar", "")},
             {"op": "fill", "value": "On my way", "key": sb}, {"op": "press", "value": "Enter", "key": sb},
             {"op": "fill", "value": "On my way", "key": box}, {"op": "press", "value": "Enter", "key": box}]
    assert [s["key"][1] for s in clean_trajectory(steps)] == ["Bob Kumar", "Write a message", "Write a message"]


def test_missing_toggles_catches_forgotten_switches():
    from jev.engine import missing_toggles
    task = 'Turn off email notifications, turn on push notifications, set the digest day to "Friday", then save'
    s = snap([el("e8", "switch", "Email notifications", checked=True),
              el("e9", "switch", "Push notifications", checked=False),
              el("e10", "switch", "Weekly digest", checked=True),
              el("e6", "button", "Save changes")])
    save_only = [{"op": "click", "id": "e6", "value": ""}]
    assert missing_toggles(task, [], save_only, s) == ['turn off "Email notifications"', 'turn on "Push notifications"']
    both = [{"op": "click", "id": "e8", "value": ""}, {"op": "click", "id": "e9", "value": ""}] + save_only
    assert missing_toggles(task, [], both, s) == []
    # already in the wanted state, or done earlier: nothing to do; unrelated switches are ignored
    done = [{"op": "click", "key": ("switch", "Email notifications", "")}]
    s2 = snap([el("e9", "switch", "Push notifications", checked=True), el("e8", "switch", "Email notifications", checked=True)])
    assert missing_toggles(task, done, save_only, s2) == []
    assert missing_toggles('Enable "2FA" and save', [], save_only, s) == []


def test_unrequested_toggles_are_dropped_only_when_the_task_names_its_switches():
    from jev.engine import unrequested_toggles
    task = 'Turn off email notifications, turn on push notifications, set the digest day to "Friday", then save'
    s = snap([el("e8", "switch", "Email notifications", checked=True), el("e9", "switch", "Push notifications"),
              el("e10", "switch", "Weekly digest", checked=True), el("e6", "button", "Save changes")])
    plan = [{"op": "click", "id": i, "value": ""} for i in ("e8", "e9", "e10", "e6")]
    assert [a["id"] for a in unrequested_toggles(task, plan, s)] == ["e10"]
    # no explicit switch instruction (e.g. "select words similar to ..."): nothing is dropped
    cb = snap([el("e1", "checkbox", "bunnies")])
    assert unrequested_toggles("Select words similar to rabbit and click Submit", [{"op": "click", "id": "e1"}], cb) == []
