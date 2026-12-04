from RestrictedAdditive import RestrictedAdditiveInstance
from hyperdb import HypergraphDB
import random
from typing import Dict, List, Optional

# A family of algorithms that traverse the graph and allocate 1 item for every iteration. 


# Each agent gets their best item allocated. 
# On each edge, pick one agent at random (except whoever got that item allocated to them).
# On a dead-end, pick a random agent with items available.
def random_pick_traversal_allocation(problem_instance:RestrictedAdditiveInstance, seed:Optional[int]=None):
    if seed is not None:
        random.seed(seed)

    agent_ids = problem_instance.get_agent_IDs() # used to make allocation
    agents_with_items = list(agent_ids) # kept updated for quick jumps when we reach a dead-end in the traversal

    allocation = {}
    agent_values = {}

    for id in agent_ids:
        allocation[id] = []
        agent_values[id] = 0

    # first we pick a random agent from all agents with items
    agents_to_pick_from = agents_with_items
    # we allocate 1 item per iteration
    num_iter = problem_instance.num_items
    for i in range(num_iter):
        if len(agents_to_pick_from) > 0:
            current_agent_id = random.choice(agents_to_pick_from)
        else:
            current_agent_id = random.choice(agents_with_items)
            while not problem_instance.agent_has_item_available(current_agent_id):
                # print(f"\tAgent {current_agent_id} has no items available, picking another agent.")
                agents_with_items.remove(current_agent_id)
                current_agent_id = random.choice(agents_with_items)

        value, itemID, agents_interested = problem_instance.allocate_best_item(current_agent_id)

        allocation[current_agent_id].append(itemID)
        agent_values[current_agent_id] += value

        # next agent will be chosen from the other agents interested in the same item
        agents_to_pick_from = (agent for agent in agents_interested if agent != current_agent_id)
        agents_to_pick_from = problem_instance.filter_agents_by_items_available(agents_to_pick_from)
        
        # print(f"Iteration {i}: agent {current_agent_id} picked item i{itemID}:v{value}:{agents_interested}.")

    return allocation, agent_values


def allocation_stats(allocation:List[List[int]], agent_values:Dict[int,int], instance:RestrictedAdditiveInstance):
    agent_IDs = instance.get_agent_IDs()

    allocation_stats = {}

    allocation_stats["num_proportional_share"] = 0
    allocation_stats["num_MMS"] = 0
    agents_to_check_MMS = []
    for agent in agent_IDs:
        if agent_values[agent] > instance.get_agent_proportional_share(agent):
            allocation_stats["num_proportional_share"] += 1
            allocation_stats["num_MMS"] += 1
        else:
            agents_to_check_MMS.append(agent)

    # can do in paralel
    for agent in agents_to_check_MMS:
        if agent_values[agent] > instance.MMS(agent):
            allocation_stats["num_MMS"] += 1

    total_agents = len(agent_IDs)
    allocation_stats["fraction_met_proportional_share"] = allocation_stats["num_proportional_share"] / total_agents
    allocation_stats["fraction_met_MMS"] = allocation_stats["num_MMS"] / total_agents


    return allocation_stats


    