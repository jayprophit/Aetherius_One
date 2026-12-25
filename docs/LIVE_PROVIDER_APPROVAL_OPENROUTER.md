# Live provider acceptance package — OpenRouter free model

Permanent approval identifier: `APR-OPENROUTER-FREE-0001`

- Provider: `openrouter-free`
- Verified model: `google/gemma-4-26b-a4b-it:free` (verified 2026-12-21 from public models API; prompt/completion pricing `0`; context 262,144)
- Endpoint: `https://openrouter.ai/api/v1/chat/completions`
- Allowed network destination: `openrouter.ai:443` HTTPS only
- Credential reference: `OPENROUTER_API_KEY` (Keychain secret; never printed)
- Synthetic input: `Reply exactly AETHERIUS_OK`
- Request digest: `sha256:a56f7399ddcd74f61f76c2641fd5e172c08221f12e4aa31ab1c176665012263d`
- Max input estimate: 30 tokens; max output: 32 tokens; max requests: 1
- Max financial cost: **$0.00**; paid fallback forbidden
- Timeout: 30s; expected output contains `AETHERIUS_OK`
- Settlement: ProviderGate reserve/consume/dispatch/settle once; zero-cost model; conservative uncertain on failure
- Cleanup: ephemeral request/response; no secrets persisted

This package is **not executed** and **not approved**. Owner approval must bind to the publication manifest digest for the batch containing this file; Pi will not generate or impersonate approval.
