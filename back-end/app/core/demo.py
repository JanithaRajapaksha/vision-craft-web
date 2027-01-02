"""Centralized demo/test-print helpers and production print queue guards."""
from fastapi import HTTPException, status
from app.modules.printing_3d.models import SlicingJob

DEMO_SLICING_JOB_STATUS = "DEMO_SAMPLE"
SAMPLE_PCB_BOARD_NAME = "Benchmark_50x50mm_SingleLayer"


def is_demo_slicing_job(job: SlicingJob | None) -> bool:
    """Return True if a slicing job originated from a sample/demo test model."""
    if job is None:
        return False
    if job.status == DEMO_SLICING_JOB_STATUS:
        return True
    breakdown = job.pricing_breakdown or {}
    if isinstance(breakdown, dict) and breakdown.get("is_demo") is True:
        return True
    return False


def is_demo_pcb_board(board_name: str | None) -> bool:
    """Return True if a PCB board name corresponds to a built-in benchmark/sample board."""
    if not board_name:
        return False
    normalized = board_name.strip().lower()
    return (
        normalized == SAMPLE_PCB_BOARD_NAME.lower()
        or normalized.startswith("benchmark_50x50mm")
    )


def assert_not_demo_slicing_job_for_production_queue(job: SlicingJob | None) -> None:
    """Prevent demo/test-print slicing jobs from entering the real production print queue."""
    if is_demo_slicing_job(job):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Demo or test-print sample models cannot be added to the production print queue. "
                "Please upload a real STL model to place an order."
            ),
        )


def assert_not_demo_pcb_for_production_queue(board_name: str | None) -> None:
    """Prevent demo/benchmark PCB boards from entering the real production print queue."""
    if is_demo_pcb_board(board_name):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Demo or benchmark sample PCB boards cannot be added to the production print queue. "
                "Please upload real Gerber files to place an order."
            ),
        )
