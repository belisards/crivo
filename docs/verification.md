# Core separation verification — 0.3

The core runs without the private application installed. It creates review tables
only, exposes no login/admin/enrollment routes, and binds only to loopback.
Its only built-in search provider is OpenAlex. Core CI uses no credentials and
never makes live API calls.

Unit coverage includes preserved snapshots and decisions, deduplication, API
validation, OpenAlex normalization/pagination, bounded retries, credential
exclusion, zero-result provenance and refusal of incomplete imports. Browser
checks cover review workflows and the named-query search interface.

The separate instance integration suite verifies account policy on top of this
same core HTTP class and Store. Application tests and assets are not shipped in
the core wheel. No deployment is part of this change.
