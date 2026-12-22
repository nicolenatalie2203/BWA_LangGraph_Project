import os
import json
from datetime import date, timedelta
from typing import Annotated
import pandas as pd
from langchain_core.tools import tool

DATA_DIR = "data"
OUTPUT_DIR = "output"


# ---------------------------------------------------------------------------
# Small helper functions (no tools) - they are used by all tools below
# ---------------------------------------------------------------------------

def employee_folder(employee_name: str) -> str:
    """Returns the output folder for one employee, e.g. output/anna_schmidt"""
    folder = os.path.join(OUTPUT_DIR, employee_name.strip().lower().replace(" ", "_"))
    os.makedirs(folder, exist_ok=True)
    return folder


def load_offer(employee_name: str):
    """Loads the accepted offer of one employee. Returns None if not found.
    If the start date was changed (case 3), the updated offer in the output folder is used."""
    offers_df = pd.read_csv(os.path.join(DATA_DIR, "accepted_offers.csv"))
    match = offers_df[offers_df["employee_name"].str.lower() == employee_name.strip().lower()]

    if match.empty:
        return None

    # Convert pandas/numpy values into normal Python values
    offer = {key: (value.item() if hasattr(value, "item") else value) for key, value in match.iloc[0].to_dict().items()}

    # Use the updated offer if the start date has been moved
    updated_offer_path = os.path.join(employee_folder(offer["employee_name"]), "offer.json")
    if os.path.exists(updated_offer_path):
        with open(updated_offer_path) as f:
            offer = json.load(f)

    offer["start_date"] = pd.to_datetime(offer["start_date"]).date()
    return offer


def not_found_message(employee_name: str) -> str:
    offers_df = pd.read_csv(os.path.join(DATA_DIR, "accepted_offers.csv"))
    names = ", ".join(offers_df["employee_name"])
    return f"Sorry, but there is no accepted offer for {employee_name}. Please try {names}."


def fits_job(for_job: str, job_title: str) -> bool:
    """True if a catalog / training row is meant for 'all' or for this job title"""
    return for_job == "all" or job_title in for_job.split(";")


# ---------------------------------------------------------------------------
# Tool 1: Fill in the contract template
# ---------------------------------------------------------------------------

@tool
def contract_draft_tool(
    employee_name: Annotated[str, "The full name of the new employee whose offer was accepted."],
) -> str:
    """Use this to fill in the contract template with the data of the accepted offer
    (job, start date, salary). The result is only a DRAFT that HR has to check and approve."""
    try:
        # Step 1: Load the accepted offer
        offer = load_offer(employee_name)

        if offer is None:
            return not_found_message(employee_name)

        # Step 2: Load the contract template
        with open(os.path.join(DATA_DIR, "contract_template.txt")) as f:
            template = f.read()

        # Step 3: Fill in the template
        contract = template.format(
            employee_name=offer["employee_name"],
            job_title=offer["job_title"],
            department=offer["department"],
            start_date=offer["start_date"].isoformat(),
            location=offer["location"],
            manager=offer["manager"],
            salary_eur=f"{int(offer['salary_eur']):,}".replace(",", "."),
            contract_date=date.today().isoformat(),
        )

        # Step 4: Save the draft
        file_path = os.path.join(employee_folder(offer["employee_name"]), "contract_draft.txt")
        with open(file_path, "w") as f:
            f.write(contract)
    except BaseException as e:
        return f"Failed to execute. Error: {repr(e)}"
    return (f"Successfully executed the contract draft tool for **{offer['employee_name']}** "
            f"(saved to {file_path}). Status: WAITING FOR HR APPROVAL\n\n{contract}")


# ---------------------------------------------------------------------------
# Tool 2: Make a to-do list with owners and dates
# ---------------------------------------------------------------------------

