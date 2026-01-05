"""
Basic Swarm Queue Example

Demonstrates how to use SwarmAgent for intelligent task selection.
"""

from swarm_queue import SwarmAgent

# Sample tasks - imagine these come from your work queue
tasks = [
    {"id": 1, "task_type": "outreach", "title": "Send cold emails", "priority": 80},
    {"id": 2, "task_type": "build", "title": "Deploy new feature", "priority": 90},
    {"id": 3, "task_type": "content", "title": "Write blog post", "priority": 70},
    {"id": 4, "task_type": "outreach", "title": "Follow up leads", "priority": 85},
    {"id": 5, "task_type": "verify", "title": "Check deployment", "priority": 60},
]

# Create a swarm agent
agent = SwarmAgent(
    agent_id="demo_worker_1",
    agent_type="worker"
)

# Register custom task affinities for a specialized agent type
agent.register_task_affinity("bloodhound", {
    "outreach": 1.0,      # Perfect match
    "lead_gen": 1.0,
    "email_outreach": 0.9,
    "_default": 0.3       # Not great at other tasks
})

print("=" * 60)
print("SWARM QUEUE - Basic Example")
print("=" * 60)

# Select a task (first run - no pheromones yet)
print("\n--- Round 1: No pheromone history ---")
selected = agent.select_task(tasks, verbose=True)
print(f"\nSelected task: {selected['title']} (type: {selected['task_type']})")

# Simulate task execution and deposit pheromone
print("\n[Simulating task execution...]")
success = True  # Pretend the task succeeded
reward = 1.0 if success else 0.1

agent.deposit_pheromone(selected, success=success, reward=reward)
print(f"Deposited pheromone for '{selected['task_type']}' (success={success})")

# Select another task (now there's pheromone history)
print("\n--- Round 2: With pheromone history ---")
selected2 = agent.select_task(tasks, verbose=True)
print(f"\nSelected task: {selected2['title']} (type: {selected2['task_type']})")

# Let's deposit pheromone for a different task type to show the effect
agent.deposit_pheromone(
    {"task_type": "content", "id": 99},
    success=True,
    reward=2.0  # Double reward!
)
print("\nDeposited strong pheromone for 'content' tasks")

# Select again - notice how content tasks become more attractive
print("\n--- Round 3: Content now has strong pheromone ---")
selected3 = agent.select_task(tasks, verbose=True)
print(f"\nSelected task: {selected3['title']} (type: {selected3['task_type']})")

print("\n" + "=" * 60)
print("KEY INSIGHT:")
print("Notice how the swarm 'learns' from success. Tasks that")
print("succeed get stronger pheromone trails, making them more")
print("attractive to future agents - just like real ant colonies!")
print("=" * 60)
