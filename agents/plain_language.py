"""Plain-language wording for a decision, for a reader with no background.

One module, used in two places:
  - the Approver agent calls `explain_decision` to write the explanation saved
    in each new decision record;
  - the "explain this decision" page (explain.py) calls the same function to
    show the explanation for any record, including records saved before this
    wording existed.

Every fact in the text comes from the decision record (the rule checks and the
facts worked out in code), the request's own fields, or the text of the Meko
memories the Policy agent used. Nothing is guessed: when a fact is missing,
the sentence that needs it falls back to the evidence recorded for the rule.

The wording never uses a rule ID, a tier code or a field name on its own. Tier
codes (T1 to T4) are always replaced by, or shown next to, what they mean in
money and requirements.

This module imports nothing from Meko or the model, so the page can use it
without calling either.
"""

import re

# Section 3 of policy PROC-001. A test checks this against the policy file.
TIERS = {
    "T1": {"band": "under $1,000", "from": None, "needs": None},
    "T2": {"band": "$1,000 to $9,999.99", "from": "$1,000", "needs": "a manager's sign-off"},
    "T3": {"band": "$10,000 to $49,999.99", "from": "$10,000",
           "needs": "a manager's sign-off and three competitive quotes"},
    "T4": {"band": "$50,000 and over", "from": "$50,000",
           "needs": "a manager's sign-off, three competitive quotes and a Finance Director review"},
}

RULE_TITLES = {
    "R1": "incomplete request", "R2": "vendor not eligible", "R3": "over budget",
    "R4": "missing manager sign-off", "R5": "missing quotes", "R6": "prohibited item",
    "E1": "high value", "E2": "sole source", "E3": "vendor on probation",
    "E4": "IT not in the pre-approved catalog", "E5": "conflict of interest",
    "E6": "possible split purchase",
}

# What each rule protects the company from, in one sentence.
GUARDS = {
    "R1": "A request must give every piece of required information so that it can be checked.",
    "R2": "The company buys only from vendors it has checked and approved, and never from "
          "a suspended one.",
    "R3": "A department may not spend more than it has left in its budget for the quarter.",
    "R4": "A manager must know about and agree to larger spending.",
    "R5": "Comparing quotes on large orders makes sure the company does not overpay.",
    "R6": "Company money may not be spent on gift cards, alcohol or items for personal use.",
    "E1": "The largest orders carry enough risk that a senior finance officer must check them.",
    "E2": "Skipping the usual three quotes is allowed only when just one supplier can "
          "provide the item, and someone must confirm that is true.",
    "E3": "A vendor on probation has had recent problems, so its larger orders are checked "
          "before the company commits.",
    "E4": "Computers and software that are not on the pre-approved list could put company "
          "systems or data at risk, so IT Security checks them first.",
    "E5": "An employee with a personal or financial tie to a vendor may not choose fairly, "
          "so someone independent checks the purchase.",
    "E6": "Splitting one purchase into smaller orders can avoid the sign-off or quotes that "
          "the full amount would need.",
}

FIELD_NAMES = {
    "requester": "who is asking", "department": "the department",
    "vendor": "the vendor", "item": "what is being bought",
    "category": "the category of purchase", "amount_usd": "the amount",
    "request_date": "the date of the request",
    "justification": "the business reason for the purchase",
}

CATEGORY_NAMES = {
    "it_hardware": "IT hardware", "software": "software", "gift_cards": "gift cards",
    "office_supplies": "office supplies", "warehouse_equipment": "warehouse equipment",
    "personal_use": "personal use",
}

VENDOR_STATUS = {
    "approved": "approved: the company may buy from this vendor",
    "probation": "on probation: the company may buy from this vendor, but orders over "
                 "$2,500 must be reviewed because of recent problems",
    "suspended": "suspended: the company may not buy from this vendor",
    "not on the list": "not on the Approved Vendor List: the company may not buy from "
                       "this vendor",
}

REVIEWER_NAMES = {"IT Security": "the IT Security team"}

