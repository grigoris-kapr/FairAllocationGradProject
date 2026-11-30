from RestrictedAdditive import RestrictedAdditiveInstance, RAItemGenerators, RAGeneratorsFromUserInput, TraversalAllocation
from hyperdb.draw import HypergraphViewer
import random
from pathlib import Path
from datetime import datetime
import json
from typing import Dict, List
import MMS
import pandas as pd

# Helper to print warnings in yellow
def yellow(message:str):
    "\033[93m" + message + "\033[0m"

def user_input_num_instances():
    num_instances = int(input("Enter the number of instances to generate: "))
    # validate num_instances
    if isinstance(num_instances, int) == False or num_instances <= 0:
        raise ValueError("Number of instances must be a positive integer.")

    return num_instances

def user_input_instance_template():
    """
    Walk the user through selecting number of agents, type of item generator and value generator, and seed
    """

    instance_template = {}

    instance_template["num_agents"] = int(input("Enter the number of agents: "))
    # validate num_agents
    if isinstance(instance_template["num_agents"], int) == False or instance_template["num_agents"] <= 0:
        raise ValueError("Number of agents must be a positive integer.")
    elif instance_template["num_agents"] >= 10:
        print(yellow("Warning: Doing allocation for instances with 10 or more agents may take a long time."))

    instance_template["seed"] = input("Enter a seed for random number generation (or leave blank for system-selected seed): ")
    # validate seed
    if instance_template["seed"] != "":
        try:
            instance_template["seed"] = int(instance_template["seed"])
        except ValueError:
            raise ValueError("Seed must be an integer.")
    else:
        instance_template["seed"] = random.randint(0, 2**32 - 1) # system-selected seed
        print(f"Using system-selected seed: {instance_template['seed']}")

    # To support multiple generators in the same experiment, generator info is stored as:
    # instance_template["generators"] = [
    #   {
    #       "generator_num": int
    #       "generator_type": one of the valid types
    #       "agents_involved": list of agent IDs
    #       additional generator-specific parameters as needed
    #   },
    #   ...
    # ]
    instance_template["generators"] = []
    user_selected_exit = False
    generator_num = 0
    while user_selected_exit == False:
        generator_template = {}
        generator_template["generator_num"] = generator_num

        user_selection = input(f"Select an item/edge generator type: \
                                \n[1] Random Edge (generateRandomItems): {RAItemGenerators.generateRandomItems.__doc__} \
                                \n[2] Defined Order Edge (generateItemsOfDefinedOrder): {RAItemGenerators.generateItemsOfDefinedOrder.__doc__} \
                                \n[3] Items 1 Order, N Value Ranges (generateItemValues_1_order_N_ranges): {RAItemGenerators.generateItemValues_1_order_N_ranges.__doc__} \
                                \n[4] Items N Orders, 1 Value Range (generateItemValues_N_orders_1_range): {RAItemGenerators.generateItemValues_N_orders_1_range.__doc__} \
                                \n[0] Exit generator selection\n")

        if user_selection == "0":
            user_selected_exit = True
            break
        elif user_selection == "1":
            generator_template.update(RAGeneratorsFromUserInput.user_input_generateRandomItems())
            if generator_template["num_items"] * generator_template["p"] * len(generator_template["agents_involved"]) > 1000:
                print(yellow("Warning: These paraameters may cause allocation and MMS computation to take a long time."))

        elif user_selection == "2":
            generator_template.update(RAGeneratorsFromUserInput.user_input_generateItemsOfDefinedOrder())
            if sum(generator_template["orders"]) * len(generator_template["agents_involved"]) > 1000:
                print(yellow("Warning: These parameters may cause allocation and MMS computation to take a long time."))

        elif user_selection == "3":
            generator_template.update(RAGeneratorsFromUserInput.user_input_generateItemValues_1_order_N_ranges())
            # no warning implemented yet

        elif user_selection == "4":
            generator_template.update(RAGeneratorsFromUserInput.user_input_generateItemValues_N_orders_1_range())
            # no warning implemented yet

        else:
            print(yellow("Invalid selection. Please select a valid generator type. (int 0-4)"))
            continue

        # validate that all agent IDs are within the range of the number of agents in the instance
        if max(generator_template["agents_involved"]) > instance_template["num_agents"]:
            print(yellow("Generator specified agent IDs that exceed the number of agents in the instance."))
            continue

        # if user selected an edge generator, pick the range of values
        if user_selection in ["1", "2"]:
            value_ranges_input = input("Enter the value range for the items, in the format start-end (e.g. 1-10 for values [1,...,10]): ")
            try:
                start, end = map(int, value_ranges_input.split("-"))
                if start > end:
                    print(yellow("Start of range must be less than or equal to end of range."))
                    continue
                generator_template["value_range"] = (start, end)
            except ValueError:
                print(yellow("Invalid value range format. Please enter in the format start-end (e.g. 1-10)."))
                continue

        instance_template["generators"].append(generator_template)
        generator_num += 1

    return instance_template

