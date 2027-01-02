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

It runs the agent in three situations: everyone approves, the person refuses, the manager refuses. Each run gets four checks. They look at what the agent did, not at what it says it did, and never touch HubSpot.

| Model | Score |
|---|---|
| Scripted model | 12 out of 12 |
| Real model (free, through OpenRouter) | 12 out of 12 (2 January 2027) |

This is a small sample, and a model can answer differently next time. The test also misses something: in a separate run, the model wrote new versions of a message after the person had said no. Nothing was saved, because the code asks every time.

## Limits

- It reads up to 100 deals.
- Approval happens in the terminal, and the same person can play both roles.
- It has only been used with a small set of made-up data.

## Next

- Stop asking about a deal once the person says no, and add a check for it
- A weekly check that runs by itself
- A log of every step, with time and token use
