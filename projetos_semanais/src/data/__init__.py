"""Data loading utilities for VRP instances."""

from .parser import read_vrp_with_sol, read_vrp_instance, ProblemInstance

__all__ = ["read_vrp_with_sol", "read_vrp_instance", "ProblemInstance"]