MEMORY_PATTERN = re.compile(
    r"Purchase request (?P<request_id>PR-\d+) dated (?P<date>[\d-]+): (?P<requester>.+?) "
    r"\((?P<department>[^)]*)\) requested \$(?P<amount>[\d,]+(?:\.\d+)?) from "
    r"(?P<vendor>.+?) for (?P<item>.+?)\. Decision:")


# ---------------------------------------------------------------- small helpers


def money(value):
    return "an amount that was not recorded" if value is None else f"${value:,.2f}"


MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]

NUMBER_WORDS = {
    "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
    "eleven", "twelve", "fifteen", "twenty", "thirty", "forty", "fifty", "sixty",
    "seventy", "eighty", "ninety", "hundred",
}


def long_date(value):
    """"2026-11-12" as "November 12, 2026"; anything else unchanged."""
    match = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", str(value or "").strip())
    if not match:
        return value
    year, month, day = (int(g) for g in match.groups())
    if not 1 <= month <= 12:
        return value
    return f"{MONTHS[month - 1]} {day}, {year}"


def natural_item(item, vendor=None):
    """An item as it reads inside a sentence: "Sixty high-visibility vests" becomes
    "sixty high-visibility vests", "Bulk order of boxes" becomes "a bulk order of boxes".

    The first word keeps its capital when it is a name (it appears in the vendor's
    name) or an abbreviation. A count or a plural needs no "a"; a single thing gets
    "a" or "an".
    """
    item = (item or "").strip()
    if not item:
        return "the item"
    first, _, rest = item.partition(" ")
    is_name = (first.isupper() and len(first) > 1) or (
        vendor and first.lower() in {w.lower() for w in re.findall(r"[\w-]+", vendor)})
    text = item if is_name else first.lower() + (" " + rest if rest else "")
    if first.lower() in NUMBER_WORDS or first[:1].isdigit() or first.startswith("$"):
        return text
    head = re.split(r" (?:of|for|with)\b|,", item, maxsplit=1)[0]
    last = head.split()[-1].lower()
    if last.endswith("s") and not last.endswith(("ss", "us", "is")):
        return text
    if " and " in head:
        return text
    return ("an " if text[:1].lower() in "aeiou" else "a ") + text



def tier_meaning(tier):
    """What a tier code means, e.g. "orders of $1,000 to $9,999.99 need a manager's sign-off"."""
    info = TIERS.get(tier)
    if not info:
        return None
    band = info["band"]
    orders = f"orders {band}" if band.startswith("under") else f"orders of {band}"
    if info["needs"] is None:
        return f"{orders} need no extra sign-off"
    return f"{orders} need {info['needs']}"


def tier_with_meaning(tier):
    """A tier code with its meaning beside it, for places that show the code."""
    meaning = tier_meaning(tier)
    return f"approval band {tier} ({meaning})" if meaning else f"approval band {tier}"


def tier_key(text):
    """Lines explaining each tier code that appears in a piece of recorded text."""
    codes = sorted(set(re.findall(r"\bT[1-4]\b", text or "")))
    return [f"{code} means {tier_meaning(code)}." for code in codes]


# Field names and values that can appear in text recorded word for word.
FIELD_KEY = {
    "conflict_of_interest_declared": "whether the requester declared a personal or "
                                     "financial tie to the vendor",
    "conflict_of_interest_note": "the requester's note about that tie",
    "sole_source_justification": "a statement that only one supplier can provide the item",
    "manager_signoff": "the manager who signed off",
    "quotes_attached": "the number of competitive quotes attached",
    "catalog_item": "the Pre-Approved IT Catalog item named on the request",
    "amount_usd": "the amount in US dollars",
    "request_date": "the date of the request",
    "missing_required_fields": "required information left out",
    "gift_cards": "the category gift cards",
    "it_hardware": "the category IT hardware",
    "office_supplies": "the category office supplies",
    "warehouse_equipment": "the category warehouse equipment",
    "personal_use": "items for personal use",
}


