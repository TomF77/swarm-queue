"""
SwarmAgent - ACO-Based Task Selection

Implements the "Sense-Plan-Act-Modify" loop using Ant Colony Optimization:
- Sense: Read pheromone levels from storage backend
- Plan: Calculate task attractiveness using ACO formula
- Act: Select task probabilistically (exploitation vs exploration)
- Modify: Deposit pheromone after completion
"""

import random
from typing import List, Dict, Optional, Any, Callable
from dataclasses import dataclass, field


# ============================================
# AGENT TYPE TO TASK TYPE AFFINITY MAPPINGS
# ============================================

# Defines which agent types are best suited for which task types
# Heuristic score = 1.0 for perfect match, 0.5 for generic, 0.2 for mismatch
DEFAULT_TASK_AFFINITY = {
    "worker": {
        # Generic worker has moderate affinity for everything
        "_default": 0.5,
    },
    "specialist": {
        "_default": 0.3,  # Specialists are picky
    }
}


@dataclass
class SwarmConfig:
    """Configuration for swarm behavior."""
    alpha: float = 1.0          # Pheromone importance (tau^alpha)
    beta: float = 2.0           # Heuristic importance (eta^beta)
    q0: float = 0.8             # Exploitation probability (80% exploit, 20% explore)
    default_pheromone: float = 0.1
    max_pheromone: float = 2.0  # Prevent runaway
    min_pheromone: float = 0.01 # Always allow exploration
    decay_rate: float = 0.1    # Daily evaporation rate