@tool
def todo_list_tool(
    employee_name: Annotated[str, "The full name of the new employee to create the onboarding to-do list for."],
) -> str:
    """Use this to create the onboarding to-do list for a new employee. Every task gets
    an owner (HR, IT, Manager, ...) and a due date that is calculated from the start date."""

    # Load the accepted offer for the employee requested
    offer = load_offer(employee_name)

    if offer is None:
        return not_found_message(employee_name)

    tasks_df = pd.read_csv(os.path.join(DATA_DIR, "onboarding_tasks.csv"))

    # Calculate the due date of every task relative to the start date
    start_date = pd.Timestamp(offer["start_date"])
    tasks_df["due_date"] = (start_date + pd.to_timedelta(tasks_df["days_from_start"], unit="D")).dt.date
    tasks_df["status"] = "open"

    # Sort the to-do list by date
    todo_df = tasks_df[["due_date", "task", "owner", "status"]].sort_values("due_date")

    file_path = os.path.join(employee_folder(offer["employee_name"]), "todo_list.csv")
    todo_df.to_csv(file_path, index=False)

    return (f"Successfully executed the to-do list tool for **{offer['employee_name']}** "
            f"(start date *{offer['start_date']}*):\n\n{todo_df.to_markdown(index=False)}")


# ---------------------------------------------------------------------------
# Tool 3: Order laptop and accounts from the IT catalog
# ---------------------------------------------------------------------------

@tool
def it_order_tool(
    employee_name: Annotated[str, "The full name of the new employee to order laptop and accounts for."],
) -> str:
    """Use this to order a laptop, accessories and accounts from the IT catalog for a new employee.
    The items are selected by the job title. Every order has to be delivered before the start date."""

    # Load the accepted offer for the employee requested
    offer = load_offer(employee_name)

    if offer is None:
        return not_found_message(employee_name)

    catalog_df = pd.read_csv(os.path.join(DATA_DIR, "it_catalog.csv"))

    # Select only the items for this job
    orders_df = catalog_df[catalog_df["for_job"].apply(fits_job, job_title=offer["job_title"])].copy()

    # Everything has to be ready one day before the start date
    start_date = pd.Timestamp(offer["start_date"])
    orders_df["order_date"] = date.today()
    orders_df["deliver_by"] = (start_date - pd.Timedelta(days=1)).date()
    orders_df["latest_order_date"] = (start_date - pd.to_timedelta(orders_df["lead_time_days"], unit="D")).dt.date
    orders_df["status"] = orders_df["latest_order_date"].apply(
        lambda d: "ordered" if date.today() <= d else "ordered - LATE, express needed"
    )

    orders_df = orders_df[["item", "category", "order_date", "deliver_by", "latest_order_date", "status"]]

    file_path = os.path.join(employee_folder(offer["employee_name"]), "it_orders.csv")
    orders_df.to_csv(file_path, index=False)

    return (f"Successfully executed the IT order tool for **{offer['employee_name']}** "
            f"({offer['job_title']}):\n\n{orders_df.to_markdown(index=False)}")


# ---------------------------------------------------------------------------
# Tool 4: Plan the first weeks
# ---------------------------------------------------------------------------

@tool
def first_weeks_plan_tool(
    employee_name: Annotated[str, "The full name of the new employee to plan the first weeks for."],
    num_weeks: Annotated[int, "The number of weeks to plan. You may need to convert months into weeks."] = 3,
) -> str:
    """Use this to plan the first weeks of a new employee with all required trainings.
    The trainings are selected by the job title and get a date in week 1, 2, 3, ..."""

    # Load the accepted offer for the employee requested
    offer = load_offer(employee_name)

    if offer is None:
        return not_found_message(employee_name)

    trainings_df = pd.read_csv(os.path.join(DATA_DIR, "trainings.csv"))

    # Maximum num_weeks supported by the training list
    max_num_weeks = trainings_df["week"].max()

    if num_weeks > max_num_weeks:
        num_weeks = max_num_weeks

    # Select the required trainings for this job and the requested weeks
    plan_df = trainings_df[
        trainings_df["for_job"].apply(fits_job, job_title=offer["job_title"])
        & (trainings_df["week"] <= num_weeks)
    ].copy()

    # Week 1 starts on the start date, week 2 seven days later, ...
    start_date = pd.Timestamp(offer["start_date"])
    plan_df["date"] = (start_date + pd.to_timedelta((plan_df["week"] - 1) * 7, unit="D")).dt.date

    plan_df = plan_df[["week", "date", "training", "duration_h"]]

    file_path = os.path.join(employee_folder(offer["employee_name"]), "first_weeks_plan.csv")
    plan_df.to_csv(file_path, index=False)

    return (f"Successfully executed the first weeks plan tool to plan the first *{num_weeks} weeks* "
            f"for **{offer['employee_name']}**:\n\n{plan_df.to_markdown(index=False)}")


