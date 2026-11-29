.PHONY: test test-16 test-14 test-cache test-all test-load test-load-all release

# Roundcube 1.7.7
test:
	./run-tests.sh

# Roundcube 1.6.22
test-16:
	RC_TAG=1.6.22-apache ./run-tests.sh

# Roundcube 1.4.15 (PHP 7.4)
test-14:
	RC_TAG=1.4.15-apache ./run-tests.sh

# Roundcube 1.7.7 with messages_cache
test-cache:
	MESSAGES_CACHE=1 ./run-tests.sh

# all four acceptance runs, each one runs even if a previous one failed
test-all:
	@rc=0; \
	./run-tests.sh || rc=1; \
	RC_TAG=1.6.22-apache ./run-tests.sh || rc=1; \
	RC_TAG=1.4.15-apache ./run-tests.sh || rc=1; \
	MESSAGES_CACHE=1 ./run-tests.sh || rc=1; \
	exit $$rc

# load tests: 100 users at the same time, Roundcube 1.7.7
test-load:
	LOAD=1 ./run-tests.sh

# the load tests against all three Roundcube versions
test-load-all:
	@rc=0; \
	LOAD=1 ./run-tests.sh || rc=1; \
	LOAD=1 RC_TAG=1.6.22-apache ./run-tests.sh || rc=1; \
	LOAD=1 RC_TAG=1.4.15-apache ./run-tests.sh || rc=1; \
	exit $$rc

release:
	./release.sh
