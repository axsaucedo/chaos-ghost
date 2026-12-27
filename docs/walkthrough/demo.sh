#!/bin/sh
# Makes the throwaway projects of the walkthrough: sh docs/walkthrough/demo.sh [FOLDER]
# It makes FOLDER/shop and FOLDER/till, in tmp/demo of this checkout if no folder is given. Older ones of these two are
# replaced, and nothing else in FOLDER is touched.
set -eu
root=$(realpath "$(dirname "$0")/../..")
demo=${1:-$root/tmp/demo}
shop=$demo/shop
rm -rf "$shop" "$demo/till"
# Each step of the walkthrough starts a new record in our own folder. In a folder that was given it may be a user's.
[ $# -gt 0 ] || rm -f "$demo/record.jsonl"
mkdir -p "$shop"

start() { # a repository that uses none of your settings or hooks
    git -C "$1" init -q -b main
    git -C "$1" config user.name Demo
    git -C "$1" config user.email demo@localhost
    git -C "$1" config commit.gpgSign false
    git -C "$1" config core.hooksPath /dev/null
}
day=1
save() { # with a fixed date, so that the commits have the ids that the walkthrough shows
    git -C "$1" add -A
    GIT_AUTHOR_DATE="2026-12-0${day}T12:00:00Z" GIT_COMMITTER_DATE="2026-12-0${day}T12:00:00Z" git -C "$1" commit -q -m "$2"
    day=$((day + 1))
}

# The shop starts with two bugs, and its history fixes them: one with a test, one without.
cat > "$shop/shop.py" <<'END'
"""Prices in cents for a small shop."""


def price(units, each):
    """Ten or more units cost a tenth less."""
    total = units * each
    saved = total // 10 if units > 10 else 0
    if saved > 0:
        total = total - saved
    return total


def shipping(total, express=False):
    """Free from 50.00 on, but never by express."""
    if total > 5000 and not express:
        return 0
    return 1500 if express else 500
END
cat > "$shop/test_shop.py" <<'END'
import unittest

import shop


class Price(unittest.TestCase):
    def test_a_few(self):
        self.assertEqual(shop.price(3, 100), 300)

    def test_many(self):
        self.assertEqual(shop.price(20, 100), 1800)


class Shipping(unittest.TestCase):
    def test_a_small_order_pays(self):
        self.assertEqual(shop.shipping(900), 500)

    def test_a_large_order_is_free(self):
        self.assertEqual(shop.shipping(9000), 0)


class Import(unittest.TestCase):
    def test_the_shop_is_there(self):
        self.assertTrue(shop)
END
printf 'test:\n\t@python3 -m unittest -v\n\n.PHONY: test\n' > "$shop/Makefile"
printf '__pycache__\n' > "$shop/.gitignore"
start "$shop"
save "$shop" 'the shop'

sed -i '' 's/units > 10/units >= 10/' "$shop/shop.py"
sed -i '' 's/shop.price(20, 100), 1800/shop.price(10, 100), 900/' "$shop/test_shop.py"
save "$shop" 'fix: ten units get the discount too'
sed -i '' 's/total > 5000/total >= 5000/' "$shop/shop.py"
save "$shop" 'fix: an order of exactly 50.00 ships for free'

# A branch that adds a feature with half a test.
git -C "$shop" switch -q -c gift-wrap
cat >> "$shop/shop.py" <<'END'


def wrap(items, ribbon=False):
    """A box holds four items."""
    boxes = (items + 3) // 4
    return boxes * 200 + (50 if ribbon else 0)
END
cat >> "$shop/test_shop.py" <<'END'


class Wrap(unittest.TestCase):
    def test_one_box(self):
        self.assertEqual(shop.wrap(4), 200)
END
save "$shop" 'add gift wrap'

# A branch with a test that fails in every second run.
git -C "$shop" switch -q -c flaky main
cat > "$shop/test_clock.py" <<'END'
import os
import tempfile
import unittest


class Clock(unittest.TestCase):
    def test_sometimes(self):
        path = tempfile.gettempdir() + '/runs'
        with open(path, 'a') as f:
            f.write('x')
        self.assertTrue(os.path.getsize(path) % 2)
END
save "$shop" 'add a test that depends on luck'
git -C "$shop" switch -q main

# The same tool on another language.
cp -R "$root/examples/c" "$demo/till"
start "$demo/till"
printf 'test_till\n' > "$demo/till/.gitignore"
save "$demo/till" 'the till'
echo "$shop and $demo/till are ready"