def field_key(text):
    """Lines explaining each field name (a word with underscores) in recorded text."""
    names = sorted(set(re.findall(r"\b[a-z]+(?:_[a-z0-9]+)+\b", text or "")))
    return [f"{name} means {FIELD_KEY.get(name, 'a field in the saved record: ' + name.replace('_', ' '))}."
            for name in names]


def rule_label(rule):
    title = RULE_TITLES.get(rule)
    return f"{rule} ({title})" if title else rule


def rule_list(rules):
    return ", ".join(rule_label(r) for r in rules) or "none"


def field_list(fields):
    names = [FIELD_NAMES.get(f, f.replace("_", " ")) for f in fields]
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def category_name(category):
    if not isinstance(category, str) or not category.strip():
        return None
    return CATEGORY_NAMES.get(category, category.replace("_", " "))


def sentence(text):
    text = text.strip()
    return text if text.endswith((".", "!", "?")) else text + "."


def _blank(value):
    return value is None or (isinstance(value, str) and not value.strip())


def _vendor(request):
    vendor = (request or {}).get("vendor")
    return "the vendor" if _blank(vendor) else vendor


def _requester(request):
    who = (request or {}).get("requester")
    return "the requester" if _blank(who) else who


def _cap(text):
    return text[:1].upper() + text[1:]


def _days_earlier(n):
    if n is None:
        return " earlier"
    if n == 0:
        return " earlier the same day"
    return f" {'1 day' if n == 1 else f'{n} days'} earlier"


def _plain_evidence(check):
    """The recorded evidence, with every tier code given its meaning."""
    text = check.get("evidence") or "No evidence was recorded."
    text = re.sub(r"\btier (T[1-4])\b", lambda m: tier_with_meaning(m.group(1)), text)
    return re.sub(r"\b(T[1-4])\b(?! \()", lambda m: tier_with_meaning(m.group(1)), text)


# ---------------------------------------------------------------- earlier requests


def parse_memory(text):
    """The fields of one decision memory, or None if it is not in the usual form."""
    match = MEMORY_PATTERN.search(text or "")
    if not match:
        return None
    found = match.groupdict()
    found["amount_usd"] = float(found.pop("amount").replace(",", ""))
    return found


def earlier_requests(facts, memories=None, items=None):
    """Earlier requests used for the split-purchase check, with the item each was for.

    The request ID, date, amount and days come from the computed facts. The item
    comes from the Meko memory text when it names it, otherwise from `items`
    (request ID to item, which the page fills from data/purchase_requests.json).
    """
    from_memory = {}
    for text in memories or []:
        parsed = parse_memory(text)
        if parsed:
            from_memory[parsed["request_id"]] = parsed
    found = []
    for entry in (facts or {}).get("earlier_requests_same_requester_and_vendor_within_7_days") or []:
        rid = entry.get("request_id")
        memory = from_memory.get(rid, {})
        found.append({**entry, "item": memory.get("item") or (items or {}).get(rid),
                      "found_in_memory_text": bool(memory)})
    return found


def describe_earlier(entry):
    """One earlier request as "PR-013, dated November 9, 2026, $900.00, for sixty ..."."""
    parts = [entry.get("request_id") or "an earlier request"]
    if entry.get("request_date"):
        parts.append(f"dated {long_date(entry['request_date'])}")
    if entry.get("amount_usd") is not None:
        parts.append(money(entry["amount_usd"]))
    text = ", ".join(parts)
    if entry.get("item"):
        text += f", for {natural_item(entry['item'], entry.get('vendor'))}"
    return text


# ---------------------------------------------------------------- one rule


def _order(amount, said):
    """", for $850.00," the first time an amount is stated, "" after that.

    `said` is the set of amounts already stated in this explanation (None means
    the sentence stands alone, so the amount is always stated).
    """
    if amount is None:
        return ""
    if said is not None:
        if amount in said:
            return ""
        said.add(amount)
    return f", for {money(amount)},"


