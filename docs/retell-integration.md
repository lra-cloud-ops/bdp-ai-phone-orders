# Retell AI integration status

Retell's official webhook documentation describes `call_started`, `call_ended`,
`call_analyzed`, transcript updates, and transfer events. It documents the
`X-Retell-Signature` header and the SDK verification helper. This project
implements equivalent signature verification using the exact algorithm in the
official Retell Python SDK source: parse `v=<milliseconds>,d=<hex>`, reject
timestamps outside five minutes, and compare HMAC-SHA256 of raw UTF-8 body plus
timestamp using the API key designated as the Retell webhook key.

Official references:

- [Webhook overview and security](https://docs.retellai.com/features/webhook-overview.md)
- [Official Python SDK webhook verifier](https://github.com/RetellAI/retell-python-sdk/blob/main/src/retell/lib/webhook_auth.py)
- [Webhook event data extraction](https://docs.retellai.com/features/post-call-analysis-consumption.md)

The official overview confirms JSON payloads containing `event` and `call`,
`call.call_id`/`call.agent_id` in call payloads, and the signature header. It
also documents a 10-second timeout, up to three retries, and distinct
deduplication needs for lifecycle, transfer and transcript events. This repo
currently returns 501 after verifying the signature and the generic envelope;
it does not persist events, route agents to restaurants, or create orders.
Keep the endpoint unregistered until durable acceptance and privacy/retention
controls are implemented and tested.

Still required: pilot agent configuration and sample sandbox events; precise
order extraction fields from the actual configured `call_analyzed` analysis;
mapping/order policy for malformed or uncertain extraction; data minimization,
retention, deletion, and at-rest encryption decisions. Do not store transcripts
or recordings by default: Retell says webhook payloads can carry full,
unscrubbed data regardless of retention settings. Return 2xx only after durable
acceptance; Retell retries failed deliveries up to three times.
