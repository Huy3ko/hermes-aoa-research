"""Lease limit types."""
from dataclasses import dataclass


@dataclass(frozen=True)
class LeaseLimit:
    scope: str
    scope_version: int
    max_parallel: int
    reason: str = ""

    def is_valid_for(self, scope_version: int) -> bool:
        return self.scope_version == scope_version

    def describe(self) -> str:
        return f"{self.scope}@{self.scope_version}: {self.max_parallel} ({self.reason})"
