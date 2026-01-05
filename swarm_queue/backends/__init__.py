"""
Swarm Queue Backends

Available backends:
- InMemoryBackend: Simple in-memory storage for testing
- SupabaseBackend: Production-ready Supabase/PostgreSQL storage

Usage:
    from swarm_queue.backends.memory import InMemoryBackend
    from swarm_queue.backends.supabase import SupabaseBackend
"""

from .memory import InMemoryBackend

__all__ = ["InMemoryBackend"]

# Conditional import for optional Supabase backend
try:
    from .supabase import SupabaseBackend
    __all__.append("SupabaseBackend")
except ImportError:
    pass  # Supabase not installed
