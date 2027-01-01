"""Send traces to a collector if one is configured, and do nothing otherwise.

A trace is one request's story: a list of timed steps ("spans"), across every service it
touched. Set OTEL_EXPORTER_OTLP_ENDPOINT to turn it on.
"""

import os

from opentelemetry import trace

if os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT"):
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider = TracerProvider(resource=Resource.create({"service.name": "replica"}))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(provider)

tracer = trace.get_tracer("fleet")
