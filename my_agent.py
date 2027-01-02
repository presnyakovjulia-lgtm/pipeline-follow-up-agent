"""Pipeline follow-up agent, built one lesson at a time. All data is made up."""
import html
import json
import os
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timezone


# HELPER: call an online service, and try again if it is busy or failing.
def call_api(url, key, body=None, tries=3):
    for attempt in range(tries):
        request = urllib.request.Request(
            url,
            data=json.dumps(body).encode() if body else None,
            headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            problem = "error " + str(error.code) + ": " + error.read().decode()[:600]
            if "per-day" in problem or (error.code != 429 and error.code < 500):
                break  # our mistake (for example a wrong key), so trying again won't help
        except OSError as error:
            problem = "connection problem: " + str(error)
        if attempt < tries - 1:
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(problem)


# STEPS 1-2: made-up data, used when there is no HubSpot token

accounts = {
    "A1": {"company": "Blue Fig Labs", "contact": "Noa"},
    "A2": {"company": "Cedar Loop", "contact": "Omer"},
    "A3": {"company": "Harbor Kite", "contact": "Dana"},
}

deals = [
    {"id": "D1", "account_id": "A1", "amount": 40000, "stage": "Proposal", "last_activity": "2026-11-20"},
    {"id": "D2", "account_id": "A2", "amount": 15000, "stage": "Demo", "last_activity": "2026-12-18"},
    {"id": "D3", "account_id": "A3", "amount": 62000, "stage": "Negotiation", "last_activity": "2026-12-01"},
]


# HUBSPOT: read the CRM, and add notes to deals
HUBSPOT = "https://api.hubapi.com/crm/objects/2026-09/"


def hubspot(path):
    return call_api(HUBSPOT + path, os.environ["HUBSPOT_TOKEN"])


def add_note(deal_number, text):
    """Add a note to one deal. Only tried once, so we never get the same note twice."""
    note = {
        "properties": {
            "hs_timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
            "hs_note_body": html.escape(text).replace("\n", "<br>"),
        },
        "associations": [{
            "to": {"id": deal_number},
            "types": [{"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": 214}],  # 214 = note on a deal
        }],
    }
    return call_api(HUBSPOT + "notes", os.environ["HUBSPOT_TOKEN"], note, tries=1)


def first_id(record, kind):
    """The id of the first company or contact linked to a HubSpot record."""
    linked = record.get("associations", {}).get(kind, {}).get("results", [])
    return linked[0]["id"] if linked else None


def load_deals():
    if not os.environ.get("HUBSPOT_TOKEN"):
        return deals
    page = hubspot("deals?limit=100&properties=dealname,amount,last_activity,hs_is_closed&associations=companies")
    return [{
        "id": deal["properties"]["dealname"],
        "hubspot_number": deal["id"],
        "amount": float(deal["properties"].get("amount") or 0),  # 0 means no amount saved
        "account_id": first_id(deal, "companies"),
        "last_activity": deal["properties"].get("last_activity"),
    } for deal in page["results"] if deal["properties"].get("hs_is_closed") != "true"]


# STEP 3: a tool is a function
def get_account(account_id):
    if not os.environ.get("HUBSPOT_TOKEN"):
        return accounts[account_id]
    company = hubspot("companies/" + str(int(account_id)) + "?properties=name&associations=contacts")
    contact_id = first_id(company, "contacts")
    contact = hubspot("contacts/" + contact_id + "?properties=firstname") if contact_id else None
    return {"company": company["properties"]["name"],
            "contact": contact["properties"]["firstname"] if contact else "no contact saved"}


# STEP 4: days quiet, with the 7-day rule
def list_deals():
    result = []
    for deal in load_deals():
        if not deal["last_activity"]:
            continue  # no date saved, so we can't count the quiet days
        days_quiet = (date.today() - date.fromisoformat(deal["last_activity"])).days
        result.append({
            "id": deal["id"],
            "account_id": deal["account_id"],
            "days_quiet": days_quiet,
            "needs_follow_up": days_quiet > 7,
        })
    return sorted(result, key=lambda deal: deal["days_quiet"], reverse=True)


# STEP 9: save a message, but only after a person says yes
drafts = []


def save_draft(deal_id, contact, message):
    found = [deal for deal in load_deals() if deal["id"] == deal_id]
    if len(found) != 1:
        return "Error: could not find exactly one deal called " + deal_id + ". Nothing was saved."
    if os.environ.get("HUBSPOT_TOKEN"):
        add_note(found[0]["hubspot_number"], "Draft follow-up for " + contact + " (not sent):\n" + message)
    drafts.append({"contact": contact, "message": message})
    return "Saved."


NEEDS_APPROVAL = ["save_draft"]
refused_deals = set()  # deals that got a no in this run, so nobody is asked about them again
MANAGER_LIMIT = 50000  # above this, a manager must say yes too


def ask_person(request):
    print()
    print("The agent wants to use", request["tool"])
    for name, value in request["input"].items():
        print("  " + name + ": " + str(value))
    return input("Type yes, no, or what to change: ").strip()


def manager_says_yes(deal_id):
    """Small deals don't need the manager. The amount comes from the CRM, never from the model."""
    amounts = [deal["amount"] for deal in load_deals() if deal["id"] == deal_id]
    if len(amounts) == 1 and 0 < amounts[0] <= MANAGER_LIMIT:
        return True
    print("This deal needs a manager. Amount:", amounts[0] if amounts else "unknown")
    return input("Manager, do you approve? Type yes or no: ").strip().lower() == "yes"


def check_approval(request):
    """Returns the reason for refusing, or None when everyone has said yes."""
    deal_id = request["input"]["deal_id"]
    if deal_id in refused_deals:
        return "This deal already got a no. Nothing was saved. Go on to the next deal, or finish."
    answer = ask_person(request)
    if answer.lower() in ["no", ""]:
        refused_deals.add(deal_id)
        return "The person said no to this deal. Nothing was saved. Do not write another message for it."
    if answer.lower() != "yes":
        return ("Not saved yet. The person wants this change: " + answer
                + ". Rewrite the message and call save_draft again for the same contact.")
    if not manager_says_yes(deal_id):
        refused_deals.add(deal_id)
        return "The manager said no. Nothing was saved. Do not try again for this deal."
    return None


# STEP 5: the menu the model reads
tool_descriptions = [
    {
        "name": "list_deals",
        "description": "List all open deals and how many days each has been quiet.",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "get_account",
        "description": "Get the company and contact for one account.",
        "input_schema": {
            "type": "object",
            "properties": {"account_id": {"type": "string"}},
            "required": ["account_id"],
        },
    },
    {
        "name": "save_draft",
        "description": "Save a follow-up message as a note on the deal. It is saved, not sent. deal_id is the id from list_deals.",
        "input_schema": {
            "type": "object",
            "properties": {"deal_id": {"type": "string"}, "contact": {"type": "string"},
                           "message": {"type": "string"}},
            "required": ["deal_id", "contact", "message"],
        },
    },
]


# STEP 6: a fake model that follows a script
# It reads the history to see what it already knows, then picks the next move.
def fake_model(history):
    if not history:
        return {"tool": "list_deals", "input": {}}

    all_deals = history[0]["result"]
    to_follow_up = [deal for deal in all_deals if deal["needs_follow_up"]]
    looked_up = [step for step in history if step["request"]["tool"] == "get_account"]
    written = [step for step in history if step["request"]["tool"] == "save_draft"]

    if len(looked_up) < len(to_follow_up):
        next_deal = to_follow_up[len(looked_up)]
        return {"tool": "get_account", "input": {"account_id": next_deal["account_id"]}}

    names = [step["result"]["contact"] for step in looked_up]
    if len(written) < len(names):
        name = names[len(written)]
        return {"tool": "save_draft", "input": {
            "deal_id": to_follow_up[len(written)]["id"], "contact": name, "message": "Hi " + name + ", do you have time to talk this week?"}}

    return {"answer": "Follow up with " + " and ".join(names) + "."}


# STEP 7: the harness runs the tool the model asked for
tools = {"list_deals": list_deals, "get_account": get_account, "save_draft": save_draft}


def run_tool(request):
    name = request["tool"]
    if name not in tools:
        return "Error: there is no tool called " + name
    try:
        if name in NEEDS_APPROVAL:
            refused = check_approval(request)
            if refused:
                return refused
        return tools[name](**request["input"])
    except Exception as error:  # tell the model what went wrong instead of crashing
        return "Error: " + type(error).__name__ + ": " + str(error)


# STEP 13: the log. One line for each thing that happened in the last run.
run_log = []


def add_to_log(what, started, tokens=None):
    tokens = tokens or {}
    run_log.append({"what": what, "seconds": time.time() - started,
                    "read": tokens.get("prompt_tokens") or 0,
                    "written": tokens.get("completion_tokens") or 0})


def print_log():
    print("Step  Seconds  Tokens read  Tokens written  What happened")
    for number, line in enumerate(run_log, start=1):
        print(f"{number:>4}  {line['seconds']:>7.1f}  {line['read']:>11}  {line['written']:>14}  {line['what']}")
    print("Total:", round(sum(line["seconds"] for line in run_log), 1), "seconds,",
          sum(line["read"] for line in run_log), "tokens read,",
          sum(line["written"] for line in run_log), "tokens written")


# STEP 8: the loop. Ask the model, run the tool, remember the result, repeat.
def run_agent(model, max_turns=20):
    refused_deals.clear()  # a no counts for this run only
    run_log.clear()
    history = []
    for turn in range(max_turns):
        started = time.time()
        reply = model(history)
        tokens = reply.pop("tokens", None)  # for the log only, the model doesn't need it
        if "answer" in reply:
            add_to_log("model gave its answer", started, tokens)
            return reply["answer"]
        given = reply["input"] if isinstance(reply["input"], dict) else {}
        name = given.get("contact") or given.get("account_id") or ""
        add_to_log("model asked for " + reply["tool"] + " " + str(name), started, tokens)
        print("Turn", turn + 1, "- model asks for:", reply["tool"], reply["input"])
        started = time.time()  # for save_draft this includes waiting for a person
        result = run_tool(reply)
        short = str(len(result)) + " deals" if isinstance(result, list) else str(result)[:70]
        add_to_log("tool result: " + short, started)
        history.append({"request": reply, "result": result})
    return "Stopped: too many turns."


# REAL MODEL: the same job as fake_model, but OpenRouter does the thinking.
# If the first free model is busy, the next one is tried.
MODEL_NAMES = ["nvidia/nemotron-3.5-super-vl:free", "nvidia/nemotron-3.5-lightning:free", "z-ai/glm-5.3:free"]
TASK = ("You are a sales assistant. Find the deals that need a follow-up, look up "
        "the contact for each one, and save a short, friendly follow-up message for "
        "each contact with save_draft. Then tell me who to follow up with and why, "
        "and which messages were saved. "
        "Use only facts from the tools. Keep the deals in the order list_deals gives.")


def build_messages(history):
    """Turn our history into the chat format the model expects."""
    messages = [{"role": "user", "content": TASK}]
    for number, step in enumerate(history):
        call_id = "call_" + str(number)
        messages.append({"role": "assistant", "content": None, "tool_calls": [{
            "id": call_id,
            "type": "function",
            "function": {"name": step["request"]["tool"],
                         "arguments": json.dumps(step["request"]["input"])},
        }]})
        messages.append({"role": "tool", "tool_call_id": call_id,
                         "content": json.dumps(step["result"])})
    return messages


def ask_openrouter(body):
    problem = ""
    for name in MODEL_NAMES:
        if not name.endswith(":free"):
            raise ValueError(name + " is not a free model, so I stopped.")
        try:
            data = call_api("https://openrouter.ai/api/v1/chat/completions",
                            os.environ["OPENROUTER_API_KEY"], {**body, "model": name}, tries=2)
            if data.get("choices"):
                return {**data["choices"][0]["message"], "usage": data.get("usage")}
            problem = json.dumps(data)[:200]
        except RuntimeError as error:
            problem = str(error)
            if "free-models-per-day" in problem:
                return {"content": "Today's free requests are used up. They reset at midnight UTC."}
        print("  (" + name + " failed, trying the next model)")
    return {"content": "No model answered. Last problem: " + problem}


def real_model(history):
    menu = [{"type": "function", "function": {
        "name": tool["name"],
        "description": tool["description"],
        "parameters": tool["input_schema"],
    }} for tool in tool_descriptions]
    message = ask_openrouter({"messages": build_messages(history), "tools": menu,
                              "parallel_tool_calls": False})
    tokens = message.get("usage")
    if message.get("tool_calls"):
        call = message["tool_calls"][0]["function"]  # one tool per turn keeps it simple
        return {"tool": call["name"], "input": json.loads(call["arguments"] or "{}"), "tokens": tokens}
    return {"answer": message.get("content") or "(the model sent an empty answer)", "tokens": tokens}


if __name__ == "__main__":
    print("Deals from:", "HubSpot" if os.environ.get("HUBSPOT_TOKEN") else "the made-up list")
    model = real_model if os.environ.get("OPENROUTER_API_KEY") else fake_model
    print("Model:", model.__name__)
    print("Answer:", run_agent(model))
    print("Saved drafts:", len(drafts))
    for draft in drafts:
        print("-", draft["contact"] + ":", draft["message"])
    print()
    print_log()
