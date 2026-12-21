# Onboarding Agent (Team 3)

LangGraph agent based on the DataCamp course: makes sure new staff have everything on their first day.

## Graph

```
START -> llm -> tools -> hr_approval -> END
```

- **llm**: the local `llama3.2:3b` model via Ollama in Docker (see [Docker](#docker)) decides which tools to call.
- **tools**: runs the 5 tools one after another (sequential on purpose - parallel tool calls can read a file while another tool is still writing it)
  - `contract_draft_tool` – fills in the contract template
  - `todo_list_tool` – to-do list with owners and dates
  - `it_order_tool` – orders laptop and accounts from the IT catalog
  - `first_weeks_plan_tool` – plan for the first weeks with required trainings
  - `update_start_date_tool` – moves the start date and updates all dates
- **hr_approval**: a person decides. Contract → graph stops (`interrupt`) until HR approves, then the employee data is passed to the employee records. To-do lists run on their own with random spot checks.

## Files

| File | Content |
|---|---|
| `tools.py` | All tools |
| `agent.py` | State, LLM, nodes, edges, compiled graph |
| `helpers.py` | `pretty_print_messages()` (replaces `course_helper_functions`) |
| `main.py` | Runs the 3 test cases |
| `dockerfile` | App image (Python 3.12 + requirements) |
| `docker-compose.yml` | Ollama (local model) + app, works on all platforms (GPU block commented out for NVIDIA hosts) |
| `.env.example` | Template for `.env` (selects the local model) |
| `data/` | Test data: accepted offers, contract template, IT catalog, trainings, onboarding tasks |
| `output/` | Generated contracts, to-do lists, orders, plans (created when running) |

## Docker (local model, default)

The default setup runs a local model in Docker: an Ollama container serves `llama3.2:3b`
with an OpenAI-compatible API, and the agent app talks to it. No API key needed.

```bash
docker compose run --rm app
```

Works on all platforms. On a Mac the model runs on CPU (Docker Desktop on Mac cannot
pass the GPU to containers); on Linux/Windows with NVIDIA you can enable the GPU by
uncommenting the `deploy:` block in `docker-compose.yml`.

- The first run downloads the Ollama image (~2.5 GB) and the model (~2 GB), then it is cached.
- The model is stored in the `ollama_models` Docker volume and survives restarts.
- `data/` is mounted read/write and `output/` is mounted too, so contracts, to-do lists
  and orders appear in the project's `output/` folder on the host.
- `main.py` asks for the HR decision in the console, so run it attached (`docker compose run app`),
  not with `-d`.
- Stop everything: `docker compose down` (add `-v` to also delete the downloaded model).

Switch the model: copy `.env.example` to `.env` and set `LLM_MODEL` there (must support
tool calling), e.g. `qwen2.5:7b`. Without a `.env` the default `llama3.2:3b` is used.

## Run on the host (optional)

If you prefer `python main.py` directly on the host (e.g. with a natively installed Ollama,
which uses the Mac GPU instead of CPU):

```bash
pip install -r requirements.txt
docker compose up -d ollama   # or: brew install ollama && ollama serve
python main.py
```

The app connects to `http://localhost:11434/v1` with `llama3.2:3b` - no API key needed.

In case 1 and case 2 the program waits for the HR decision in the console: type `yes` (or `no` + comment).
Both cases run the complete onboarding (contract, to-do list, IT orders, first-weeks plan), so after the
run both employees have all files in `output/`.

`python agent.py` prints the graph as a Mermaid diagram (paste into https://mermaid.live).
