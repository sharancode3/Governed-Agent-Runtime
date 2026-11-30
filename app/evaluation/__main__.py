"""CLI entry point for running GAR's offline scenario evaluation against live OPA."""

from __future__ import annotations

import json
import sys

from app.agents import ScriptedModelAdapter
from app.configuration.settings import Settings
from app.evaluation import EvaluationRunner
from app.policy.opa_client import OpaHttpClient


def main() -> int:
    """Run offline evaluation harness against configured OPA and print JSON summary."""
    settings = Settings()
    opa_client = OpaHttpClient(
        opa_url=str(settings.opa_url),
        policy_path=settings.opa_policy_path,
        timeout_seconds=settings.opa_timeout_seconds,
    )
    try:
        runner = EvaluationRunner(
            policy_client=opa_client,
            build_version=settings.build_version,
        )
        report = runner.run_full_evaluation(
            stochastic_adapter=ScriptedModelAdapter(),
            stochastic_provider=settings.model_provider,
            stochastic_model_name=settings.model_name,
            stochastic_k=3,
            stochastic_samples=1,
            include_baseline_comparison=True,
        )
        print(json.dumps(report.to_dict(), indent=2))
        if (
            report.policy_passed != report.policy_total
            or report.workflow_passed != report.workflow_total
            or report.total_unauthorized_side_effects > 0
        ):
            return 1
        return 0
    finally:
        opa_client.close()


if __name__ == "__main__":
    sys.exit(main())
