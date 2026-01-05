"""
Swarm Queue - ACO-Based Task Selection for Autonomous AI Agents

The digital equivalent of ant colony pheromone trails for work queues.
Traditional queues select by priority. Swarm Queue learns from success.

Usage:
    from swarm_queue import SwarmAgent, PheromoneManager

    # Create a swarm agent
    agent = SwarmAgent(agent_id="worker_1", agent_type="generic")

    # Select a task using ACO algorithm
    selected_task = agent.select_task(available_tasks)

    # After task completion, deposit pheromone
    agent.deposit_pheromone(selected_task, success=True, reward=1.0)

For more information, visit: https://github.com/TomF77/swarm-queue
"""

from .agent import SwarmAgent
from .pheromone import PheromoneManager

__version__ = "0.1.0"
__author__ = "Tom Fairhall"
__email__ = "info@aibusinesshub.uk"
__all__ = ["SwarmAgent", "PheromoneManager"]
