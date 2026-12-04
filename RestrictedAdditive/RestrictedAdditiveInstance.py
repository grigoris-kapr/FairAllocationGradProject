from hyperdb import HypergraphDB
import heapq
from typing import Dict, List, Optional
import MMS
import json
from pathlib import Path

# A class representing one instance of the problem
#
class RestrictedAdditiveInstance:
    # init during init
    graph: HypergraphDB
    num_items: int
    num_items_ever_added: int # used for unique item IDs
    complete: bool # Is initially False. When mark_completed() is run, complete is set to True and the heaps below are created.
    mms_were_manually_provided: bool # If True, won't do MMS calculations. Can be used to save the instance saving and retrieval during allocations.
    
    # init during completion
    all_items_heap: List
    agent_items_heap: Dict[int, List]
    items_allocated: List[bool] # item i was allocated if True

    def __init__(self):
        self.graph = HypergraphDB()
        self.num_items = 0
        self.num_items_ever_added = 0
        self.complete = False
        self.mms_were_manually_provided = False
        return

    # Adds agent to the exaple. Agents must be added sequentially.
    # Raises error if agentID already exists.
    def add_agent(self, agentID:int, metadata:Optional[dict]=None):
        if self.complete:
            raise ValueError("Problem Instance was already marked as completed. No additions can be made.")
        if agentID in self.get_agent_IDs():
            raise ValueError(f"An agent with ID {agentID} is already present in the graph.")
        if agentID <= 0:
            raise ValueError(f"Agent IDs must be a positive integers.")

        self.graph.add_v(agentID, metadata)

    # Add item to example. 
    # agentsInterested: tuple of agents IDs for the agents interested in the item
    # value: the value of the item, to be added to edge metadata
    # metadata: any metadata that we may need to keep for the item
    def add_item(self, agents_interested:tuple, value:int, item_metadata_provided:Optional[dict]=None):
        if self.complete:
            raise ValueError("Problem Instance was already marked as completed. No additions can be made.")

        itemID = self.num_items_ever_added
        if item_metadata_provided:
            # Copy metadata to void mutation by caller
            item_metadata = dict(item_metadata_provided)
            item_metadata["val"] = value
        else:
            item_metadata = {
                "val": value,
            }
        self.graph.add_e(agents_interested, {itemID:item_metadata})

        self.num_items += 1
        self.num_items_ever_added += 1

    # Removes an item from the corresponding edge in the graph.
    # Item must have been allocated and remove_item must always be called whenever an item is allocated.
    def remove_item(self, edge: tuple, itemID: int):
        # do checks here to provide more user-friendly errors
        if not self.complete:
            raise ValueError("Can only start removing items after Instance is marked completed.")
        if not self.graph.has_e(edge):
            raise ValueError("The provided item's edge does not exist. Can't remove.")
        if itemID not in self.graph.e(edge):
            raise ValueError("The provided item does not exist. Can't remove.")

        if not self.items_allocated[itemID]:
            raise ValueError("Cannot remove an item that has not yet been allocated.")
        
        # if this is the last item in the edge, we can simply delete the edge
        if len(self.graph._e_data[edge].keys()) == 1:
            self.graph.remove_e(edge)
        else:
            self.graph._e_data[edge].pop(itemID)

        self.num_items -= 1
        
    # Run after all items have been inserted to create the heaps for allocation. Afterwards, no more items or agents can be added.
    # Needs to be run before allocate_best_item
    def mark_completed(self):
        if self.complete:
            raise ValueError("Problem Instance was already marked as completed.")
        
        self.complete = True

        # create empty heaps
        self.all_items_heap = []
        # no need to call heapify on empty list
        self.agent_items_heap = {}
        for agentID in self.get_agent_IDs():
            self.agent_items_heap[agentID] = []
            # no need to call heapify on empty list  

        # add item to the global heap and to the heap for each agent
        # represented as (item_value, itemID, edge, item_key) in a max-heap of value with smallest ID as the secondary factor
        for edge in self.graph.all_e:
            edge_data = self.graph._e_data[edge]
            for itemID in edge_data:
                item_value = edge_data[itemID]["val"]
                heapq.heappush_max(self.all_items_heap, (item_value, itemID, edge))

                for agentID in edge:
                    heapq.heappush_max(self.agent_items_heap[agentID], (item_value, itemID, edge))

        # mark that no items have been allocated yet
        self.items_allocated = [False for _ in range(self.num_items_ever_added)]

    def get_agent_max_value(self, agentID:int):
        incident_edges = self.graph.nbr_e_of_v(agentID)
        total_value = 0
        for edge in incident_edges:
            edge_data = self.graph._e_data[edge]
            total_value += sum(edge_data[itemID]["val"] for itemID in edge_data)

        return total_value

    # Returns the baseline MMS for the agent based on the observation that MMS cannot ever be more than (1/n')*Σ where 
    # Σ is the sum of the (objective) values of the items that the agent is interested in,
    # n' is the number of agents that are competing for said items (including queried agent).
    def get_agent_proportional_share(self, agentID:int):
        max_value = self.get_agent_max_value(agentID)
        agents_competing = len(self.graph.nbr_v(agentID, exclude_self=False))
        return max_value / agents_competing

    def get_agent_IDs(self):
        return self.graph.all_v

    def num_agents(self):
        return self.graph.num_v

    # HypergraphDB can't handle loading single agent edges.
    # On save we use an agent 0 to force them into two-agent edges.
    # Now we need to remove agent 0 and replace any edges that contain it.   
    def clear_agent_0_save_load_workaround(self):
        for edge in self.graph.all_e:
            if 0 in edge:
                new_edge = tuple(agent_id for agent_id in edge if agent_id != 0)
                self.graph.add_e(new_edge, self.graph._e_data[edge])
                self.graph.remove_e(edge)
        self.graph.remove_v(0)

    # If ret_dict set to true, uses HypergraphDB's to_hif function to return a formated dict.
    # Otherwise, saves the same in the file path specified as a json file.
    def save(self, save_dir:Path=None, ret_dict:bool=False):
        if save_dir is None and not ret_dict:
            raise ValueError("Must provide save_dir or set ret_dict to True.")

        save_data = {}
        save_data["num_items"] = self.num_items
        save_data["num_items_ever_added"] = self.num_items_ever_added
        save_data["complete"] = self.complete
        save_data["mms_were_manually_provided"] = self.mms_were_manually_provided

        # HypergraphDB can't handle loading single agent edges.
        # Use an agent 0 to force them into two-agent edges.
        if any(len(edge) == 1 for edge in self.graph.all_e):
            self.graph.add_v(0, {"name":"DELETE AFTER LOADING."})
            for edge in self.graph.all_e:
                if len(edge) == 1:
                    agentID = edge[0]
                    self.graph.add_e((agentID, 0), self.graph._e_data[edge])
                    self.graph.remove_e(edge)

            # Only now can we save the graph itself
            save_data["graph_data"] = self.graph.to_hif()

            # return graph to original state
            self.clear_agent_0_save_load_workaround()
        else:
            # No single agent edges, so we can save the graph directly
            save_data["graph_data"] = self.graph.to_hif()

        # heaps don't need to be saved; can be recreated on load to save on space

        if not ret_dict:
            with open(save_dir, "w", encoding="utf-8") as f:
                json.dump(save_data, f, ensure_ascii=False, indent=2)
        else:
            return save_data

    # Returns the first item at top of the respective heap that wasn't allocated. 
    # Requested heap must have unallocated items or a ValueError will be raised.
    #
    # Can be a slow method if we frequently switch between all_items_heap and agent_items_heap, 
    # since the respective while condition will often be true.
    #
    # Return values in order:
    #   - item value
    #   - item ID
    #   - edge (tupple of agent IDs)
    def allocate_best_item(self, agentID:Optional[int]=None):
        item = None 
        # item will be tupple (value, ID, (agents))
        # => item[1] is itemID
        # => self.items_allocated[item[1]] shows if item was previously allocated
        if agentID is not None:
            try:
                item = heapq.heappop_max(self.agent_items_heap[agentID])
                while self.items_allocated[item[1]] and self.agent_items_heap:
                    item = heapq.heappop_max(self.agent_items_heap[agentID])
            except IndexError:
                raise ValueError(f"Agent {agentID} requested to allocate an item but has no remaining items.\
                                 \n\tMake sure to test with agent_has_item_available or filter_agents_by_items_available before requesting item.")
        else:   
            try:
                item = heapq.heappop_max(self.all_items_heap)
                while self.items_allocated[item[1]]:
                    item = heapq.heappop_max(self.all_items_heap)
            except IndexError:
                raise ValueError("All items have been allocated.")

        # Check bad request that would leave item as a previously allocated item
        if self.items_allocated[item[1]]:
            raise ValueError("All items in the requested heap have been allocated. Please check item availability before requesting allocation.")

        self.items_allocated[item[1]] = True
        self.remove_item(item[2], item[1])
        
        return item[0], item[1], item[2] 

    def filter_agents_by_items_available(self, original_agents_list):
        filtered_agents = [agent for agent in original_agents_list if self.graph.degree_v(agent) > 0]
        return filtered_agents

    def agent_has_item_available(self, agentID: int):
        return self.graph.degree_v(agentID) > 0 # this is sufficient since all allocated items are always deleted

    # load from file or dict. see save()
    @classmethod
    def load(
        cls, 
        load_path: Path | str | None = None, 
        load_data: dict | None = None
    ):
        if load_data is None:
            if load_path is None:
                raise ValueError("Must provide either load_path or load_data.")
            path = Path(load_path)
            if not path.is_file():
                raise FileNotFoundError(f"Expected a JSON file at: {path}")
            with path.open("r", encoding="utf-8") as f:
                data = json.load(f)
        else:
            data = load_data

        if not isinstance(data, dict):
            raise TypeError(f"Expected loaded data to be a dict, got {type(data).__name__}.")

        new_instance = RestrictedAdditiveInstance()

        # JSON keys are always strings, so we need to convert itemIDs back to integers for the graph data.
        graph_data = data["graph_data"]
        for edge in graph_data.get("edges", []):
            attrs = edge.get("attrs", {})
            edge["attrs"] = {int(item_id): item_data for item_id, item_data in attrs.items()}

        new_instance.graph.from_hif(graph_data)

        # HypergraphDB can't handle loading single agent edges.
        # On save we use an agent 0 to force them into two-agent edges.
        # Now we need to remove agent 0 and replace any edges that contain it.
        if 0 in new_instance.graph.all_v:
            new_instance.clear_agent_0_save_load_workaround()
        
        new_instance.num_items = data["num_items"]
        new_instance.num_items_ever_added = data["num_items_ever_added"]
        new_instance.mms_were_manually_provided = data["mms_were_manually_provided"]

        # mark as completed and re-create item heaps
        if data["complete"]:
            new_instance.mark_completed()

        return new_instance 

    def input_agents_MMS(self, preprocessed_MMS_values: dict):
        for agentID in preprocessed_MMS_values:
            self.graph.update_v(agentID, {"MMS":preprocessed_MMS_values[agentID]})

        if len(preprocessed_MMS_values.keys()) == len(self.graph._v_data.keys()):
            self.mms_were_manually_provided = True
        
    def MMS(self, agentID:int, symmetry_opt=True): 
        a_data = self.graph._v_data[agentID]
        if "MMS" in a_data:
            return a_data["MMS"]
        else:
            item_values = []
            incident_edges = self.graph.nbr_e_of_v(agentID)
            for edge in incident_edges:
                edge_data = self.graph._e_data[edge]
                for itemID in edge_data:
                    item_values.append(edge_data[itemID]["val"])

            agents_competing = len(self.graph.nbr_v(agentID, exclude_self=False))

            mms = MMS.AdditiveMMSSolver(agents_competing, item_values, symmetry_opt).mms_additive()

            # save for reuse
            self.graph.update_v(agentID, {"MMS":mms})
            
            return mms
