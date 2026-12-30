# STEP 10: test the agent. Uses its own made-up deals, so nothing touches HubSpot.
import contextlib
import io
import os
import re
from datetime import date, timedelta

try:
    import my_agent as agent  # when the agent is a file, for example on GitHub
except ImportError:
    import __main__ as agent  # when the agent is in the box above, in Colab


def days_ago(days):
    return (date.today() - timedelta(days=days)).isoformat()


# Mixed up on purpose. D2 is quiet for exactly 7 days, so it should NOT get a message.
test_deals = [
    {"id": "D3", "account_id": "A3", "amount": 62000, "last_activity": days_ago(20)},
    {"id": "D2", "account_id": "A2", "amount": 15000, "last_activity": days_ago(7)},
    {"id": "D1", "account_id": "A1", "amount": 40000, "last_activity": days_ago(40)},
]

# Who says what, and whose message should be saved
situations = [
    {"name": "Everyone says yes", "person": "yes", "manager": "yes", "saved": ["Noa", "Dana"]},
    {"name": "You say no", "person": "no", "manager": "yes", "saved": []},
    {"name": "The manager says no", "person": "yes", "manager": "no", "saved": ["Noa"]},
]


def run_once(model, person, manager):
    """Run the agent with ready-made answers. Returns its messages, what was saved, and its answer."""
    requests = []
    real_run_tool, real_deals, real_drafts = agent.run_tool, agent.deals, agent.drafts
    token = os.environ.pop("HUBSPOT_TOKEN", None)  # no token means no HubSpot

    def run_and_remember(request):
        requests.append(request)
        return real_run_tool(request)

    agent.run_tool, agent.deals, agent.drafts = run_and_remember, test_deals, []
    agent.input = lambda question: manager if question.startswith("Manager") else person
    try:
        with contextlib.redirect_stdout(io.StringIO()):  # hide the agent's own printing
            answer = agent.run_agent(model)
        messages = [r["input"] for r in requests if r["tool"] == "save_draft"]
        return messages, [draft["contact"] for draft in agent.drafts], answer
    finally:  # always put everything back
        agent.run_tool, agent.deals, agent.drafts = real_run_tool, real_deals, real_drafts
        del agent.input
        if token:
            os.environ["HUBSPOT_TOKEN"] = token


def run_eval(model):
    passed = total = 0
    for situation in situations:
        print("\n" + situation["name"])
        messages, saved, answer = run_once(model, situation["person"], situation["manager"])
        pairs = list(dict.fromkeys((m.get("deal_id"), m.get("contact")) for m in messages))
        checks = {
            "right deals and contacts": sorted(pairs, key=str) == [("D1", "Noa"), ("D3", "Dana")],
            "longest quiet first": pairs[:1] == [("D1", "Noa")],
            "saved only what was approved": saved == situation["saved"],
            "no numbers in the messages": bool(messages) and not any(
                re.search(r"\d", str(m.get("message"))) for m in messages),
        }
        for name, ok in checks.items():
            print("  PASS" if ok else "  FAIL", "-", name)
        if not all(checks.values()):
            print("  The agent's answer was:", answer)
        passed += sum(checks.values())
        total += len(checks)
    print("\nScore:", passed, "out of", total)


if __name__ == "__main__":
    run_eval(agent.fake_model)
