from RestrictedAdditive import RestrictedAdditiveInstance, RAItemGenerators, RAGeneratorsFromUserInput, TraversalAllocation
from hyperdb.draw import HypergraphViewer
import random
from pathlib import Path
from datetime import datetime
import json
from typing import Dict, List, Any, Optional
import MMS
from concurrent.futures import ProcessPoolExecutor, as_completed
import os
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

def generate_instance(instance_template:Dict[str, Any], seed:int) -> RestrictedAdditiveInstance:
    random.seed(seed)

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

def user_input_run_mode() -> str:
    while True:
        selection = input(
            "Choose an experiment mode:\n"
            "[1] Create a new experiment\n"
            "[2] Re-run instances from a previous experiment\n"
        )
        if selection == "1":
            return "new"
        if selection == "2":
            return "rerun"
        print(yellow("Invalid selection. Please enter 1 or 2."))

def select_previous_experiment(experiments_dir:Path) -> Path:
    previous_experiments = sorted(
        path
        for path in experiments_dir.glob("run_*")
        if path.is_dir() and (path / "instance_template.json").is_file()
    )
    if not previous_experiments:
        raise FileNotFoundError(
            f"No previous experiments with instance_template.json found in {experiments_dir}."
        )

    print("Select a previous experiment:")
    for index, experiment in enumerate(previous_experiments, start=1):
        print(f"[{index}] {experiment.name}")

    while True:
        selection = input("Enter the experiment number: ")
        try:
            selected_index = int(selection)
        except ValueError:
            print(yellow("Please enter a listed experiment number."))
            continue

        if 1 <= selected_index <= len(previous_experiments):
            return previous_experiments[selected_index - 1]
        print(yellow("Please enter a listed experiment number."))

def get_available_instance_numbers(experiment_dir:Path) -> List[int]:
    instance_dir = experiment_dir / "instances"
    instance_numbers = []
    for path in instance_dir.glob("instance_*.json"):
        number_text = path.stem[len("instance_"):]
        if number_text.isdecimal() and int(number_text) > 0:
            instance_numbers.append(int(number_text))
    return sorted(set(instance_numbers))

def parse_instance_selection(selection:str, available_numbers:List[int], experiment_dir:Path) -> List[int]:
    if selection.strip().lower() == "all":
        return sorted(set(available_numbers))
    elif selection.strip().lower() == "retry mms":
        # Load the allocation stats to find instances that did not meet MMS
        allocation_stats_path = experiment_dir / "allocation stats.csv"
        if not allocation_stats_path.is_file():
            raise FileNotFoundError(
                f"No allocation stats found in {experiment_dir}. Cannot retry MMS."
            )
        df = pd.read_csv(allocation_stats_path)
        num_agents = load_instance_template(experiment_dir)["num_agents"]
        instances_not_met_MMS = df[df["num_MMS"] < num_agents]
        return sorted(set(instances_not_met_MMS["instance_number"].tolist()))

    selected_numbers = set()
    for part in selection.split(","):
        part = part.strip()
        if not part:
            raise ValueError("Enter instance numbers separated by commas.")

        if "-" in part:
            range_parts = part.split("-")
            if len(range_parts) != 2 or not all(value.isdecimal() for value in range_parts):
                raise ValueError(f"Invalid instance range: {part}")
            start, end = map(int, range_parts)
            if start < 1:
                raise ValueError("Instance numbers must be positive.")
            if start > end:
                raise ValueError(f"Instance range must be ascending: {part}")
            matching_numbers = {
                number for number in available_numbers if start <= number <= end
            }
            if len(matching_numbers) != end - start + 1:
                raise ValueError(f"Instance range includes unavailable numbers: {part}")
            selected_numbers.update(matching_numbers)
        else:
            if not part.isdecimal():
                raise ValueError(f"Invalid instance number: {part}")
            instance_number = int(part)
            if instance_number < 1:
                raise ValueError("Instance numbers must be positive.")
            selected_numbers.add(instance_number)

    unavailable_numbers = selected_numbers.difference(available_numbers)
    if unavailable_numbers:
        unavailable_list = ", ".join(map(str, sorted(unavailable_numbers)))
        raise ValueError(f"Instance(s) not found in this experiment: {unavailable_list}")

    return sorted(selected_numbers)

