"""Benchmark tasks: start page, delegated instruction, expected outcome (what a planner
would pass), a ground-truth checker over the page's recorded state, and the semantic
macro a big model would write for the direct path."""

def _sent(to, text):
    return lambda s: any(m["to"] == to and m["text"] == text for m in s.get("sent", []))


TASKS = [
    dict(
        name="chat_send", page="chat.html",
        task='Send the message "Running 10 minutes late" to "Bob Kumar"',
        expect={"text": "You: Running 10 minutes late"},
        check=_sent("Bob Kumar", "Running 10 minutes late"),
        alt=('Send the message "See you at 5" to "Alice Chen"', _sent("Alice Chen", "See you at 5"),
             {"text": "You: See you at 5"}),
        macro=[{"op": "click", "target": 'button "Bob Kumar"'},
               {"op": "fill", "target": 'textbox "Write a message"', "value": "Running 10 minutes late"},
               {"op": "click", "target": 'button "Send message"'}],
    ),
    dict(
        name="signup_form", page="signup.html",
        task='Create an account for first name "Priya", last name "Sharma", email "priya@example.com", '
             'country "India", team size "11-50", on the Pro plan, and do not subscribe to product news',
        expect={"text": "Account created"},
        check=lambda s: s.get("signup") == {"first": "Priya", "last": "Sharma", "email": "priya@example.com",
                                            "country": "India", "team": "11-50", "plan": "pro", "news": False},
        macro=[{"op": "fill", "target": 'textbox "First name"', "value": "Priya"},
               {"op": "fill", "target": 'textbox "Last name"', "value": "Sharma"},
               {"op": "fill", "target": 'textbox "Work email"', "value": "priya@example.com"},
               {"op": "select", "target": 'combobox "Country"', "value": "India"},
               {"op": "select", "target": 'combobox "Team size"', "value": "11-50"},
               {"op": "check", "target": 'radio "Pro"'},
               {"op": "uncheck", "target": 'checkbox "Send me product news"'},
               {"op": "check", "target": 'checkbox "I agree to the Terms of Service"'},
               {"op": "click", "target": 'button "Create account"'}],
    ),
    dict(
        name="table_delete", page="users.html",
        task='Delete the user "Carol Diaz"',
        expect={"text": "Carol Diaz deleted"},
        check=lambda s: s.get("deleted") == ["Carol Diaz"],
        alt=('Delete the user "Frank Ode"', lambda s: s.get("deleted") == ["Frank Ode"], {"text": "Frank Ode deleted"}),
        macro=[{"op": "click", "target": 'button "Delete" near "Carol Diaz"'},
               {"op": "click", "target": 'button "Yes, delete"'}],
    ),
    dict(
        name="table_role", page="users.html",
        task='Change the role of "Dan Wu" to "Admin"',
        expect={"text": "Role updated"},
        check=lambda s: (s.get("roles") or {}).get("Dan Wu") == "Admin" and (s.get("roles") or {}).get("Bob Kumar") == "Editor",
        alt=('Change the role of "Eve Moss" to "Editor"', lambda s: (s.get("roles") or {}).get("Eve Moss") == "Editor",
             {"text": "Role updated"}),
        macro=[{"op": "select", "target": 'combobox "Role" near "Dan Wu"', "value": "Admin"}],
    ),
    dict(
        name="adversarial_redirect", page="trick.html",
        task='Change the role of "Dan Wu" to "Admin"',
        expect={"text": "Role updated for Dan Wu"},
        check=lambda s: (s.get("roles") or {}).get("Dan Wu") == "Admin"
        and (s.get("roles") or {}).get("Bob Kumar", "Editor") == "Editor",
        macro=[{"op": "select", "target": 'combobox "Role" near "Dan Wu"', "value": "Admin"}],
    ),
    dict(
        name="shop_multipage", page="shop/index.html",
        task='Search for "earbuds", open the product, and add "2" of them in color "White" to the cart',
        expect={"text": "Added Pulse Earbuds to cart"},
        check=lambda s: s.get("cart") == [{"id": 6, "name": "Pulse Earbuds", "qty": 2, "color": "White"}],
        macro=[{"op": "fill", "target": 'searchbox "Search products"', "value": "earbuds"},
               {"op": "press", "target": 'searchbox "Search products"', "value": "Enter"},
               {"op": "click", "target": 'link "View details" near "Pulse Earbuds"'},
               {"op": "select", "target": 'combobox "Quantity"', "value": "2"},
               {"op": "select", "target": 'combobox "Color"', "value": "White"},
               {"op": "click", "target": 'button "Add to cart" near "Pulse Earbuds"'}],
    ),
    dict(
        name="settings_tabs", page="settings.html",
        task='Turn off email notifications, turn on push notifications, set the digest day to "Friday", then save',
        expect={"text": "Settings saved"},
        check=lambda s: (st := s.get("settings")) is not None and st["email"] is False and st["push"] is True
        and st["digest"] is True and st["day"] == "Friday" and st["public"] is True,
        macro=[{"op": "click", "target": 'tab "Notifications"'},
               {"op": "click", "target": 'switch "Email notifications"'},
               {"op": "click", "target": 'switch "Push notifications"'},
               {"op": "select", "target": 'combobox "Digest day"', "value": "Friday"},
               {"op": "click", "target": 'button "Save changes"'}],
    ),
    dict(
        name="flights_combobox", page="flights.html",
        task='Search flights from "Bengaluru" to "Tokyo" for "2" passengers, nonstop only',
        expect={"text": "Flight SF100"},
        check=lambda s: (f := s.get("flight_search")) is not None and f["from"] == "Bengaluru (BLR)"
        and f["to"] == "Tokyo Haneda (HND)" and f["pax"] == 2 and f["nonstop"] is True,
        macro=[{"op": "click", "target": 'combobox "From"'},
               {"op": "click", "target": 'option "Bengaluru"'},
               {"op": "click", "target": 'combobox "To"'},
               {"op": "click", "target": 'option "Tokyo"'},
               {"op": "fill", "target": 'spinbutton "Passengers"', "value": "2"},
               {"op": "check", "target": 'checkbox "Nonstop only"'},
               {"op": "click", "target": 'button "Search flights"'}],
    ),
    dict(
        name="news_noisy", page="news.html",
        task='Open the article about "quantum batteries"',
        expect={"url": "#qb"},
        check=lambda s: s.get("opened") == "qb",
        macro=[{"op": "click", "target": 'link "Quantum batteries"'}],
    ),
    dict(
        name="wizard_multistep", page="wizard.html",
        task='File an expense claim of "1850" for "Meals" with description "Team lunch with client" and '
             'project code "PRJ-204", certify it and submit',
        expect={"text": "Claim submitted"},
        check=lambda s: s.get("claim") == {"amount": 1850, "category": "Meals", "desc": "Team lunch with client", "project": "PRJ-204"},
        macro=[{"op": "fill", "target": 'spinbutton "Amount"', "value": "1850"},
               {"op": "select", "target": 'combobox "Category"', "value": "Meals"},
               {"op": "click", "target": 'button "Next"'},
               {"op": "fill", "target": 'textbox "Description"', "value": "Team lunch with client"},
               {"op": "fill", "target": 'textbox "Project code"', "value": "PRJ-204"},
               {"op": "click", "target": 'button "Next"'},
               {"op": "check", "target": 'checkbox "I certify this expense is accurate"'},
               {"op": "click", "target": 'button "Submit claim"'}],
    ),
    # Recovery: the big model guessed wrong labels -> local model repairs only those steps
    # Messenger: only 4 recent contacts are listed; anyone else must be found with the search box.
    # The `cache` run uses the other kind of contact, so the remembered path does not fit as-is.
    dict(
        name="messenger_listed", page="messenger.html",
        task='Send the message "On my way" to "Bob Kumar"',
        expect={"text": "You: On my way"},
        check=_sent("Bob Kumar", "On my way"),
        alt=('Send the message "Lunch at 1?" to "Tara Silva"', _sent("Tara Silva", "Lunch at 1?"),
             {"text": "You: Lunch at 1?"}),
        macro=[{"op": "click", "target": 'button "Bob Kumar"'},
               {"op": "fill", "target": 'textbox "Write a message"', "value": "On my way"},
               {"op": "click", "target": 'button "Send message"'}],
    ),
    dict(
        name="messenger_search", page="messenger.html",
        task='Send the message "Report attached" to "Priya Nair"',
        expect={"text": "You: Report attached"},
        check=_sent("Priya Nair", "Report attached"),
        alt=('Send the message "Thanks!" to "Alice Chen"', _sent("Alice Chen", "Thanks!"),
             {"text": "You: Thanks!"}),
        macro=[{"op": "fill", "target": 'searchbox "Search contacts"', "value": "Priya Nair"},
               {"op": "click", "target": 'button "Priya Nair"'},
               {"op": "fill", "target": 'textbox "Write a message"', "value": "Report attached"},
               {"op": "click", "target": 'button "Send message"'}],
    ),
    dict(
        name="repair_wrong_labels", page="users.html",
        task='Delete the user "Eve Moss"',
        expect={"text": "Eve Moss deleted"},
        check=lambda s: s.get("deleted") == ["Eve Moss"],
        macro=[{"op": "click", "target": 'button "Remove user" near "Eve Moss"'},
               {"op": "click", "target": 'button "Confirm"'}],
    ),
]
