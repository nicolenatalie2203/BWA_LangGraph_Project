# Onboarding Agent (Team 3)

LangGraph agent based on the DataCamp course: makes sure new staff have everything on their first day.

## Graph

```
START -> llm -> tools -> hr_approval -> END
```

- **llm**: gpt-4o-mini decides which tools to call
- **tools**: ToolNode with 5 tools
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
| `data/` | Test data: accepted offers, contract template, IT catalog, trainings, onboarding tasks |
| `output/` | Generated contracts, to-do lists, orders, plans (created when running) |

## Run

```bash
pip install -r requirements.txt
export OPENAI_API_KEY="sk-..."   # Windows: set OPENAI_API_KEY=sk-...
python main.py
```

In case 1 the program waits for the HR decision in the console: type `yes` (or `no` + comment).

`python agent.py` prints the graph as a Mermaid diagram (paste into https://mermaid.live).
