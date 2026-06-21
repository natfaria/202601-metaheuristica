"""
Metaheuristic Algorithms for Vehicle Routing Problems (VRP)

This package provides implementations of various metaheuristic algorithms
optimized for solving Capacitated Vehicle Routing Problem (CVRP) instances.

Main components:
- core: Problem and Solution data structures
- data: Instance loading and parsing
- algorithms: Metaheuristic implementations
- operators: Local search and destruction/repair operators
- genetics: Genetic algorithm specific operators
- cli: Command-line interfaces for each algorithm
"""

__version__ = "2026.1.0"
__author__ = "Natalia"

from .core import Solution
from .data import read_vrp_with_sol, ProblemInstance

__all__ = [
    "Solution",
    "ProblemInstance",
    "read_vrp_with_sol",
]
