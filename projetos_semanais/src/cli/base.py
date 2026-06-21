"""
Shared CLI utilities and base classes for algorithm entry points.

This module provides common functionality used by all main_*.py scripts,
reducing code duplication and ensuring consistent behavior.
"""

import os
import csv
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any, Optional


def get_vrp_instances(instance_dir: str) -> List[tuple]:
    """
    Discover all .vrp files in instance directory and their solutions.
    
    Args:
        instance_dir: Directory containing .vrp and .sol files
        
    Returns:
        List of (vrp_file, sol_file) tuples
    """
    instances = []
    path = Path(instance_dir)
    
    for vrp_file in sorted(path.glob("*.vrp")):
        sol_file = vrp_file.with_suffix(".sol")
        if sol_file.exists():
            instances.append((str(vrp_file), str(sol_file)))
    
    return instances


def setup_output_directory(base_dir: str = "solutions") -> str:
    """
    Create and setup output directory with timestamp.
    
    Args:
        base_dir: Base directory for solutions
        
    Returns:
        Path to output directory
    """
    output_dir = Path(base_dir) / datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir.mkdir(parents=True, exist_ok=True)
    return str(output_dir)


def write_csv_results(
    results: List[Dict[str, Any]],
    filename: str,
    fieldnames: Optional[List[str]] = None
) -> None:
    """
    Write algorithm results to CSV file.
    
    Args:
        results: List of result dictionaries
        filename: Output filename
        fieldnames: CSV column names (auto-detected if None)
    """
    if not results:
        return
    
    if fieldnames is None:
        fieldnames = list(results[0].keys())
    
    with open(filename, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, delimiter=";")
        writer.writeheader()
        writer.writerows(results)


def format_results_table(
    results: List[Dict[str, Any]],
    key_order: Optional[List[str]] = None
) -> str:
    """
    Format results as ASCII table.
    
    Args:
        results: List of result dictionaries
        key_order: Order of keys to display
        
    Returns:
        Formatted table string
    """
    if not results:
        return "No results"
    
    if key_order is None:
        key_order = list(results[0].keys())
    
    # Calculate column widths
    widths = {k: len(str(k)) for k in key_order}
    for row in results:
        for k in key_order:
            widths[k] = max(widths[k], len(str(row.get(k, ""))))
    
    # Build header
    lines = []
    header = " | ".join(f"{k:^{widths[k]}}" for k in key_order)
    lines.append(header)
    lines.append("-" * len(header))
    
    # Build rows
    for row in results:
        line = " | ".join(f"{str(row.get(k, '')):<{widths[k]}}" for k in key_order)
        lines.append(line)
    
    return "\n".join(lines)
