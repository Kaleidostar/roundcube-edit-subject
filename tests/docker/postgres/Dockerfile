# Database of the load tests. Roundcube's sessions live in its database; with
# 100 users at the same time SQLite, which the other tests use, is the wrong
# tool (Roundcube 1.4.15 answered "database is locked", measured 29.11.2026).
FROM postgres:17-alpine@sha256:84962f84a57fd2e6333de040999ad81cb6497e10bbf428579955fec06c5db325
