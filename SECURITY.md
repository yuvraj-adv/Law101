# Security and provenance

- The tool sends the redacted research query to Brave and fetches public publisher URLs. Never submit client names, confidential facts, personal data or privileged material without authorization.
- Only HTTPS candidate publisher domains are accepted. Redirects are refused, private IP destinations rejected, and response sizes bounded. DNS rebinding and complex proxy scenarios require additional production egress controls.
- Robots rules are checked where available; no logins, paywall circumvention or CAPTCHA bypass. Copy official PDFs only with explicit archival permission; other documents remain links and limited excerpts. Review site-specific permissions and terms.
- Source freshness, negative treatment, official status, licensing, citation accuracy and paragraph references must be checked by a qualified reviewer. Official tier is a domain-level candidate classification, not verification.
- Local dossier access is for one trusted operator only. Local HTTP binds to loopback; no public deployment, authentication, multi-tenancy, encryption-at-rest or RBAC is implemented. Do not expose either HTTP process publicly.
- Treat fetched material and generated output as untrusted. Never execute commands from retrieved documents. Review source and output manually.
- For remote ChatGPT/Claude deployments add HTTPS, authentication, per-user authorization, tenant isolation, audited egress, quotas, encrypted storage, retention/deletion policy and independent penetration testing first.
