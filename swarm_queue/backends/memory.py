"""
InMemoryBackend - Simple in-memory pheromone storage.

Perfect for:
- Testing and development
- Single-process applications
- Quick prototyping

Note: Pheromones are lost when process exits. For persistence,
use SupabaseBackend or implement your own backend.
"""

from typing import Dict, List, Any, Optional
from datetime import datetime
from collections import defaultdict
import threading


class InMemoryBackend:
    """
    Thread-safe in-memory pheromone storage.

    Example:
        >>> backend = InMemoryBackend()
        >>> backend.deposit_pheromone("outreach", 1.0, "agent_1")
        >>> levels = backend.get_pheromones(["outreach", "build"])
    """

    def __init__(self):
        self._pheromones: Dict[str, float] = defaultdict(float)
        self._history: List[Dict[str, Any]] = []
        self._lock = threading.Lock()

    def get_pheromones(self, task_types: List[str]) -> Dict[str, float]:
        """Get current pheromone levels for task types."""
        with self._lock:
            return {t: self._pheromones.get(t, 0.0) for t in task_types}

    def deposit_pheromone(
        self,
        task_type: str,
        amount: float,
        agent_id: str,
        task_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ):
        """Deposit pheromone for a task type."""
        with self._lock:
            # Add to existing (max capped externally)
            self._pheromones[task_type] = max(
                self._pheromones[task_type],
                amount
            )

            # Record history
            self._history.append({
                "task_type": task_type,
                "amount": amount,
                "agent_id": agent_id,
                "task_id": task_id,
                "timestamp": datetime.utcnow().isoformat(),
                "metadata": metadata or {}
            })

    def decay_pheromones(self, rate: float) -> int:
        """
        Apply decay to all pheromones.

        Args:
            rate: Decay rate (0.1 = 10% reduction)

        Returns:
            Number of task types affected
        """
        with self._lock:
            affected = 0
            for task_type in list(self._pheromones.keys()):
                old_value = self._pheromones[task_type]
                new_value = old_value * (1 - rate)
                if new_value < 0.001:
                    del self._pheromones[task_type]
                else:
                    self._pheromones[task_type] = new_value
                affected += 1
            return affected

    def get_pheromone_stats(self) -> Dict[str, Any]:
        """Get statistics about current pheromone levels."""
        with self._lock:
            if not self._pheromones:
                return {
                    "total_trails": 0,
                    "by_task_type": {},
                    "strongest_type": None,
                    "weakest_type": None
                }

            by_type = {}
            for task_type, strength in self._pheromones.items():
                by_type[task_type] = {
                    "strength": strength,
                    "deposits": sum(1 for h in self._history if h["task_type"] == task_type)
                }

            sorted_types = sorted(self._pheromones.items(), key=lambda x: x[1], reverse=True)

            return {
                "total_trails": len(self._pheromones),
                "by_task_type": by_type,
                "strongest_type": sorted_types[0][0] if sorted_types else None,
                "weakest_type": sorted_types[-1][0] if sorted_types else None
            }

    def reset_task_type(self, task_type: str) -> bool:
        """Reset pheromone for a task type."""
        with self._lock:
            if task_type in self._pheromones:
                del self._pheromones[task_type]
                return True
            return False

    def boost_task_type(self, task_type: str, multiplier: float) -> bool:
        """Boost pheromone for a task type."""
        with self._lock:
            if task_type in self._pheromones:
                self._pheromones[task_type] *= multiplier
                return True
            return False

    def get_trail_history(
        self,
        task_type: str,
        since: datetime
    ) -> List[Dict[str, Any]]:
        """Get deposit history for a task type."""
        with self._lock:
            since_iso = since.isoformat()
            return [
                h for h in self._history
                if h["task_type"] == task_type and h["timestamp"] >= since_iso
            ]

    def clear(self):
        """Clear all pheromone data (for testing)."""
        with self._lock:
            self._pheromones.clear()
            self._history.clear()
