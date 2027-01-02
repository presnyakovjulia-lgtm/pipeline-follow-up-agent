# STEP 12: the weekly check. Finds quiet deals and writes a report. It only reads, and uses no AI model.
import os
import sys

import my_agent as agent

REPORT = "report.md"


def make_report(deals):
    """Returns the text for the report, or None when no deal needs a follow-up."""
    quiet = [deal for deal in deals if deal["needs_follow_up"]]
    if not quiet:
        return None
    lines = ["These deals have been quiet for more than 7 days, longest first:", ""]
    for deal in quiet:
        lines.append("- **" + deal["id"] + "**: " + str(deal["days_quiet"]) + " days")
    lines += ["", "Nothing was saved or sent. Run the agent to write the follow-ups and approve them."]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    if not os.environ.get("HUBSPOT_TOKEN"):
        sys.exit("HUBSPOT_TOKEN is missing, so I can't read the deals.")
    report = make_report(agent.list_deals())
    if report:
        with open(REPORT, "w") as file:
            file.write(report)
    print(report or "No quiet deals this week.")
