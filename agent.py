import os
import random
from typing import Annotated
from typing_extensions import TypedDict
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import interrupt
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_openai import ChatOpenAI
from datetime import timedelta
from tools import load_offer

from tools import (
    contract_draft_tool,
    todo_list_tool,
    it_order_tool,
    first_weeks_plan_tool,
    update_start_date_tool,
    pass_to_employee_records,
)

# Create the state to capture the messages
class State(TypedDict):
    messages: Annotated[list, add_messages]

# Create the graph state
graph_builder = StateGraph(State)

# Add the five onboarding tools to the list
tools = [contract_draft_tool, todo_list_tool, it_order_tool, first_weeks_plan_tool, update_start_date_tool]

# Define the LLM: a local model in Docker (Ollama, OpenAI-compatible API).
llm = ChatOpenAI(
    model=os.getenv("LLM_MODEL", "llama3.2:3b"),
    base_url=os.getenv("LLM_BASE_URL", "http://localhost:11434/v1"),
    api_key="ollama",  # Ollama ignores the key, but the OpenAI client requires one
)

# Tell the LLM which tools it can call
llm_with_tools = llm.bind_tools(tools)

# Look up tools by name once instead of rebuilding the map on every call
tool_map = {t.name: t for t in tools}

# Invoke llm_with_tools in the llm_node() function
def llm_node(state: State):
    return {"messages": [llm_with_tools.invoke(state["messages"])]}


# Run the requested tools ONE AFTER ANOTHER. The prebuilt ToolNode runs tool calls
# in parallel, which can read a file (e.g. update_start_date_tool) while another
# tool is still writing it -> EmptyDataError / inconsistent files.

def tool_node(state: State):
    outputs = []
    tool_calls = state["messages"][-1].tool_calls
    approved_calls = []

    # Check whether any tool requires prior HR approval
    for tc in tool_calls:

        if tc["name"] == "update_start_date_tool":
            employee_name = tc["args"]["employee_name"]
            # Validate and convert num_days
            try:
                num_days = int(str(tc["args"]["num_days"]))
                tc["args"]["num_days"] = num_days

            except (ValueError, TypeError, KeyError):
                outputs.append(ToolMessage(
                    content="Invalid num_days. Expected an integer.",
                    name=tc["name"],
                    tool_call_id=tc["id"]
                ))
                continue

            # Skip unnecessary start date changes
            if num_days == 0:
                outputs.append(ToolMessage(
                    content="No start date change requested. Skipping update.",
                    name=tc["name"],
                    tool_call_id=tc["id"]
                ))
                continue

            offer = load_offer(employee_name)

            if offer is None:
                outputs.append(ToolMessage(
                    content=f"No accepted offer found for {employee_name}.",
                    name=tc["name"],
                    tool_call_id=tc["id"]
                ))
                continue

            old_start = offer["start_date"]
            new_start = old_start + timedelta(days=num_days)

            # Pause the graph and wait for HR approval
            decision = interrupt({
                "question": (
                    f"HR: Approve the start date change for "
                    f"{employee_name}? (yes/no)"
                ),
                "old_start_date": old_start.isoformat(),
                "new_start_date": new_start.isoformat(),
                "num_days": num_days
            })

            if str(decision).strip().lower() not in [
                "yes", "y", "ja", "j"
            ]:
                outputs.append(ToolMessage(
                    content=(
                        f"HR rejected the start date change for "
                        f"{employee_name}. No dates were changed."
                    ),
                    name=tc["name"],
                    tool_call_id=tc["id"]
                ))
                continue

        approved_calls.append(tc)

    # Execute tools only after all approval decisions
    for tc in approved_calls:
        try:
            result = tool_map[tc["name"]].invoke(tc["args"])

            outputs.append(ToolMessage(
                content=str(result),
                name=tc["name"],
                tool_call_id=tc["id"]
            ))

        except Exception as e:
            outputs.append(ToolMessage(
                content=f"Failed to execute. Error: {repr(e)}",
                name=tc["name"],
                tool_call_id=tc["id"]
            ))

    return {"messages": outputs}



# Share of to-do lists that a person checks by hand ("runs on its own, with spot checks")
SPOT_CHECK_RATE = 0.3

# A person decides: HR checks the contract, the to-do list runs on its own with spot checks
def hr_approval_node(state: State):
    # Only look at the tool results of the latest user request
    last_human = max(i for i, m in enumerate(state["messages"]) if isinstance(m, HumanMessage))
    new_messages = state["messages"][last_human:]

    tool_calls = {tc["id"]: tc for m in new_messages if isinstance(m, AIMessage) for tc in m.tool_calls}
    tool_results = [m for m in new_messages if isinstance(m, ToolMessage)]

    contract_results = [m for m in tool_results
                        if m.name == "contract_draft_tool" and m.content.startswith("Successfully")]

    # Case 1: a contract was drafted -> stop the graph and wait for HR
    if contract_results:
        employee_name = tool_calls[contract_results[0].tool_call_id]["args"]["employee_name"]

        decision = interrupt({
            "question": f"HR: Please check the contract draft for {employee_name}. Approve? (yes/no)",
            "contract": contract_results[0].content,
        })

        if str(decision).strip().lower() in ["yes", "y", "ja", "j"]:
            record = pass_to_employee_records(employee_name)
            return {"messages": [AIMessage(
                content=f"HR approved the contract for {employee_name}. It is now ready to be signed.\n\n"
                        f"Employee data passed to Employee records:\n\n{record}"
            )]}
        return {"messages": [AIMessage(
            content=f"HR did NOT approve the contract for {employee_name}. The contract stays a draft. "
                    f"HR comment: {decision}"
        )]}

    # No tool was called -> nothing to check
    if not tool_results:
        return {"messages": []}

    # Case 2 + 3: to-do list, IT orders and plans run on their own - with random spot checks
    if random.random() < SPOT_CHECK_RATE:
        return {"messages": [AIMessage(content="Spot check: this result was selected for a manual check by HR.")]}
    return {"messages": [AIMessage(content="No spot check needed - the onboarding runs on its own.")]}


graph_builder.add_node("llm", llm_node)

# Create the tool node that runs the requested tools one after another
graph_builder.add_node("tools", tool_node)

# Create a node where a person decides
graph_builder.add_node("hr_approval", hr_approval_node)

# Create edges to represent the linear workflow
graph_builder.add_edge(START, "llm")
graph_builder.add_edge("llm", "tools")
graph_builder.add_edge("tools", "hr_approval")
graph_builder.add_edge("hr_approval", END)

# Compile the graph - the checkpointer is needed so that the graph can wait for HR approval
graph = graph_builder.compile(checkpointer=MemorySaver())


if __name__ == "__main__":
    # Prints the graph as a Mermaid diagram (paste it into https://mermaid.live)
    print(graph.get_graph().draw_mermaid())