class SwarmAgent:
    """
    ACO-based agent for intelligent task selection.

    Unlike priority queues that always pick the "highest priority" task,
    SwarmAgent learns from collective success. Tasks that succeed get
    stronger pheromone trails, making them more attractive to future agents.

    This creates emergent intelligence: the swarm collectively discovers
    which tasks are most valuable without explicit programming.

    Example:
        >>> agent = SwarmAgent("worker_1", "generic")
        >>> tasks = [
        ...     {"id": 1, "task_type": "outreach", "priority": 80},
        ...     {"id": 2, "task_type": "build", "priority": 90},
        ... ]
        >>> selected = agent.select_task(tasks)
        >>> # ... execute task ...
        >>> agent.deposit_pheromone(selected, success=True, reward=1.0)
    """

    def __init__(
        self,
        agent_id: str,
        agent_type: str = "worker",
        config: Optional[SwarmConfig] = None,
        backend: Optional[Any] = None,
        task_affinity: Optional[Dict[str, Dict[str, float]]] = None
    ):
        """
        Initialize a swarm agent.

        Args:
            agent_id: Unique identifier for this agent
            agent_type: Type of agent (determines task affinity)
            config: SwarmConfig for tuning behavior
            backend: Storage backend for pheromone data (default: in-memory)
            task_affinity: Custom agent-to-task affinity mapping
        """
        self.agent_id = agent_id
        self.agent_type = agent_type
        self.config = config or SwarmConfig()
        self.task_affinity = task_affinity or DEFAULT_TASK_AFFINITY

        # Use in-memory backend by default
        if backend is None:
            from .backends.memory import InMemoryBackend
            self.backend = InMemoryBackend()
        else:
            self.backend = backend

        # Scout mode (for exploration)
        self._scout_mode = False

    @property
    def scout_mode(self) -> bool:
        """When True, agent explores more and exploits less."""
        return self._scout_mode

    @scout_mode.setter
    def scout_mode(self, enabled: bool):
        """Enable/disable scout mode."""
        self._scout_mode = enabled

    def get_pheromone_levels(self, task_types: List[str]) -> Dict[str, float]:
        """
        Fetch current pheromone levels for given task types.

        Returns:
            dict: Mapping of task_type -> pheromone_strength
        """
        pheromones = self.backend.get_pheromones(task_types)

        # Fill in defaults for missing types
        result = {}
        for t in task_types:
            result[t] = pheromones.get(t, self.config.default_pheromone)

        return result

    def calculate_heuristic(self, task: Dict[str, Any]) -> float:
        """
        Calculate agent-task match score (0.0 to 1.0).
        Higher score = agent is better suited for this task type.
        """
        task_type = task.get("task_type", "unknown")

        # Get affinity map for this agent type
        affinity_map = self.task_affinity.get(self.agent_type, {})

        # Check for exact match
        if task_type in affinity_map:
            return affinity_map[task_type]

        # Check for default affinity
        if "_default" in affinity_map:
            return affinity_map["_default"]

        # Generic fallback
        return 0.5

    def calculate_attractiveness(self, task: Dict[str, Any], pheromone: float) -> float:
        """
        Calculate task attractiveness using ACO formula:
        attractiveness = (pheromone^alpha) * (heuristic^beta)

        Also factors in task priority as a bonus.
        """
        heuristic = self.calculate_heuristic(task)
        priority_bonus = (task.get("priority", 50) / 100) * 0.2  # Up to 0.2 bonus

        # ACO formula
        attractiveness = (pheromone ** self.config.alpha) * (heuristic ** self.config.beta)

        # Add priority bonus
        attractiveness += priority_bonus

        return max(attractiveness, 0.001)  # Ensure non-zero

    def select_task(
        self,
        tasks: List[Dict[str, Any]],
        verbose: bool = False
    ) -> Optional[Dict[str, Any]]:
        """
        ACO-based probabilistic task selection.

        With probability q0: Select the most attractive task (exploitation)
        With probability 1-q0: Use roulette wheel selection (exploration)

        Args:
            tasks: List of task dictionaries with 'task_type' key
            verbose: Print selection process details

        Returns:
            Selected task dictionary, or None if no tasks available
        """
        if not tasks:
            return None

        if len(tasks) == 1:
            return tasks[0]

        # Get unique task types
        task_types = list(set(t.get("task_type", "unknown") for t in tasks))

        # Fetch pheromone levels
        pheromone_levels = self.get_pheromone_levels(task_types)

        # Calculate attractiveness for each task
        scored_tasks = []
        for task in tasks:
            task_type = task.get("task_type", "unknown")
            pheromone = pheromone_levels.get(task_type, self.config.default_pheromone)
            attractiveness = self.calculate_attractiveness(task, pheromone)
            scored_tasks.append({
                "task": task,
                "attractiveness": attractiveness,
                "pheromone": pheromone
            })

        # Sort by attractiveness (highest first)
        scored_tasks.sort(key=lambda x: x["attractiveness"], reverse=True)

        if verbose:
            mode = "scout" if self._scout_mode else "worker"
            print(f"[SWARM] Evaluating {len(tasks)} tasks (mode: {mode})")
            for st in scored_tasks[:3]:  # Top 3 only
                print(f"  - {st['task'].get('task_type')}: "
                      f"attract={st['attractiveness']:.3f}, "
                      f"pheromone={st['pheromone']:.3f}")

        # Determine exploitation probability
        q0 = 0.2 if self._scout_mode else self.config.q0

        # Exploitation vs Exploration decision
        if random.random() < q0:
            # EXPLOITATION: Pick the best task
            selected = scored_tasks[0]["task"]
            if verbose:
                print(f"[SWARM] EXPLOIT: Selected {selected.get('task_type')} (highest attractiveness)")
        else:
            # EXPLORATION: Roulette wheel selection
            total = sum(st["attractiveness"] for st in scored_tasks)
            if total == 0:
                selected = random.choice(tasks)
            else:
                r = random.uniform(0, total)
                cumulative = 0
                selected = scored_tasks[-1]["task"]  # Fallback
                for st in scored_tasks:
                    cumulative += st["attractiveness"]
                    if r <= cumulative:
                        selected = st["task"]
                        break
            if verbose:
                print(f"[SWARM] EXPLORE: Selected {selected.get('task_type')} (roulette)")

        return selected

    def deposit_pheromone(
        self,
        task: Dict[str, Any],
        success: bool,
        reward: float = 1.0,
        metadata: Optional[Dict[str, Any]] = None
    ):
        """
        Deposit pheromone after task completion.
        Success = strong pheromone, Failure = weak pheromone.

        Args:
            task: The completed task
            success: Whether task succeeded
            reward: Reward multiplier (0.0 to 2.0 recommended)
            metadata: Additional data to store with pheromone
        """
        task_type = task.get("task_type", "unknown")

        # Calculate deposit amount
        if success:
            deposit = min(self.config.default_pheromone * 10 * reward, self.config.max_pheromone)
        else:
            deposit = self.config.min_pheromone  # Still leave a trace, but weak

        # Store pheromone
        self.backend.deposit_pheromone(
            task_type=task_type,
            amount=deposit,
            agent_id=self.agent_id,
            task_id=task.get("id"),
            metadata=metadata or {}
        )

    def register_task_affinity(self, agent_type: str, affinities: Dict[str, float]):
        """
        Register custom task affinities for an agent type.

        Example:
            >>> agent.register_task_affinity("bloodhound", {
            ...     "outreach": 1.0,
            ...     "lead_gen": 1.0,
            ...     "email_outreach": 0.9,
            ... })
        """
        self.task_affinity[agent_type] = affinities