def rule_facts(rule, check, facts, request=None, earlier=None, said=None):
    """The specific facts for one rule, in plain words, whether or not it applied.

    Thresholds are stated as the policy sets them ("orders of $1,000 or more
    need a manager's sign-off"). Pass the same `said` set for every sentence
    of one explanation so the order's amount is stated only once.
    """
    facts, request, check = facts or {}, request or {}, check or {}
    applies = bool(check.get("applies"))
    amount = facts.get("amount_usd", request.get("amount_usd"))
    vendor, who, item = _vendor(request), _requester(request), request.get("item")
    status = facts.get("vendor_status")

    def this_order():
        return f"this order{_order(amount, said)}"

    if rule == "R1":
        missing = facts.get("missing_required_fields")
        if missing is None:
            return _plain_evidence(check)
        if missing:
            return f"The request leaves out {field_list(missing)}."
        return "Every piece of required information is filled in."

    if rule == "R2":
        if status == "suspended":
            return f"{_cap(vendor)} is suspended on the company's Approved Vendor List."
        if status == "not on the list":
            count = facts.get("vendor_list_vendor_count")
            whole = f" The whole list ({count} vendors) was checked." if count else ""
            return f"{_cap(vendor)} is not on the company's Approved Vendor List.{whole}"
        if status in ("approved", "probation"):
            return f"{_cap(vendor)} is on the company's Approved Vendor List, marked {status}."
        return _plain_evidence(check)

    if rule == "R3":
        budget = facts.get("department_budget_remaining_usd")
        if amount is None or budget is None:
            return _plain_evidence(check)
        dept = request.get("department")
        dept = f"the {dept} department" if not _blank(dept) else "the department"
        if applies:
            return (f"{_cap(this_order())} is more than the {money(budget)} {dept} has left "
                    f"in its budget this quarter.")
        return f"{_cap(this_order())} fits within the {money(budget)} {dept} has left this quarter."

    if rule == "R4":
        if amount is None:
            return _plain_evidence(check)
        if amount < 1000:
            return (f"Orders of $1,000 or more need a manager's sign-off, and "
                    f"{this_order()} is under that.")
        signer = request.get("manager_signoff")
        if applies:
            return (f"Orders of $1,000 or more need a manager's sign-off, and "
                    f"{this_order()} has none recorded.")
        by = f" ({signer})" if not _blank(signer) else ""
        return (f"Orders of $1,000 or more need a manager's sign-off, and {this_order()} "
                f"has one recorded{by}.")

    if rule == "R5":
        if amount is None:
            return _plain_evidence(check)
        if amount < 10000:
            return (f"Orders of $10,000 or more need three competitive quotes, and "
                    f"{this_order()} is under that.")
        quotes = facts.get("quotes_attached", request.get("quotes_attached"))
        sole = facts.get("sole_source_justification_attached")
        got = (f"{quotes} quote{'' if quotes == 1 else 's'}" if quotes is not None
               else "an unrecorded number of quotes")
        if applies:
            return (f"Orders of $10,000 or more need three competitive quotes, or a statement "
                    f"that only one supplier can provide the item. {_cap(this_order())} has "
                    f"only {got} attached and no such statement.")
        if sole:
            return (f"Orders of $10,000 or more need three competitive quotes. Instead, "
                    f"{this_order()} has a statement attached that only one supplier can "
                    f"provide the item.")
        return (f"Orders of $10,000 or more need three competitive quotes, and "
                f"{this_order()} has {got} attached.")

    if rule == "R6":
        what = "is" if applies else "is not"
        subject = ("the request" if _blank(item)
                   else f"the request, for {natural_item(item, request.get('vendor'))},")
        return (f"The AI model read the request and judged that {subject} {what} for gift "
                f"cards, alcohol or items for personal use.")

    if rule == "E1":
        if amount is None:
            return _plain_evidence(check)
        if applies:
            return (f"Orders of $50,000 or more need a Finance Director review, and "
                    f"{this_order()} is that large.")
        return (f"Orders of $50,000 or more need a Finance Director review, and "
                f"{this_order()} is under that.")

    if rule == "E2":
        if amount is None:
            return _plain_evidence(check)
        if amount < 10000:
            return (f"Orders of $10,000 or more need three competitive quotes, and "
                    f"{this_order()} is under that, so the single-supplier exception does "
                    f"not come into it.")
        if applies:
            return (f"Orders of $10,000 or more normally need three competitive quotes. "
                    f"Instead, {this_order()} has a statement attached that only one "
                    f"supplier can provide the item (a sole-source justification).")
        return (f"{_cap(this_order())} has no statement attached that only one supplier "
                f"can provide the item.")

    if rule == "E3":
        if status == "probation" and amount is not None:
            over = "is over that" if amount > 2500 else "is not"
            return (f"{_cap(vendor)} is on probation on the Approved Vendor List because of "
                    f"recent problems, and orders over $2,500 from a vendor on probation must "
                    f"be reviewed. {_cap(this_order())} {over}.")
        if status in ("approved", "suspended", "not on the list"):
            return f"{_cap(vendor)} is not on probation."
        return _plain_evidence(check)

    if rule == "E4":
        if not facts.get("category_is_it_hardware_or_software", False):
            if "category_is_it_hardware_or_software" not in facts:
                return _plain_evidence(check)
            return "The purchase is not IT hardware or software."
        if facts.get("item_is_in_pre_approved_it_catalog"):
            named = request.get("catalog_item")
            what = f'"{named}"' if not _blank(named) else "the item"
            return f"The purchase is IT hardware or software, and {what} is on the company's Pre-Approved IT Catalog."
        if facts.get("item_is_in_pre_approved_it_catalog") is False:
            what = ("The item" if _blank(item)
                    else f"The request, for {natural_item(item, request.get('vendor'))},")
            return (f"{what} is for IT hardware or software that is not on the company's "
                    f"Pre-Approved IT Catalog.")
        return _plain_evidence(check)

    if rule == "E5":
        declared = facts.get("conflict_of_interest_declared")
        if declared is None:
            return _plain_evidence(check)
        if declared:
            note = request.get("conflict_of_interest_note")
            text = f"{_cap(who)} declared a personal or financial relationship with {vendor}."
            return text + (f" The note on the request says: {sentence(note)}" if not _blank(note) else "")
        return f"{_cap(who)} declared no personal or financial relationship with {vendor}."

    if rule == "E6":
        earlier = earlier if earlier is not None else earlier_requests(facts)
        if not earlier:
            return (f"Meko's memory holds no earlier order by {who} to {vendor} in the 7 days "
                    f"before this one.")
        combined, combined_tier = facts.get("combined_amount_usd"), facts.get("combined_tier")
        alone = facts.get("highest_tier_of_any_single_request")
        if combined is None or combined_tier not in TIERS or alone not in TIERS:
            return _plain_evidence(check)
        lines = [_earlier_sentence(who, vendor, earlier)]
        count = len(earlier) + 1
        both = "two" if count == 2 else str(count)
        lines.append(f"Together the {both} orders come to {money(combined)}.")
        if applies:
            threshold = TIERS[combined_tier]["from"]
            lines.append(f"Orders of {threshold} or more need {TIERS[combined_tier]['needs']}, "
                         f"and each order alone is under that, so this may be one "
                         f"purchase split in {'two' if count == 2 else 'parts'}.")
        else:
            lines.append("That total needs no more sign-off or quotes than the largest order "
                         "alone, so this is not treated as a split purchase.")
        lines.append(f"The earlier order{' was' if len(earlier) == 1 else 's were'} found in Meko's memory.")
        return " ".join(lines)

    return _plain_evidence(check)


