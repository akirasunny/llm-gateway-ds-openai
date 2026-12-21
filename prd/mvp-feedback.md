# TA feedback on the first AI engineering assignment

English translation of the TA’s assessment of the submitted gateway.

## Strengths

- Live tests against DeepSeek’s official service succeeded for ordinary, JSON, and streaming calls with both Chat Completions and Responses. The two protocols used different endpoint paths, request structures, and response parsing.
- Both protocols passed a gated streaming test. The client received content before the test released the terminal event. If the connection dropped after output began, the gateway reported failure and did not retry or generate duplicate content.
- Callers could select old and new prompt template versions separately, and missing items produced explicit errors. Controlled tests confirmed per-model rate limiting, HTTP 429 responses, and recovery after the rate-limit window expired.
- Input, output, cached, and reasoning token usage could be looked up alongside latency to the first content token. Failed calls also had records. All 28 bundled offline tests passed, and the verification script reported deliberately injected failures.

## Shortcomings

- Non-streaming structured Chat Completions ignored the finish reason. When the upstream service indicated that a length limit had truncated generation, the gateway still reported success if the body happened to contain valid JSON.
- When the upstream service rejected a structured format with HTTP 400, the gateway returned its standard error body but changed the status to HTTP 502. Clients lost the explicit indication that the request was invalid.
- Local schema references were checked only for a fragment prefix. A reference to a missing definition reached the model first, and the gateway then misreported the local validation exception as an upstream error.
- Positive jitter could push exponential backoff above the grading rubric’s upper bound. In testing, base waits of 0.25 and 0.5 seconds reached 0.3125 and 0.625 seconds, respectively.

## Suggested improvements

- Check the finish reason before returning structured success. Add a regression case with parseable JSON and `finish_reason=length` and verify that it produces an explicit failure.
- Preserve an appropriate HTTP status and a consistent gateway error code for non-retryable upstream 4xx responses, including unsupported formats. Simulate an upstream 400 and verify that the gateway calls the provider exactly once and returns a 4xx to the client.
- Resolve local schema references before requesting model output. Compare a valid reference with a dangling one. The first should pass and the second should produce a clear request-validation error.
- Keep jitter within the exponential backoff ceiling and retain the current attempt budget. Fix the random value in tests to verify the upper bound on each wait, and confirm that a third attempt still succeeds after two failures.
