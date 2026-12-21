import os
import shutil
from datetime import date
from langgraph.types import Command

from agent import graph
from helpers import pretty_print_messages

# Start every demo with an empty output folder
shutil.rmtree("output", ignore_errors=True)
os.makedirs("output", exist_ok=True)

SYSTEM_PROMPT = (
    f"You are an onboarding agent in the HR department. Today is {date.today()}. "
    "Use your tools to make sure new staff have everything on their first day. "
    "If several tools are needed, call all of them at once."
)


def run(user_request: str, thread_id: str):
    # Every case gets its own thread, so the graph can remember it while it waits for HR
    config = {"configurable": {"thread_id": thread_id}}

    for chunk in graph.stream(
        {"messages": [{"role": "system", "content": SYSTEM_PROMPT},
                      {"role": "user", "content": user_request}]},
        config,
    ):
        pretty_print_messages(chunk)

    # If the graph waits for a person (HR approval), ask in the console and continue
    while graph.get_state(config).next:
        decision = input("\nHR decision (yes / no + comment): ")
        for chunk in graph.stream(Command(resume=decision), config):
            pretty_print_messages(chunk)


print("\n\n#################### CASE 1: Offer accepted -> full onboarding for Anna ####################")
run("Anna Schmidt has accepted her offer. Please run her complete onboarding: draft her contract, "
    "create her onboarding to-do list, order her laptop and accounts and plan her first weeks. "
    "Her start date is already correct - do not change any dates.", thread_id="case-1")

print("\n\n#################### CASE 2: Offer accepted -> full onboarding for Max ####################")
run("Max Mueller has accepted his offer. Please run his complete onboarding: draft his contract, "
    "create his onboarding to-do list, order his laptop and accounts and plan his first weeks. "
    "His start date is already correct - do not change any dates.", thread_id="case-2")

print("\n\n#################### CASE 3: Start date moves by two weeks ####################")
run("The start date of Max Mueller moves by two weeks. Please update all dates.", thread_id="case-3")
