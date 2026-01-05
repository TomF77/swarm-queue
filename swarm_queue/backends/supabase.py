"""
SupabaseBackend - Production-ready Supabase/PostgreSQL storage.

Requires:
    pip install swarm-queue[supabase]

Features:
- Persistent storage across restarts
- Multi-agent support (distributed swarms)
- Real-time pheromone synchronization
- SQL-based analytics

Table Schema (create in Supabase):
```sql
CREATE TABLE swarm_pheromones (
    id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
    task_type TEXT NOT NULL,
    pheromone_strength FLOAT DEFAULT 0.1,
    agent_id TEXT,
    task_id TEXT,
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX idx_pheromones_task_type ON swarm_pheromones(task_type);
CREATE INDEX idx_pheromones_created_at ON swarm_pheromones(created_at);
```
"""

from typing import Dict, List, Any, Optional
from datetime import datetime

try:
    from supabase import create_client, Client
    SUPABASE_AVAILABLE = True
except ImportError:
    SUPABASE_AVAILABLE = False


class SupabaseBackend:
    """
    Supabase-backed pheromone storage for distributed swarms.

    Example:
        >>> backend = SupabaseBackend(
        ...     url="https://xxx.supabase.co",
        ...     key="your-service-role-key",
        ...     table="swarm_pheromones"
        ... )
        >>> agent = SwarmAgent("worker_1", backend=backend)
    """

    def __init__(
        self,
        url: str,
        key: str,
        table: str = "swarm_pheromones"
    ):
        """
        Initialize Supabase backend.

        Args:
            url: Supabase project URL
            key: Supabase service role key (for write access)
            table: Table name for pheromone storage
        """
        if not SUPABASE_AVAILABLE:
            raise ImportError(
                "Supabase not installed. Run: pip install swarm-queue[supabase]"
            )

        self.client: Client = create_client(url, key)
        self.table = table

    def get_pheromones(self, task_types: List[str]) -> Dict[str, float]:
        """Get current pheromone levels for task types."""
        if not task_types:
            return {}

        try:
            # Get max pheromone for each task type
            result = self.client.table(self.table)\
                .select("task_type, pheromone_strength")\
                .in_("task_type", task_types)\
                .execute()

            # Aggregate by task type (use max)
            pheromones = {}
            for row in result.data:
                task_type = row["task_type"]
                strength = row["pheromone_strength"]
                pheromones[task_type] = max(pheromones.get(task_type, 0), strength)

            return pheromones
        except Exception as e:
            print(f"[SupabaseBackend] Error getting pheromones: {e}")
            return {}

    def deposit_pheromone(
        self,
        task_type: str,
        amount: float,
        agent_id: str,
        task_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ):
        """Deposit pheromone for a task type."""
        try:
            self.client.table(self.table).insert({
                "task_type": task_type,
                "pheromone_strength": amount,
                "agent_id": agent_id,
                "task_id": task_id,
                "metadata": metadata or {},
                "created_at": datetime.utcnow().isoformat()
            }).execute()
        except Exception as e:
            print(f"[SupabaseBackend] Error depositing pheromone: {e}")

    def decay_pheromones(self, rate: float) -> int:
        """
        Apply decay to all pheromones using SQL update.

        Note: This requires a stored procedure or multiple queries.
        For simplicity, we fetch all and update individually.
        """
        try:
            # Get all pheromones
            result = self.client.table(self.table)\
                .select("id, pheromone_strength")\
                .gt("pheromone_strength", 0)\
                .execute()

            affected = 0
            for row in result.data:
                new_strength = row["pheromone_strength"] * (1 - rate)
                if new_strength < 0.001:
                    # Delete very weak pheromones
                    self.client.table(self.table)\
                        .delete()\
                        .eq("id", row["id"])\
                        .execute()
                else:
                    # Update with decayed value
                    self.client.table(self.table)\
                        .update({"pheromone_strength": new_strength})\
                        .eq("id", row["id"])\
                        .execute()
                affected += 1

            return affected
        except Exception as e:
            print(f"[SupabaseBackend] Error decaying pheromones: {e}")
            return 0

    def get_pheromone_stats(self) -> Dict[str, Any]:
        """Get statistics about current pheromone levels."""
        try:
            result = self.client.table(self.table)\
                .select("task_type, pheromone_strength")\
                .execute()

            if not result.data:
                return {
                    "total_trails": 0,
                    "by_task_type": {},
                    "strongest_type": None,
                    "weakest_type": None
                }

            # Aggregate by task type
            by_type: Dict[str, Dict] = {}
            for row in result.data:
                task_type = row["task_type"]
                strength = row["pheromone_strength"]
                if task_type not in by_type:
                    by_type[task_type] = {"count": 0, "total": 0, "max": 0}
                by_type[task_type]["count"] += 1
                by_type[task_type]["total"] += strength
                by_type[task_type]["max"] = max(by_type[task_type]["max"], strength)

            # Calculate averages
            for task_type in by_type:
                by_type[task_type]["avg"] = by_type[task_type]["total"] / by_type[task_type]["count"]

            # Find strongest/weakest
            sorted_types = sorted(by_type.items(), key=lambda x: x[1]["max"], reverse=True)

            return {
                "total_trails": len(result.data),
                "by_task_type": by_type,
                "strongest_type": sorted_types[0][0] if sorted_types else None,
                "weakest_type": sorted_types[-1][0] if sorted_types else None
            }
        except Exception as e:
            print(f"[SupabaseBackend] Error getting stats: {e}")
            return {"error": str(e)}

    def reset_task_type(self, task_type: str) -> bool:
        """Reset pheromones for a task type."""
        try:
            self.client.table(self.table)\
                .delete()\
                .eq("task_type", task_type)\
                .execute()
            return True
        except Exception as e:
            print(f"[SupabaseBackend] Error resetting: {e}")
            return False

    def boost_task_type(self, task_type: str, multiplier: float) -> bool:
        """Boost pheromones for a task type."""
        try:
            # Get current pheromones
            result = self.client.table(self.table)\
                .select("id, pheromone_strength")\
                .eq("task_type", task_type)\
                .execute()

            for row in result.data:
                new_strength = row["pheromone_strength"] * multiplier
                self.client.table(self.table)\
                    .update({"pheromone_strength": new_strength})\
                    .eq("id", row["id"])\
                    .execute()

            return True
        except Exception as e:
            print(f"[SupabaseBackend] Error boosting: {e}")
            return False

    def get_trail_history(
        self,
        task_type: str,
        since: datetime
    ) -> List[Dict[str, Any]]:
        """Get deposit history for a task type."""
        try:
            result = self.client.table(self.table)\
                .select("*")\
                .eq("task_type", task_type)\
                .gte("created_at", since.isoformat())\
                .order("created_at", desc=True)\
                .execute()
            return result.data
        except Exception as e:
            print(f"[SupabaseBackend] Error getting history: {e}")
            return []
