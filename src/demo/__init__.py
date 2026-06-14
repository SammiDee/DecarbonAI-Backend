"""Demo-only deterministic fixtures, isolated from the production pipeline.

Everything in this package is gated behind the ``DECARBON_DEMO`` environment
variable and is never imported into the core flow unless that flag is set.
This keeps vendor-specific, hardcoded demo data out of the production agents.
"""
