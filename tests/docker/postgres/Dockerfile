# Database of the load tests. Roundcube's sessions live in its database; with
# 100 users at the same time SQLite, which the other tests use, is the wrong
# tool (Roundcube 1.4.15 answered "database is locked", measured 29.11.2026).
FROM postgres:17-alpine@sha256:f9cf3e1f0066f0eb0c48707d864f0ac5941e9ff454a072077d97a4d278d07d73
