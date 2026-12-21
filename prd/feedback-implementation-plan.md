# Gateway iteration plan

The [MVP feedback](MVP-feedback.md) identifies four observable failures at different points in a request. The phases below follow a request from input validation through provider completion, error handling, and retry scheduling. Each phase can land and be verified independently. The proposed API decisions are HTTP 422 for an invalid local schema, HTTP 400 for an upstream format rejection, and a terminal HTTP 502 for incomplete upstream structured output.

## Phase 1 — Resolve local schema references before dispatch

**Change.** Extend `SchemaSpec.valid_schema` in `gateway/models.py`. It currently checks Draft 2020-12 schema syntax and accepts reference strings beginning with `#`. Check that references in schema-bearing locations resolve to schemas within the submitted document, including references inside unused definitions. Use Draft 2020-12 resolution rules for local pointers, anchors, resource scope, and the initial target of a local `$dynamicRef`. Inspect each schema location once so recursive definitions terminate. Keep external retrieval disabled. Route a missing target through the existing request-validation handler.

**Blast radius.** Both protocol adapters receive the same validated request model. An invalid schema will now fail before a rate-limit slot or provider attempt is consumed. The existing HTTP 422 envelope, request ID, and empty attempt trace in `gateway/main.py` provide the client and observability contracts. Instance validation of returned JSON still belongs in `gateway/services/structured.py`.

**Acceptance.** In `tests/test_gateway.py`, POST a schema referencing `#/$defs/answer` and confirm that matching model output succeeds. Remove just that definition and assert HTTP 422, `invalid_request`, a trace with the response’s request ID and zero attempts, and zero primary and backup calls. Cover escaped pointer tokens and a recursive local definition. Retain the external-reference rejection test.

## Phase 2 — Require a completed structured Chat result

**Change.** `ChatCompletionsProvider.complete` in `gateway/providers.py` discards the selected choice’s finish reason. Carry its completion outcome on the internal `Result` so `Gateway.execute` in `gateway/services/gateway.py` can record usage first. For a structured Chat request, require a normal `stop` before parsing the body or marking the attempt successful. Return the existing non-retryable `invalid_structured_output` code with a message explaining truncation for `length`.

**Blast radius.** Both Chat structured modes use this path. Scope the check to them so plain Chat keeps its current length-limit behavior. Responses already checks its own top-level completion status. Internal result construction in the Responses adapter and test doubles must remain compatible. The SSE event contract is outside this change.

**Acceptance.** Use the mocked wire response in `tests/test_providers.py` and the gateway API harness in `tests/test_gateway.py`. Return the same valid JSON object with `stop` and with `length` for both structured modes. Expect parsed success for `stop`. For `length`, require HTTP 502, the structured-output error code, one failed primary attempt with reported usage, and zero backup calls. Keep malformed JSON and schema mismatch cases passing.

## Phase 3 — Preserve actionable upstream client errors

**Change.** `normalize` in `gateway/core/errors.py` computes retryability but omits the status when constructing a `GatewayError`, which defaults to 502. Map upstream request errors such as 400 and 422 to their corresponding client status. Retain the existing sanitized `upstream_error` code and standard envelope. Classify by status so behavior does not depend on provider-specific error prose. Keep provider credential failures classified as gateway-side errors and 408/429 on their existing retry path.

**Blast radius.** Normalization is shared by both adapters and by streaming and non-streaming execution. An error before the first stream event can set the HTTP status. After a delta, the existing terminal failure event carries the error. Local validation, authentication, and model rate limiting already have independent status mappings.

**Acceptance.** Send a structured request to `POST /v1/llm` against a mock SDK transport that rejects the format with HTTP 400. Assert HTTP 400, a sanitized `error.code` of `upstream_error`, and a request ID matching the failed trace. Count one upstream call and zero backup calls. Exercise 422 as the second mapped status and retain controls for retryable upstream failures and local HTTP 429.

## Phase 4 — Bound jitter and preserve the attempt budget

**Change.** In `gateway/core/retry.py`, sample a multiplier in the proposed range 0.75–1.0 for the exponential delay. With the default base of 0.25 seconds, the three computed waits per model are capped at 0.25, 0.5, and 1 second. The ceiling applies to the locally computed backoff. `Gateway.execute` separately honors a larger upstream `Retry-After` within the overall deadline.

**Blast radius.** Every retryable failure on either model uses this helper, including stream setup failures before the first delta. Only sleep duration needs to change. Preserve four attempts per model, up to eight with fallback, per-attempt rate limiting, and the guard against restarting after streamed content.

**Acceptance.** Update `test_exponential_backoff` in `tests/test_gateway.py`. Its current random stub always returns 1 and would pass even with the faulty range. Make the stub return the upper endpoint it actually receives and assert the three observed sleeps equal the ceilings. Repeat with the lower endpoint to verify the jitter range. In a separate scenario, inject two retryable failures followed by success. Assert two bounded sleeps, three primary calls, and zero backup calls. Keep the fallback and exhaustion tests, and verify that a larger numeric `Retry-After` still takes precedence.

## Iteration exit criteria

Run `.venv/bin/python scripts/validate_gateway.py --skip-live` after the four phases to exercise the complete offline suite, including the new regression pairs. The MVP’s 28 passing tests are the submission baseline. The iteration passes when those behaviors and the new status, attempt-count, trace, and timing assertions all pass. Deterministic provider mocks supply the failure conditions, so verification does not depend on a live provider truncating a particular response or rejecting a particular schema.
