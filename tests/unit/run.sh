#!/bin/sh
# Runs inside the phpunit containers: syntax check of every PHP file of the
# plugin with the container's PHP version, then the unit tests. The syntax
# check also fails on anything PHP reports while compiling a file (PHP 7.4
# only warns about a method signature that does not fit its parent).
set -u

cd /src || exit 1
echo "== $(php -r 'echo "PHP ", PHP_VERSION;')"

lint_failed=0
for f in edit_subject.php lib/*.php localization/*.inc config.inc.php.dist; do
    [ -e "$f" ] || continue
    out=$(php -d error_reporting=-1 -d display_errors=1 -l "$f" 2>&1)
    if [ "$?" -ne 0 ] || [ "$out" != "No syntax errors detected in $f" ]; then
        echo "$out"
        lint_failed=1
    fi
done
if [ "$lint_failed" -ne 0 ]; then
    echo "Syntaxprüfung fehlgeschlagen"
    exit 1
fi
echo "Syntaxprüfung: ok"

# PHPUnit 9 (the newest for PHP 7.4) has its own configuration format
config=tests/unit/phpunit.xml
case "$(phpunit --version)" in
    "PHPUnit 9."*) config=tests/unit/phpunit9.xml ;;
esac

exec phpunit --configuration "$config" --do-not-cache-result "$@"
