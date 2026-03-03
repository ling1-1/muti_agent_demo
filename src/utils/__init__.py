"""Utility modules for the multi-agent system."""

from src.utils.error_collector import (
    ErrorCollector,
    get_error_collector,
    init_error_collector,
    log_error,
    log_warning,
    log_critical,
)

__all__ = [
    "ErrorCollector",
    "get_error_collector",
    "init_error_collector",
    "log_error",
    "log_warning",
    "log_critical",
]