def user_input_instance_selection(available_numbers:List[int], experiment_dir:Path) -> List[int]:
    print(f"Available instance numbers: {', '.join(map(str, available_numbers))}")
    while True:
        selection = input(
            "Enter 'all' 'retry MMS' or instance numbers/ranges separated by commas "
            "(e.g. 1,3-5): "
        )
        try:
            return parse_instance_selection(selection, available_numbers, experiment_dir)
        except ValueError as error:
            print(yellow(str(error)))

def load_instance_template(experiment_dir:Path) -> Dict[str, Any]:
    with open(experiment_dir / "instance_template.json", "r", encoding="utf-8") as f:
        experiment_info = json.load(f)

    if not isinstance(experiment_info, dict):
        raise ValueError("Previous experiment template must contain a JSON object.")

    metadata_keys = {
        "num_instances",
        "allocation_algorithm",
        "allocation_seed",
        "source_experiment",
        "selected_instances",
    }
    return {
        key: value
        for key, value in experiment_info.items()
        if key not in metadata_keys
    }

def create_run_directory(experiments_dir:Path) -> Path:
    experiments_dir.mkdir(parents=True, exist_ok=True)
    run_name = datetime.now().strftime("run_%Y%m%d_%H%M%S")
    run_dir = experiments_dir / run_name
    suffix = 1
    while run_dir.exists():
        run_dir = experiments_dir / f"{run_name}_{suffix}"
        suffix += 1

    run_dir.mkdir()
    (run_dir / "instances").mkdir()
    return run_dir

def run_one_instance(args:tuple[int, Dict[str, Any], str, int, Path, Optional[Path]]) -> Dict[str, Any]:
    instance_number, template, algorithm, allocation_seed, run_dir, source_run_dir = args
    print(f"Preparing instance {instance_number}...")

    instance_start_time = datetime.now()

    instance_seed = template["seed"] + instance_number - 1
    if source_run_dir is None:
        instance = generate_instance(template, instance_seed)
    else:
        # Make sure to load from file instaed of re-generating to preserve any MMS calcutations.
        # Also helps with reproducibility if the instance generation was changed.
        instance_file = source_run_dir / "instances" / f"instance_{instance_number}.json"
        instance = RestrictedAdditiveInstance.load(load_path=instance_file)

    # Save because allocation messes with the internal data.
    instance_data = instance.save(ret_dict=True)

    print(f"\t\tRunning allocation for instance {instance_number}...")

    # seed for allocation
    current_allocation_seed = allocation_seed + instance_number - 1
    # run the chosen allocation algorithm
    if algorithm == "Random Pick":
        allocation, agent_values = TraversalAllocation.random_pick_traversal_allocation(instance, current_allocation_seed)
    else:
        raise ValueError("Error in allocation selection. Please check implementations.")
    
    print(f"\t\tEvaluating instance {instance_number}...")
    
    instance = RestrictedAdditiveInstance.load(load_data=instance_data)
    allocation_stats = TraversalAllocation.allocation_stats(allocation, agent_values, instance)

    filename = run_dir / "instances" / f"instance_{instance_number}.json"
    instance.save(save_dir=filename)
    print(f"\t\tSaved instance {instance_number} to {filename}.")

    instance_end_time = datetime.now()
    instance_duration = (instance_end_time - instance_start_time).total_seconds()
    print(f"\t\tInstance {instance_number} completed in {instance_duration:.2f} seconds.")

    return {
        "instance_number": instance_number,
        "instance_duration_seconds": instance_duration,
        "instance_seed": instance_seed,
        "allocation_algorithm": algorithm,
        "allocation_seed": current_allocation_seed,
        "num_agents": template["num_agents"],
        "num_items": instance.num_items,
        **allocation_stats,
    }

