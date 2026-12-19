
"""
Trusted application context for tool execution.

Version: 1.0.0

Actor identity and service instances must be
supplied by the application, not by the LLM.
"""

from contextvars import ContextVar
from contextlib import contextmanager
from dataclasses import dataclass

from services.approval_schemas import ActorContext

from services.case_creation_service import (
    AutomotiveCaseCreationService
)


CONTEXT_VERSION = "1.0.0"


class ApplicationContextError(RuntimeError):
    """Trusted application context unavailable."""


@dataclass(frozen=True)
class ToolApplicationContext:

    actor: ActorContext

    case_creation_service: AutomotiveCaseCreationService


_current_context: ContextVar[
    ToolApplicationContext | None
] = ContextVar(
    "automotive_application_context",
    default=None
)


@contextmanager
def bind_application_context(
    actor: ActorContext,
    case_creation_service: AutomotiveCaseCreationService
):

    if not isinstance(actor, ActorContext):

        raise ApplicationContextError(
            "Invalid actor context."
        )

    context = ToolApplicationContext(
        actor=actor,
        case_creation_service=case_creation_service
    )

    token = _current_context.set(context)

    try:

        yield context

    finally:

        _current_context.reset(token)


def get_application_context() -> ToolApplicationContext:

    context = _current_context.get()

    if context is None:

        raise ApplicationContextError(
            "Trusted application context is required."
        )

    return context