def _earlier_sentence(who, vendor, earlier):
    who = "The same requester" if who == "the requester" else who
    if len(earlier) == 1:
        e = earlier[0]
        what = natural_item(e["item"], vendor) if e.get("item") else "goods"
        days = _days_earlier(e.get("days_before"))
        when = f", on {long_date(e['request_date'])}" if e.get("request_date") else ""
        return (f"{who} ordered {what} for {money(e.get('amount_usd'))} from the same vendor"
                f"{days} ({e.get('request_id')}{when}).")
    listed = "; ".join(describe_earlier({**e, "vendor": vendor}) for e in earlier)
    return f"{who} placed {len(earlier)} earlier orders with the same vendor in the 7 days before: {listed}."


def rule_explanation(rule, check, facts, request=None, earlier=None, said=None):
    """Facts for one rule followed by what the rule guards against."""
    text = sentence(rule_facts(rule, check, facts, request, earlier, said))
    if rule == "E6" and "split" in text:
        return text
    return f"{text} {GUARDS.get(rule, '')}".strip()


# ---------------------------------------------------------------- the whole decision


def opening(decision, reviewers):
    if decision == "REJECT":
        return "This request is rejected."
    if decision == "ESCALATE":
        names = [REVIEWER_NAMES.get(r, f"the {r}") for r in reviewers]
        return (f"This request is not rejected, but it must be reviewed by "
                f"{' and '.join(names) or 'a named reviewer'} before it can go ahead.")
    return "This request is approved. It meets every rule in the procurement policy."


