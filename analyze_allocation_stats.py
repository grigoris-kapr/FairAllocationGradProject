import pandas as pd
from main import select_previous_experiment, load_instance_template
from pathlib import Path


experiments_dir = Path("experiments")
selected_run = select_previous_experiment(experiments_dir)
instance_template = load_instance_template(selected_run)
df = pd.read_csv(selected_run / 'allocation stats.csv')

num_agents = instance_template['num_agents']
instances_not_met_MMS = df[df['num_MMS'] < num_agents]

print(instances_not_met_MMS["instance_number"][4])

# print the number of the instances that did not meet MMS
print(f"Instances that did not meet MMS: {len(instances_not_met_MMS)}")

# write the instances that did not meet MMS to a new txt file
with open(selected_run / 'instances_not_met_MMS.txt', 'w') as f:
    for instance_number in instances_not_met_MMS["instance_number"]:
        f.write(f"{instance_number},")
