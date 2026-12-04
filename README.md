# CareConnect AI v2: IT support chatbot for hospital staff

BUS118S Capstone, Group 5. A multi-agent IT help desk for a fictional hospital network ("Sunrise Health Network").
Nurses, unit clerks, doctors, front desk staff, IT analysts and patients type an IT problem in plain words.
Four agents work together to fix it, explain it from the IT guide, or open the right ticket.

**Live demo:** [https://chelseyyenmacaspac-careconnect-ai-app-0osaws.streamlit.app/](https://chelseyyenmacaspac-careconnect-ai-app-0osaws.streamlit.app/) (Streamlit Community Cloud; answers come straight from the IT guide)

> All people, IDs, devices and tickets are made up. Never type real patient or staff information.

## What changed from v1

| v1 problem | v2 fix |
|---|---|
| The API key didn't work | The bot now runs with **no key at all** (answers come straight from the IT guide). The key is read from `.env` or `.streamlit/secrets.toml`, and `python check_llm.py` says in plain words why a key fails. |
| Sorted by keywords only (77%), missed 2 of 7 outages | Sorting by meaning (embeddings) plus outage rules: 100% on 46 scenarios and 20 unseen messages, every outage caught, 0 false alarms |
| Few user scenarios | 66 tests across 6 user types plus safety cases |
| No system design or UX design | Diagram below, wireframe in the project doc, new UX in `app.py` |

## Run it (5 minutes)

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py          # the chatbot (pick a user in the sidebar)
```

Other ways to use it:

```bash
python cli.py --user S-2001         # chat in the terminal
python tests/run_tests.py           # 46 user scenarios -> tests/results_scenarios.md
python tests/run_tests.py real_talk # 20 messy, unseen messages -> tests/results_real_talk.md
python mcp_client.py                # MCP demo: list tools, search guide, check printer, list tickets
python check_llm.py                 # optional: test the AI writer (Ollama) and time its answers
```

## Sample runs

Screenshots from a real run of the app and tools (made-up demo data):

| | |
|---|---|
| 1. Maria's locked Epic account is unlocked after she says yes | ![Account unlock](docs/screenshots/01-maria-account-unlock.png) |
| 2. Jordan's guest WiFi question answered from the IT guide (RAG, with source) | ![Guest WiFi](docs/screenshots/02-jordan-guest-wifi-rag.png) |
| 3. Epic outage: urgent P1 ticket, second report grouped into it | ![Outage](docs/screenshots/03-outage-p1-two-reports-grouped.png) |
| 4. Dr. Chen's MFA moved to a new phone after a yes | ![MFA reset](docs/screenshots/04-dr-chen-mfa-reset.png) |
| 5. Priya (IT analyst) sees the open ticket queue | ![Ticket queue](docs/screenshots/05-priya-ticket-queue.png) |
| 6. `python tests/run_tests.py`: 46 of 46 scenarios pass | ![Tests](docs/screenshots/06-tests-passing.png) |
| 7. `python mcp_client.py`: MCP server lists its 7 tools and runs them | ![MCP](docs/screenshots/07-mcp-client-tools.png) |

## Demo link (Streamlit Community Cloud, free)

Live at https://chelseyyenmacaspac-careconnect-ai-app-0osaws.streamlit.app/. The app runs on Streamlit Community Cloud with no settings. Ollama can't run there, so the AI writer is off
and every answer comes straight from the IT guide, which is the fully tested mode. The repo is public, so the
free tier works as is.

1. Go to https://share.streamlit.io and click **Continue with GitHub**. Allow access.
2. Click **Create app**, then **Deploy a public app from GitHub**.
3. Fill in **Repository** `chelseyyenmacaspac/careconnect-ai`, **Branch** `main`, **Main file path** `app.py`.
4. Optional: change **App URL** to something short, like `careconnect-group5`.
5. Open **Advanced settings**, pick **Python 3.12**, and click **Save**. Leave Secrets empty.
6. Click **Deploy**. The first build takes a few minutes. The first visit then downloads the search model,
   which takes about a minute more.

A free app goes to sleep after a while with no visitors. Open the link about 10 minutes before class, and if
it shows a "wake up" button, click it and wait for it to load.

## AI writer with Ollama (free, no API key)

The agents, routing, fixes and tickets never need a language model. The AI writer only turns the matched
IT-guide section into short steps for the Knowledge Agent. It is told to use the guide text only, and an
answer with a phone number or code that isn't in the guide is thrown away. If Ollama is not running,
the model is missing, or an answer takes longer than `LLM_TIMEOUT` seconds (default 20), the chat shows the
guide's own steps instead and skips the model for 2 minutes, so a slow model never hangs the demo.
The grey trace line under each answer says which one you got, for example `ollama (4.2 s)` or `guide text`.

### Set it up in a GitHub Codespace

1. Start the Codespace with more CPU, which makes the model about twice as fast: on GitHub click
   **Code › Codespaces › … › New with options** and pick **4-core** under Machine type.
2. In the terminal:

   ```bash
   pip install -r requirements.txt
   sudo apt-get update && sudo apt-get install -y zstd       # the Ollama installer needs it
   curl -fsSL https://ollama.com/install.sh | sh             # installs Ollama
   ollama serve > /tmp/ollama.log 2>&1 &                     # Codespaces has no systemd, so start it yourself
   ollama pull qwen2.5:1.5b                                  # about 1 GB, one time
   cp .env.example .env                                      # then set LLM_PROVIDER=ollama in .env
   python check_llm.py                                       # should print OK and 3 answer times
   streamlit run app.py
   ```

3. Each time the Codespace restarts, run `ollama serve > /tmp/ollama.log 2>&1 &` again before `streamlit run app.py`.

On a laptop, install Ollama from https://ollama.com/download instead of steps 2's first three lines, then run
the same `ollama pull`, `.env` and `check_llm.py` steps.

**Which model?** `qwen2.5:1.5b` is the default because it runs on a CPU and follows "use only this text" well.
If `check_llm.py` says answers take more than about 8 seconds, try `OLLAMA_MODEL=qwen2.5:0.5b` (faster, plainer
writing). With a GPU or a fast laptop, `llama3.2:3b` writes better answers. Set `LLM_PROVIDER=none` to switch
the writer off: every answer then comes straight from the guide in under a second, and all tests still pass.

To test with the writer on, run `python tests/run_tests.py` with `LLM_PROVIDER=ollama` in `.env`. The results
show `guide_answers_written_by_ai` and the average response time. Never commit `.env`.

## Demo users

| ID | Who | Good things to try |
|---|---|---|
| S-2001 | Maria Lopez, RN, 4 West | "I can't log in to the EHR" (employee ID E55120), "Epic is down on the whole floor" |
| S-2002 | Jordan Kim, unit clerk | "The wristband printer is jammed", then "Still not working, create a ticket" |
| S-2003 | Priya Shah, IT analyst | "Show me the open tickets" |
| S-2004 | Dr. Avery Chen, remote | "I got a new phone and MFA stopped working" |
| S-2005 | Riley Nguyen, front desk | "The check-in kiosk is frozen" |
| P-1001 | Sam Rivera, patient | "I'm locked out of the patient portal" (DOB 04/12/1990, last 4 of phone 4821) |

## System design

```mermaid
flowchart LR
    U[Staff or patient<br/>Streamlit chat] --> I[Intake Agent<br/>hide private info, sort by meaning,<br/>spot outages and emergencies]
    I -->|how-to question| K[Knowledge Agent<br/>RAG: IT guide in ChromaDB]
    I -->|fixable problem| W[Workflow Agent<br/>status, logs, unlock, printer queue,<br/>asks YES before any change]
    I -->|outage, security, access, human| E[Escalation Agent<br/>right queue + priority ticket]
    W --> K
    W -->|tool failed or not verified| E
    K -->|no good match| E
    E --> F[Final check + audit log]
    K --> F
    W --> F
    F --> U
    W <--> T[(Hospital IT systems<br/>synthetic JSON)]
    M[VS Code / Copilot<br/>MCP client] <--> S[CareConnect MCP server] <--> T
```

Built with **LangGraph** (StateGraph, memory per chat, pause-for-yes approvals), **ChromaDB** with
all-MiniLM-L6-v2 embeddings, **Streamlit** UI, and an **MCP** server (`mcp_server.py`).
VS Code connects to both the GitHub MCP server and ours through `.vscode/mcp.json`.

## Folder map

```
app.py                 chat UI (persona picker, outage button, yes/no approvals, "Did this help?")
careconnect/agents.py  the 4 agents (Intake, Knowledge, Workflow, Escalation)
careconnect/graph.py   LangGraph wiring
careconnect/rag.py     IT guide -> chunks -> embeddings -> ChromaDB search
careconnect/tools.py   synthetic hospital IT systems (status, printers, logs, tickets)
careconnect/safety.py  privacy redaction, prompt-injection check, outage + emergency rules
mcp_server.py          MCP server (7 tools) ; mcp_client.py shows it working
data/it_guide/         7 IT guides (the knowledge base)
tests/                 66 test scenarios + test runner + results
```

## Rubric checklist

| # | Rubric item | Where it is |
|---|---|---|
| 1 | Problem and use case | Project doc §1–2, this README |
| 2 | Product ownership | Project doc §3 (users, KPIs, backlog, roadmap) |
| 3 | Agent architecture | `careconnect/agents.py`, `graph.py`, diagram above |
| 4 | RAG | `careconnect/rag.py`, `data/it_guide/`, every answer cites its source |
| 5 | Workflow automation (tickets, log analysis) | `do_printer`, `do_computer`, `do_network`, `do_ticket` in `agents.py`; grouped outage tickets |
| 6 | UX and wireframes | `app.py`, project doc §8 |
| 7 | Technical build + MCP | LangGraph app, `mcp_server.py`, `mcp_client.py`, `.vscode/mcp.json` |
| 8 | Testing (accuracy, speed, satisfaction) | `tests/run_tests.py`, `tests/results_*.md` |
| 9 | Presentation | Slide deck + 2-minute demo script |
| 10 | Vendor research | Project doc §11 (ServiceNow, Glean) |

## Update the existing GitHub repo

From inside your local copy of `careconnect-ai`:

```bash
git checkout -b v2
# copy everything from this folder over your repo folder (keep your .git folder)
git add -A
git status            # make sure .env is NOT listed
git commit -m "CareConnect AI v2: 4 agents, RAG, MCP, 66 tests"
git push -u origin v2  # then open a pull request on GitHub and merge it into main
```
