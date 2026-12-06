# BDP integration status

No official BDP WebLink REST API contract, licensed sandbox, or pilot reseller
credentials were supplied or found in this repository. Public descriptions
mention licensed WebLink REST API access, but do not establish this project's
authentication, endpoints, order payloads, response semantics, limits, or error
handling. No real API client is implemented; `app/integrations/bdp.py` remains
empty and must not be treated as an integration.

Request from BDP or each restaurant's authorized reseller:

- Official WebLink REST API documentation matching the deployed BDP product
  and version, plus a test endpoint or sandbox.
- Authentication and network access requirements, license/module prerequisites,
  rate limits, timeouts, error codes, and support contact.
- Menu/product read contract and identifiers, pricing/tax semantics, modifiers,
  availability, and update frequency.
- Order create/read/update contract, idempotency behavior, accepted statuses,
  cancellation behavior, and whether writes can be tested without sales impact.
- Three independent restaurant instances/credentials and data-processing
  authorization.

Do not configure the BDP provider against a live POS until these are verified.
