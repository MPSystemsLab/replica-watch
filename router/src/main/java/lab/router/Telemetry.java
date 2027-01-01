package lab.router;

import io.micrometer.core.instrument.Gauge;
import io.micrometer.core.instrument.Timer;
import io.micrometer.prometheusmetrics.PrometheusConfig;
import io.micrometer.prometheusmetrics.PrometheusMeterRegistry;
import io.opentelemetry.api.OpenTelemetry;
import io.opentelemetry.api.common.AttributeKey;
import io.opentelemetry.api.common.Attributes;
import io.opentelemetry.api.trace.Span;
import io.opentelemetry.api.trace.propagation.W3CTraceContextPropagator;
import io.opentelemetry.context.Context;
import io.opentelemetry.context.propagation.ContextPropagators;
import io.opentelemetry.exporter.otlp.http.trace.OtlpHttpSpanExporter;
import io.opentelemetry.sdk.OpenTelemetrySdk;
import io.opentelemetry.sdk.resources.Resource;
import io.opentelemetry.sdk.trace.SdkTracerProvider;
import io.opentelemetry.sdk.trace.export.BatchSpanProcessor;
import java.net.http.HttpRequest;
import java.time.Duration;

/**
 * Metrics count things over all requests ("how many failed?"). Traces tell the story of a single
 * request ("where did this one spend its time?").
 */
final class Telemetry {
  private final PrometheusMeterRegistry metrics =
      new PrometheusMeterRegistry(PrometheusConfig.DEFAULT);
  private final OpenTelemetry traces;

  Telemetry(ReplicaPool pool, String traceCollector) {
    Gauge.builder("router_queue_length", pool, ReplicaPool::waiting).register(metrics);
    Gauge.builder("router_in_flight", pool, ReplicaPool::inFlight).register(metrics);
    Gauge.builder("router_replicas_ready", pool, ReplicaPool::readyCount).register(metrics);
    traces = traceCollector == null ? OpenTelemetry.noop() : sendTracesTo(traceCollector);
  }

  private static OpenTelemetry sendTracesTo(String collector) {
    var exporter =
        OtlpHttpSpanExporter.builder().setEndpoint(collector + "/v1/traces").build();
    var name = Attributes.of(AttributeKey.stringKey("service.name"), "router");
    return OpenTelemetrySdk.builder()
        .setTracerProvider(
            SdkTracerProvider.builder()
                .setResource(Resource.getDefault().merge(Resource.create(name)))
                .addSpanProcessor(BatchSpanProcessor.builder(exporter).build())
                .build())
        .setPropagators(ContextPropagators.create(W3CTraceContextPropagator.getInstance()))
        .build();
  }

  /** Start a timed step. It belongs to whichever step is current on this thread. */
  Span span(String name) {
    return traces.getTracer("router").spanBuilder(name).startSpan();
  }

  /** Tell the replica which trace it is part of, so that its steps join ours. */
  void addTraceHeaders(HttpRequest.Builder request) {
    traces
        .getPropagators()
        .getTextMapPropagator()
        .inject(Context.current(), request, HttpRequest.Builder::header);
  }

  void requestFinished(int status, long nanos) {
    Timer.builder("router_request")
        .tag("status", String.valueOf(status))
        // Buckets, so Prometheus can work out percentiles. 250 ms is the promise.
        .serviceLevelObjectives(
            Duration.ofMillis(10),
            Duration.ofMillis(20),
            Duration.ofMillis(30),
            Duration.ofMillis(50),
            Duration.ofMillis(100),
            Duration.ofMillis(150),
            Duration.ofMillis(250),
            Duration.ofMillis(500),
            Duration.ofMillis(1000))
        .register(metrics)
        .record(Duration.ofNanos(nanos));
  }

  void attemptFinished(String result) {
    metrics.counter("router_attempts", "result", result).increment();
  }

  void retry(boolean allowed) {
    metrics.counter("router_retries", "allowed", String.valueOf(allowed)).increment();
  }

  String scrape() {
    return metrics.scrape();
  }
}
