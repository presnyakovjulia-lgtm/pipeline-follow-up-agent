# Pipeline follow-up agent

A small AI agent that finds sales deals that have gone quiet in HubSpot, writes a follow-up message for each contact, and saves it as a note on the deal, but only after a person approves it.

This is a personal learning project. The agent loop is written from scratch in Python, with no agent framework. All companies, people and deals are made up.

## What it does

1. Reads open deals from HubSpot.
2. Finds deals with no activity for more than 7 days, longest first.
3. Looks up the contact for each deal.
4. Writes a short follow-up message.
5. Asks a person to approve it, reject it, or say what to change.
6. For deals over $50,000 (an example limit), also asks a manager.
7. Saves approved messages as notes in HubSpot. It never sends email.

## How it works

```
Person  <->  Agent loop  <->  AI model (through OpenRouter)
                 |
          tools: list_deals, get_account, save_draft
                 |
              HubSpot
```

The model only asks for a tool. The code decides whether to run it, gives the result back, and repeats until the model has an answer.

## Design choices

- **Rules live in code, not in the prompt.** The date math, the sorting, both approvals and the $50,000 limit can't be skipped by the model.
- **The deal amount comes from HubSpot, never from the model.** If it's missing, the manager is asked.
- **Notes are only tried once,** so an unclear error can't create the same note twice.
- **Free models only.** The code refuses a model whose name doesn't end in `:free`, and tries another one if the first is busy.
- **A scripted model** (`fake_model`) runs the whole flow with no keys and no cost.

## Run it

You need Python 3 and nothing else. With no keys, it uses made-up deals and the scripted model:

```
python my_agent.py
```

For the real services, set these environment variables. Never put keys in the code.

| Variable | What it is |
|---|---|
| `OPENROUTER_API_KEY` | OpenRouter key, for the AI model |
| `HUBSPOT_TOKEN` | HubSpot service key that can read deals, companies and contacts, and write notes |

In HubSpot, deals also need a custom date property called `last_activity`.

## Test it

```
python eval_agent.py
```

It runs the agent in three situations: everyone approves, the person refuses, the manager refuses. Each run gets five checks. They look at what the agent did, not at what it says it did, and never touch HubSpot.

| Model | Score |
|---|---|
| Scripted model | 15 out of 15 |
| Stubborn scripted model | 15 out of 15 |
| Real model (free, through OpenRouter) | 12 out of 12 (2 January 2027, before the fifth check was added) |

This is a small sample, and a model can answer differently next time.

## A mistake the test missed

On 2 January 2027 the real model scored 12 out of 12. In another run that day, the person said no to all three messages, and the model wrote two more versions for the first contact. Nothing was saved, because the code asked every time, but it should have stopped at the first no.

The refusal said "do not try this message again", which leaves room for a new message about the same deal. That is the likely reason, not a proven one.

What changed:

- The code remembers each deal that got a no and refuses it for the rest of the run, without asking again.
- The refusal now talks about the deal, not the message.
- The test has a fifth check, "asked only once about each deal", and a stubborn scripted model that repeats the mistake. It fails that check on the old code and passes on the new code.

## The log

After a run, `print_log()` shows one line per step: what happened, how long it took, and how many tokens the model read and wrote. The model gets the whole history on every turn, so the tokens it reads grow as the run gets longer.

## The weekly check

`weekly_check.py` runs by itself every Sunday through GitHub Actions. If deals have been quiet for more than 7 days, it opens an issue, or adds a comment if last week's issue is still open. It only reads from HubSpot and uses no AI model, because counting days doesn't need one.

It needs `HUBSPOT_TOKEN` as a repository secret. The issues are as public as the repository, so use made-up data only.

## Limits

- It reads up to 100 deals.
- Approval happens in the terminal, and the same person can play both roles.
- It has only been used with a small set of made-up data.

## Next

- Score the real model again with the fifth check
- Use the log to decide if old steps should be summarized