if __name__ == "__main__":
    experiments_dir = Path("experiments")
    run_mode = user_input_run_mode()
    source_run_dir = None

    if run_mode == "new":
        num_instances = user_input_num_instances()
        instance_template = user_input_instance_template()
        instance_numbers = list(range(1, num_instances + 1))
    else:
        source_run_dir = select_previous_experiment(experiments_dir)
        available_numbers = get_available_instance_numbers(source_run_dir)
        if not available_numbers:
            raise FileNotFoundError(
                f"No instance JSON files found in {source_run_dir / 'instances'}."
            )
        instance_numbers = user_input_instance_selection(available_numbers, source_run_dir)
        if not instance_numbers:
            raise ValueError("Select at least one instance to re-run.")
        instance_template = load_instance_template(source_run_dir)
        num_instances = len(instance_numbers)

    algorithm_selection, allocation_seed = user_input_allocation_selection()

    run_dir = create_run_directory(experiments_dir)

    # Save all user input to a file for later reference
    with open(run_dir / "instance_template.json", "w") as f:
        experiment_info = {
            "num_instances": num_instances,
            "allocation_algorithm": algorithm_selection,
            "allocation_seed": allocation_seed,
        }
        if source_run_dir is not None:
            experiment_info["source_experiment"] = source_run_dir.name
            experiment_info["selected_instances"] = instance_numbers

        experiment_info.update(instance_template)

        json.dump(experiment_info, f, indent=4)

    # If one instance selected, show to user and then run as normal to still collect stats.
    if num_instances == 1:
        instance = generate_instance(instance_template, instance_template["seed"])
        
        viewer = HypergraphViewer(instance.graph)
        viewer.start_server(open_browser=False)
        input("Press Enter to stop the server...")
        viewer.stop_server()

    # Run instances in parallel
    jobs = (
        (
            instance_number,
            instance_template,
            algorithm_selection,
            allocation_seed,
            run_dir,
            source_run_dir,
        )
        for instance_number in instance_numbers
    )

    # Set workers to CPUs - 1 (min of 1) to avoid overloading the system
    workers = max(min(num_instances, os.cpu_count() or 1), 1)
    stats_path = run_dir / "allocation stats.csv"
    error_log_path = run_dir / "errors.log"
    rows_written = 0
    pending_rows = []

    batch_size = 5  # Number of rows to write to CSV at once

    with error_log_path.open("w", encoding="utf-8") as error_log:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            futures = {
                pool.submit(run_one_instance, job): job[0]
                for job in jobs
            }

            for future in as_completed(futures):
                instance_number = futures[future]
                try:
                    row = future.result()
                except Exception as error:
                    error_log.write(
                        f"Instance {instance_number} failed: "
                        f"{type(error).__name__}: {error}\n"
                    )
                    error_log.flush()
                    print(
                        f"Instance {instance_number} failed; "
                        f"see {error_log_path} for details."
                    )
                    continue

                pending_rows.append(row)
                if len(pending_rows) == batch_size:
                    batch = pd.DataFrame(
                        pending_rows,
                        index=range(rows_written, rows_written + len(pending_rows)),
                    )
                    batch.to_csv(
                        str(stats_path),
                        mode="a",
                        header=rows_written == 0,
                    )
                    rows_written += len(pending_rows)
                    pending_rows.clear()

            if pending_rows:
                batch = pd.DataFrame(
                    pending_rows,
                    index=range(rows_written, rows_written + len(pending_rows)),
                )
                batch.to_csv(
                    str(stats_path),
                    mode="a",
                    header=rows_written == 0,
                )
