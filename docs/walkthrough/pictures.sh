#!/bin/sh
# Takes every picture of WALKTHROUGH.md again, from real runs, in about eight minutes: sh docs/walkthrough/pictures.sh
# Run it from the top folder. It makes the demo projects new and goes through the tour in its order.
set -eu
here=docs/walkthrough
shop=tmp/demo/shop
plant="python3 -m fault_planter tmp/demo/shop --record tmp/demo/record.jsonl"
shot() { # NAME, then what render.py takes. The text of the screen stays beside the demo.
    name=$1
    shift
    echo "$(date +%T) $name"
    python3 $here/render.py $here/$name.svg "$@" > tmp/demo/$name.txt
}
sh $here/demo.sh

shot 01-look 'make -s look' --to 'missed string_to_string'
shot 02-look-in-a-pane --pane --from '╭' --to 'missed func.go' 'make -s look'
shot 03-live --until '12 of 21 caught' "$plant"
cp tmp/demo/record.jsonl tmp/demo/first.jsonl
shot 04-report --from '╭' --to 'not noticed' "$plant"
shot 05-checks --from 'commands:' "$plant"
cp tmp/demo/first.jsonl tmp/demo/record.jsonl

shot 06-past-bugs --from '╭' --to 'commands:' "$plant --count 0 --past 5"

cat >> $shop/test_shop.py <<'END'


class Edge(unittest.TestCase):
    def test_exactly_50_00_ships_for_free(self):
        self.assertEqual(shop.shipping(5000), 0)
END
shot 07-closed --from '╭' "$plant"
git -C $shop commit -q -a -m 'test the edge of free shipping'

git -C $shop switch -q gift-wrap
shot 08-branch --from '╭' --to 'checks:' "$plant --since main"
git -C $shop switch -q main

shot 09-seed "$plant --past 0 --seed 7 --budget 20s | grep -A 2 caught"
shot 10-same-seed "$plant --past 0 --seed 7 --count 4 --json | grep '\"id\"'; echo; $plant --past 0 --seed 7 --count 4 --json | grep '\"id\"'"

mkdir -p $shop/.fault-planter
echo '96a54e6a0dd7 taking off nothing changes nothing' > $shop/.fault-planter/harmless.txt
git -C $shop add .fault-planter
git -C $shop commit -q -m 'mark a harmless fault'
shot 11-harmless --from '╭' --to 'commands:' "$plant --past 0"

git -C $shop switch -q flaky
shot 12-flaky --from 'flaky check' --to 'commands:' "$plant --past 0 --count 4"
git -C $shop switch -q main

shot 13-contained "$plant --past 0 --count 1 --check 'touch $PWD/$shop/HACKED && echo it got out; make test' > tmp/demo/out.txt; ls $shop; git -C $shop status"
shot 14-json "$plant --past 0 --count 1 --json; echo status \$?"
shot 15-plain "$plant --past 0 --count 5 2>&1 | head -24"
shot 16-record 'tail -n 1 tmp/demo/record.jsonl | python3 -m json.tool'
shot 17-c "python3 -m fault_planter tmp/demo/till --past 0 --record tmp/demo/record.jsonl"
shot 18-refused "$plant --check 'echo no tests here; false'; echo status \$?"
shot 19-stopped "$plant --past 0 & sleep 8; kill -INT \$!; wait \$!; echo status \$?; git -C $shop status --short"
