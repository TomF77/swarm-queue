"""
Supabase Backend Example

Shows how to use SwarmAgent with Supabase for persistent,
distributed pheromone storage.

Requirements:
    pip install swarm-queue[supabase]

Setup:
    1. Create a Supabase project at https://supabase.com
    2. Run the SQL schema (see swarm_queue/backends/supabase.py)
    3. Set environment variables for URL and KEY
"""

import os
from swarm_queue import SwarmAgent, PheromoneManager

# Check for Supabase credentials
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY")

if not SUPABASE_URL or not SUPABASE_KEY:
    print("ERROR: Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY environment variables")
    print("\nExample:")
    print("  export SUPABASE_URL='https://xxx.supabase.co'")
    print("  export SUPABASE_SERVICE_ROLE_KEY='your-key-here'")
    exit(1)

# Import Supabase backend
from swarm_queue.backends.supabase import SupabaseBackend

# Create Supabase backend
backend = SupabaseBackend(
    url=SUPABASE_URL,
    key=SUPABASE_KEY,
    table="swarm_pheromones"  # Make sure this table exists
)

# Create agent with Supabase backend
agent = SwarmAgent(
    agent_id="production_worker_1",
    agent_type="worker",
    backend=backend
)

# Create pheromone manager for maintenance tasks
manager = PheromoneManager(backend)

# Sample tasks
tasks = [
    {"id": "uuid-1", "task_type": "outreach", "title": "Cold emails", "priority": 80},
    {"id": "uuid-2", "task_type": "build", "title": "Deploy", "priority": 90},
    {"id": "uuid-3", "task_type": "content", "title": "Blog post", "priority": 70},
]

print("=" * 60)
print("SWARM QUEUE - Supabase Backend Example")
print("=" * 60)

# Get current statistics
print("\n--- Current Pheromone Statistics ---")
stats = manager.get_statistics()
print(f"Total trails: {stats['total_trails']}")
print(f"Strongest type: {stats['strongest_type']}")
print(f"Weakest type: {stats['weakest_type']}")

if stats['by_task_type']:
    print("\nBy task type:")
    for task_type, data in stats['by_task_type'].items():
        print(f"  {task_type}: max={data.get('max', 0):.3f}, count={data.get('count', 0)}")

# Select a task
print("\n--- Task Selection ---")
selected = agent.select_task(tasks, verbose=True)
if selected:
    print(f"\nSelected: {selected['title']}")

    # Simulate success and deposit pheromone
    agent.deposit_pheromone(selected, success=True, reward=1.0)
    print(f"Deposited pheromone for '{selected['task_type']}'")

# Daily decay (typically run via cron)
print("\n--- Daily Decay (10%) ---")
affected = manager.decay_all(rate=0.1)
print(f"Decayed {affected} pheromone trails")

print("\n" + "=" * 60)
print("Pheromones are now persisted in Supabase!")
print("Multiple agents can share pheromone trails across processes.")
print("=" * 60)
