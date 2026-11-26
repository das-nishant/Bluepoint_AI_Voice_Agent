"""Generate static export artifacts and run the 10-scenario simulation report."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend" / "src"))

from bluepoint.db.database import create_db_and_tables, get_session_factory
from bluepoint.db.seed import seed_initial_data
from bluepoint.services.agent_registry import AgentRegistryService
from bluepoint.simulation.runner import SimulationRunner


def main() -> None:
    exports_dir = ROOT / "exports"
    exports_dir.mkdir(parents=True, exist_ok=True)

    db_url = f"sqlite:///{(ROOT / 'bluepoint.db').as_posix()}"
    create_db_and_tables(db_url)
    session_factory = get_session_factory(db_url)

    with session_factory() as db:
        seed_initial_data(db)
        registry = AgentRegistryService(db)

        agent_json = registry.export_config("v1.2").model_dump(mode="json")
        (exports_dir / "bluepoint_agent_v1.2.json").write_text(
            json.dumps(agent_json, indent=2), encoding="utf-8"
        )

        callkaro_pkg = registry.build_callkaro_package("v1.2").model_dump(mode="json")
        (exports_dir / "callkaro_agent_package_v1.2.json").write_text(
            json.dumps(callkaro_pkg, indent=2), encoding="utf-8"
        )

        report = SimulationRunner(db).run_all("v1.2").model_dump(mode="json")
        (exports_dir / "simulation_report_v1.2.json").write_text(
            json.dumps(report, indent=2), encoding="utf-8"
        )

        print(
            f"Generated exports in {exports_dir}. "
            f"Simulation suite v1.2: {report['passed']}/{report['total']} passed ({report['pass_rate']}%)."
        )


if __name__ == "__main__":
    main()