def generate_instance(instance_template:Dict[str]):

    ra_instance = RestrictedAdditiveInstance()
    for agentID in range(instance_template["num_agents"]):
        ra_instance.add_agent(agentID+1)

    for generator in instance_template["generators"]:
        assert isinstance(generator, dict), "Generator must be a dictionary."
        if generator["generator_type"] == "generateRandomItems":
            items = []
            edges = RAItemGenerators.generateRandomItems(generator["agents_involved"], generator["num_items"], generator["p"])
            start, end = generator["value_range"]
            for edge in edges:
                value = random.randint(start, end)
                items.append((edge, value))
        elif generator["generator_type"] == "generateItemsOfDefinedOrder":
            items = []
            edges = RAItemGenerators.generateItemsOfDefinedOrder(generator["agents_involved"], generator["orders"])
            start, end = generator["value_range"]
            for edge in edges:
                value = random.randint(start, end)
                items.append((edge, value))
        elif generator["generator_type"] == "generateItemValues_1_order_N_ranges":
            items = RAItemGenerators.generateItemValues_1_order_N_ranges(generator["agents_involved"], generator["value_ranges"], generator.get("order", 3), seed=generator.get("seed", None))
        elif generator["generator_type"] == "generateItemValues_N_orders_1_range":
            items = RAItemGenerators.generateItemValues_N_orders_1_range(generator["agents_involved"], generator["value_range"], generator.get("orders", (3,)), seed=generator.get("seed", None))
        else:
            raise ValueError(f"Unknown generator type: {generator['generator_type']}")

        for item in items:
            ra_instance.add_item(item[0], item[1])
            # print(f"Added item: {item}")

    ra_instance.mark_completed()

    return ra_instance

def user_input_allocation_selection():
    algorithm_selection = int(input("Choose one of the following allocation algorithms:\
                                \n[1] Random Pick Traversal Allocation\n"))

    assert isinstance(algorithm_selection, int) and algorithm_selection in [1,], "Please select an integer for algorithm selection."
    if algorithm_selection == 1:
        user_selected = "Random Pick"

    seed = input("Enter a seed for the allocation algorithm (or leave blank for system-selected seed):")
    if seed != "":
        try:
            seed = int(seed)
        except ValueError:
            raise ValueError("Seed must be an integer.")
    else:
        seed = random.randint(0, 2**32 - 1) # system-selected seed
        print(f"Using system-selected seed: {seed}")
    

    return user_selected, seed


if __name__ == "__main__":
    num_instances = user_input_num_instances()
    instance_template = user_input_instance_template()
    algorithm_selection, allocation_seed = user_input_allocation_selection()

    run_dir = Path("experiments") / datetime.now().strftime("run_%Y%m%d_%H%M%S")
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "instances").mkdir(parents=True, exist_ok=True)

    # Save all user input to a file for later reference
    with open(run_dir / "instance_template.json", "w") as f:
        experiment_info = {}
        experiment_info["num_instances"] = num_instances
        experiment_info.update(instance_template)
        json.dump(experiment_info, f, indent=4)

    instance_allocation_stats = {
        "instance_seed": [],
        "allocation_algorithm": [],
        "allocation_seed": [],
        "num_agents": [],
        "num_items": [],
        "num_proportional_share": [],
        "num_MMS": [],
        "fraction_met_proportional_share": [],
        "fraction_met_MMS": []
    }

    for i in range(num_instances):
        print(f"Generating instance {i+1} of {num_instances}...")

        # Set seed instance-wide for reproducibility
        random.seed(instance_template["seed"] + i)
        instance = generate_instance(instance_template)

        # Save because allocation messes with the internal data.
        instance_data = instance.save(ret_dict=True)

        # seed for allocation
        current_allocation_seed = allocation_seed + i
        if algorithm_selection == "Random Pick":
            allocation, agent_values = TraversalAllocation.random_pick_traversal_allocation(instance, current_allocation_seed)
        else:
            raise ValueError("Error in allocation selection. Please check implementations.")
        print(f"\t\tEvaluating instance {i+1}...")

        instance = RestrictedAdditiveInstance.load(load_data=instance_data)
        allocation_stats = TraversalAllocation.allocation_stats(allocation, agent_values, instance)

        instance_allocation_stats["instance_seed"].append(instance_template["seed"] + i)
        instance_allocation_stats["allocation_algorithm"].append(algorithm_selection)
        instance_allocation_stats["allocation_seed"].append(current_allocation_seed)
        instance_allocation_stats["num_agents"].append(instance_template["num_agents"])
        instance_allocation_stats["num_items"].append(instance.num_items)
        instance_allocation_stats["num_proportional_share"].append(allocation_stats["num_proportional_share"])
        instance_allocation_stats["num_MMS"].append(allocation_stats["num_MMS"])
        instance_allocation_stats["fraction_met_proportional_share"].append(allocation_stats["fraction_met_proportional_share"])
        instance_allocation_stats["fraction_met_MMS"].append(allocation_stats["fraction_met_MMS"])

        print(f"\t\tInstance {i+1} analysis done.")

        filename = run_dir / "instances" / f"instance_{i+1}.json"
        instance.save(save_dir=filename)
        print(f"\t\tSaved instance {i+1} to {filename}.") 

        if num_instances == 1:
            viewer = HypergraphViewer(instance.graph)
            viewer.start_server(open_browser=False)
            input("Press Enter to stop the server...")
            viewer.stop_server()

    df = pd.DataFrame(instance_allocation_stats)
    df.to_csv(str(run_dir / "allocation stats.csv"))