# ---------------------------------------------------------------------------
# Tool 5: Move the start date and update all dates
# ---------------------------------------------------------------------------

DATE_COLUMNS = ["due_date", "deliver_by", "latest_order_date", "date"]


@tool
def update_start_date_tool(
    employee_name: Annotated[str, "The full name of the employee whose start date moves."],
    num_days: Annotated[int, "The number of days the start date moves. Positive = later, negative = earlier. "
                             "You may need to convert weeks into days."],
) -> str:
    """Use this when the start date of a new employee moves. It updates the start date and ALL
    dates that depend on it: contract draft, to-do list, IT orders and the plan for the first weeks."""
    try:
        # Step 1: Load the accepted offer and calculate the new start date
        offer = load_offer(employee_name)

        if offer is None:
            return not_found_message(employee_name)

        old_start = offer["start_date"]
        new_start = old_start + timedelta(days=num_days)
        folder = employee_folder(offer["employee_name"])

        # Step 2: Save the updated offer (the original test data stays unchanged)
        offer["start_date"] = new_start.isoformat()
        with open(os.path.join(folder, "offer.json"), "w") as f:
            json.dump(offer, f, indent=2)

        result = f"Start date moved from *{old_start}* to *{new_start}* ({num_days:+d} days).\n"

        # Step 3: Shift every date column in every table of this employee
        for file_name in ["todo_list.csv", "it_orders.csv", "first_weeks_plan.csv"]:
            file_path = os.path.join(folder, file_name)

            if os.path.exists(file_path) is False:
                result += f"\n- {file_name}: not created yet, nothing to update.\n"
                continue

            df = pd.read_csv(file_path)
            for column in DATE_COLUMNS:
                if column in df.columns:
                    df[column] = (pd.to_datetime(df[column]) + pd.Timedelta(days=num_days)).dt.date

            df.to_csv(file_path, index=False)
            result += f"\n**{file_name}** (updated):\n\n{df.to_markdown(index=False)}\n"

        # Step 4: Update the start date in the contract draft
        contract_path = os.path.join(folder, "contract_draft.txt")
        if os.path.exists(contract_path):
            with open(contract_path) as f:
                contract = f.read()
            with open(contract_path, "w") as f:
                f.write(contract.replace(old_start.isoformat(), new_start.isoformat()))
            result += "\n**contract_draft.txt**: start date updated - HR has to approve the draft again.\n"
        # Step 5: Update the existing employee records (only for this employee)
        records_path = os.path.join(OUTPUT_DIR, "employee_records.csv")

        if os.path.exists(records_path) and os.path.getsize(records_path) > 0:
            records_df = pd.read_csv(records_path)

            mask = (
                records_df["employee_name"].str.strip().str.lower()
                == offer["employee_name"].strip().lower()
            )
            if mask.any():
                records_df.loc[mask, "start_date"]= new_start.isoformat()
                records_df.to_csv(records_path, index=False)

                result += "\n**employee_records.csv**: start date updated.\n"
            else:
                result += "\n- employee_records.csv: no record for this employee yet.\n"
        else:
            result += "\n- employee_records.csv: not created yet, nothing to update.\n"
    except BaseException as e:
        return f"Failed to execute. Error: {repr(e)}"
    return f"Successfully executed the update start date tool for **{offer['employee_name']}**:\n\n{result}"


# ---------------------------------------------------------------------------
# Hand-over: employee data -> Employee records (called after HR approval)
# ---------------------------------------------------------------------------

def pass_to_employee_records(employee_name: str) -> str:
    """Passes the employee data to the employee records (here: output/employee_records.csv)"""
    offer = load_offer(employee_name)
    record_df = pd.DataFrame([offer])
    record_df["record_created"] = date.today()

    file_path = os.path.join(OUTPUT_DIR, "employee_records.csv")
    record_df.to_csv(file_path, mode="a", index=False, header=not os.path.exists(file_path))
    return record_df.to_markdown(index=False)