def explain_decision(decision, rules, reviewers, checks, facts=None, request=None,
                     memories=None, items=None):
    """The plain-language explanation of one decision.

    `checks` maps rule ID to its check; `facts` are the computed facts;
    `request` the request's fields; `memories` the Meko memory texts the Policy
    agent used; `items` an optional request-ID-to-item map for earlier requests.
    """
    earlier = earlier_requests(facts, memories, items)
    said = set()  # amounts already stated, so each is stated once
    parts = [opening(decision, reviewers)]
    if decision in ("REJECT", "ESCALATE"):
        parts += [rule_explanation(rule, checks.get(rule, {}), facts, request, earlier, said)
                  for rule in rules]
    else:
        for rule in ("R2", "R3", "R4", "R5", "E3"):
            if rule not in checks:
                continue
            if rule == "R5" and (facts or {}).get("amount_usd", 0) < 10000:
                continue
            if rule == "R2" and (facts or {}).get("vendor_status") == "probation":
                continue
            if rule == "E3" and (facts or {}).get("vendor_status") != "probation":
                continue
            parts.append(sentence(rule_facts(rule, checks[rule], facts, request, earlier, said)))
        if earlier and "E6" in checks:
            parts.append(sentence(rule_facts("E6", checks["E6"], facts, request, earlier, said)))
    return " ".join(parts)


# ---------------------------------------------------------------- where the knowledge came from

KNOWLEDGE_MODE_NAMES = {
    "per-run": "retrieved once for the whole run",
    "per-request": "retrieved for this request alone",
}


def knowledge_mode_name(mode):
    """A short plain label for the knowledge mode; a record without one was made per request."""
    return KNOWLEDGE_MODE_NAMES.get(mode or "per-request", "not recorded")


def knowledge_source(mode, searches, conversation_id=None):
    """One or two plain sentences on where the policy and reference data came from.

    `searches` is the number of knowledge searches behind the data; for the
    per-run mode, the searches made once for the whole run. Records made before
    the mode was recorded (December 10, 2026) were all made per request.
    """
    count = f"{searches} search{'es' if searches != 1 else ''}"
    if mode == "per-run":
        where = f" (ID {conversation_id})" if conversation_id else ""
        return (f"The policy and reference data were retrieved once for the whole run, with "
                f"{count} of the Meko knowledge base in a separate Meko conversation{where}, "
                f"and the same result was used for every request in that run. This request "
                f"made no knowledge base searches of its own.")
    if mode == "per-request":
        return (f"The policy and reference data were retrieved for this request alone, with "
                f"{count} of the Meko knowledge base in this request's own Meko conversation.")
    return (f"The policy and reference data were retrieved for this request alone, with "
            f"{count} of the Meko knowledge base in this request's own Meko conversation. "
            f"(This record was saved before the way of retrieving was recorded; every record "
            f"from that time was made this way.)")
