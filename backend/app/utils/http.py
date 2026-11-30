"""Shared HTTP client settings."""

import httpx

# httpx closes idle connections after 5 s by default, but the gap between voice
# turns is usually longer, so every turn would pay a new TLS handshake.
# Measured from the dev container: median request 168 ms (5 s expiry) vs 125 ms
# (120 s expiry) with 8 s gaps, plus no reconnect spikes (docs/benchmarks.md).
KEEPALIVE = httpx.Limits(max_keepalive_connections=10, keepalive_expiry=120.0)
