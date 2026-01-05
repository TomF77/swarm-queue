"""
PheromoneManager - Centralized pheromone trail management.

Handles:
- Pheromone decay (evaporation over time)
- Aggregation across multiple agents
- Statistics and monitoring
"""

from typing import Dict, List, Any, Optional
from datetime import datetime, timedelta


class PheromoneManager:
    """
    Manages pheromone trails across the swarm.

    In nature, pheromones evaporate over time. This prevents the swarm
    from getting stuck in local optima and allows adaptation to changing
    conditions.

    Example:
        >>> manager = PheromoneManager(backend)
        >>> manager.decay_all(rate=0.1)  # 10% daily decay
        >>> stats = manager.get_statistics()
    """

    def __init__(self, backend: Any):
        """
        Initialize pheromone manager.

        Args:
            backend: Storage backend for pheromone data
        """
        self.backend = backend

    def decay_all(self, rate: float = 0.1) -> int:
        """
        Apply decay to all pheromone trails.

        Args:
            rate: Decay rate (0.1 = 10% reduction)

        Returns:
            Number of trails affected
        """
        return self.backend.decay_pheromones(rate)

    def get_statistics(self) -> Dict[str, Any]:
        """
        Get current pheromone statistics.

        Returns:
            dict with keys:
                - total_trails: Number of active pheromone trails
                - by_task_type: Dict of task_type -> {count, avg, max}
                - strongest_type: Task type with highest pheromone
                - weakest_type: Task type with lowest pheromone
        """
        return self.backend.get_pheromone_stats()

    def reset_task_type(self, task_type: str) -> bool:
        """
        Reset pheromones for a specific task type.
        Useful for testing or when task dynamics change significantly.

        Args:
            task_type: The task type to reset

        Returns:
            True if reset succeeded
        """
        return self.backend.reset_task_type(task_type)

    def boost_task_type(self, task_type: str, multiplier: float = 2.0) -> bool:
        """
        Artificially boost pheromones for a task type.
        Useful for steering the swarm toward important tasks.

        Args:
            task_type: The task type to boost
            multiplier: How much to multiply existing pheromone

        Returns:
            True if boost succeeded
        """
        return self.backend.boost_task_type(task_type, multiplier)

    def get_trail_history(
        self,
        task_type: str,
        since: Optional[datetime] = None
    ) -> List[Dict[str, Any]]:
        """
        Get pheromone deposit history for a task type.

        Args:
            task_type: The task type to query
            since: Only show deposits after this time (default: last 24h)

        Returns:
            List of deposit records with timestamp, agent_id, amount
        """
        if since is None:
            since = datetime.utcnow() - timedelta(days=1)
        return self.backend.get_trail_history(task_type, since)
