"""OpenTelemetry spans across agent / tool / retrieval / LLM steps."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    ConsoleSpanExporter,
    SimpleSpanProcessor,
    SpanExporter,
    SpanExportResult,
)
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import Tracer

_configured = False
_memory_exporter: InMemorySpanExporter | None = None


class _NoopExporter(SpanExporter):
    def export(self, spans) -> SpanExportResult:  # type: ignore[no-untyped-def]
        return SpanExportResult.SUCCESS

    def shutdown(self) -> None:
        return None


def configure_tracing(
    *,
    enabled: bool = True,
    exporter: str = "console",
    endpoint: str | None = None,
    service_name: str = "enterprise-agent-runtime",
    force: bool = False,
) -> InMemorySpanExporter | None:
    """Idempotent tracer provider setup. Returns in-memory exporter when selected."""
    global _configured, _memory_exporter
    if _configured and not force:
        return _memory_exporter
    resource = Resource.create({"service.name": service_name})
    provider = TracerProvider(resource=resource)
    _memory_exporter = None
    if not enabled or exporter == "none":
        provider.add_span_processor(SimpleSpanProcessor(_NoopExporter()))
    elif exporter == "memory":
        _memory_exporter = InMemorySpanExporter()
        provider.add_span_processor(SimpleSpanProcessor(_memory_exporter))
    elif exporter == "otlp":
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

        provider.add_span_processor(
            BatchSpanProcessor(
                OTLPSpanExporter(endpoint=endpoint) if endpoint else OTLPSpanExporter()
            )
        )
    else:
        provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
    trace.set_tracer_provider(provider)
    _configured = True
    return _memory_exporter


def get_tracer() -> Tracer:
    return trace.get_tracer("enterprise_agent_runtime")


@contextmanager
def traced(name: str, attributes: dict[str, Any] | None = None) -> Iterator[Any]:
    tracer = get_tracer()
    with tracer.start_as_current_span(name) as span:
        if attributes:
            for key, value in attributes.items():
                if value is not None:
                    span.set_attribute(key, value)
        yield span
