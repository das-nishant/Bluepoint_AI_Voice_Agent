"""Simulation suite and scenario runner for PRD Section 12.1 (TC-01..TC-10)."""

from .runner import SimulationReport, SimulationRunner
from .scenarios import SCENARIOS, ScenarioSpec

__all__ = ["SCENARIOS", "ScenarioSpec", "SimulationReport", "SimulationRunner"]
