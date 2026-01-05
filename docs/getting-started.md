# Getting Started with Swarm Queue

## Installation

```bash
pip install swarm-queue
```

For Supabase support:
```bash
pip install swarm-queue[supabase]
```

## Basic Usage

### 1. Create an Agent

```python
from swarm_queue import SwarmAgent

agent = SwarmAgent(
    agent_id="my_worker",
    agent_type="worker"
)
```

### 2. Define Your Tasks

Tasks are dictionaries with at least a `task_type` key:

```python
tasks = [
    {"id": 1, "task_type": "outreach", "title": "Cold emails", "priority": 80},
    {"id": 2, "task_type": "build", "title": "Deploy app", "priority": 90},
    {"id": 3, "task_type": "content", "title": "Write blog", "priority": 70},
]
```

### 3. Select a Task

```python
selected = agent.select_task(tasks, verbose=True)
print(f"Selected: {selected['title']}")
```

### 4. Execute and Report Outcome

After executing the task:

```python
# If successful
agent.deposit_pheromone(selected, success=True, reward=1.0)

# If failed
agent.deposit_pheromone(selected, success=False, reward=0.1)
```

### 5. Run in a Loop

```python
while True:
    tasks = fetch_tasks_from_queue()

    if not tasks:
        time.sleep(60)
        continue

    selected = agent.select_task(tasks)

    try:
        result = execute_task(selected)
        agent.deposit_pheromone(selected, success=True, reward=result.quality)
    except Exception as e:
        agent.deposit_pheromone(selected, success=False)
```

## Next Steps

- [How It Works](how-it-works.md) - Deep dive into the ACO algorithm
- [Supabase Setup](../examples/with_supabase.py) - Production deployment
- [Custom Backends](../swarm_queue/backends/) - Implement your own storage
