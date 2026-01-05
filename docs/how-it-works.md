# How Swarm Queue Works

## The Problem with Priority Queues

Traditional work queues use static priority:

```
Task A: Priority 100 → Always selected first
Task B: Priority 50  → Selected after A
Task C: Priority 10  → Rarely selected
```

This approach has several flaws:

1. **No learning**: Task A might fail 90% of the time, but it's still selected first
2. **No adaptation**: When market conditions change, priorities become stale
3. **No collective intelligence**: Each agent works in isolation

## The Ant Colony Solution

In nature, ants solve complex optimization problems without any central control:

1. **Scout ants** explore randomly
2. When food is found, they **deposit pheromones** on the path
3. Other ants **follow stronger pheromone trails**
4. Successful paths get **reinforced**, unsuccessful ones **evaporate**

This creates **emergent intelligence**: the colony collectively discovers optimal paths.

## The ACO Algorithm

Swarm Queue implements Ant Colony Optimization (ACO):

### Attractiveness Formula

```
A(task) = τ^α × η^β + priority_bonus
```

Where:
- **τ (tau)**: Pheromone level for this task type
- **α (alpha)**: Pheromone importance (default: 1.0)
- **η (eta)**: Heuristic value (agent-task affinity)
- **β (beta)**: Heuristic importance (default: 2.0)
- **priority_bonus**: Small boost from task.priority (max 0.2)

### Selection Process

1. Calculate attractiveness for all available tasks
2. With probability **q₀** (default 80%): Select the most attractive task (EXPLOITATION)
3. With probability **1-q₀** (default 20%): Use roulette wheel selection (EXPLORATION)

### Roulette Wheel Selection

For exploration, tasks are selected probabilistically based on their attractiveness:

```
P(task_i) = A(task_i) / Σ A(all_tasks)
```

A task with 2x attractiveness is 2x more likely to be selected.

### Pheromone Dynamics

**Deposit (after task completion):**
- Success: deposit = min(base_pheromone × 10 × reward, max_pheromone)
- Failure: deposit = min_pheromone (very weak signal)

**Decay (daily maintenance):**
- All pheromones reduced by decay_rate (default: 10%)
- Prevents runaway and allows adaptation

## Agent-Task Affinity

Different agents can specialize:

```python
# Bloodhound agents are great at outreach
bloodhound_affinity = {
    "outreach": 1.0,
    "lead_gen": 1.0,
    "email": 0.9,
    "_default": 0.3
}

# Constructor agents are great at building
constructor_affinity = {
    "build": 1.0,
    "deploy": 1.0,
    "verify": 0.8,
    "_default": 0.3
}
```

The heuristic value (η) comes from this affinity mapping.

## Emergent Behavior

Over time, the swarm exhibits emergent intelligence:

1. **Discovery**: Scout agents (exploration mode) find high-value tasks
2. **Amplification**: Successful tasks accumulate pheromone
3. **Convergence**: Most agents follow strong trails
4. **Adaptation**: Decay allows trails to shift when conditions change

This happens **without any explicit programming** of task value—the swarm learns it collectively.

## Comparison to Other Approaches

| Approach | Learning | Adaptation | Distributed |
|----------|----------|------------|-------------|
| Priority Queue | No | Manual | Yes |
| Round Robin | No | No | Yes |
| ML Ranking | Yes | Slow | Complex |
| **Swarm Queue** | **Yes** | **Real-time** | **Simple** |

## Further Reading

- [Ant Colony Optimization (Wikipedia)](https://en.wikipedia.org/wiki/Ant_colony_optimization_algorithms)
- [Dorigo, M. & Stützle, T. (2004). Ant Colony Optimization](https://mitpress.mit.edu/books/ant-colony-optimization)
