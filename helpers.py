# Replaces course_helper_functions.pretty_print_messages from the DataCamp course

def pretty_print_messages(chunk):
    for node_name, update in chunk.items():
        # The graph stopped and waits for a person (HR approval)
        if node_name == "__interrupt__":
            print("\n========== WAITING FOR HUMAN ==========")
            for item in update:
                print(item.value["question"])
            continue

        print(f"\n========== Update from node: {node_name} ==========")
        if update is None:
            continue
        for message in update["messages"]:
            message.pretty_print()
