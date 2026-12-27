#!/bin/sh
# Takes the pictures of WALKTHROUGH.md again, from real runs: sh docs/walkthrough/pictures.sh [NN ...]
# All of them take about six minutes. With numbers it takes only those. It works from any folder, and runs
# every command in the top folder of the clone, as the page does. The path of the clone is drawn as a dot.
# Each picture starts from a new demo, as each block of the page does, so none depends on the one before.
set -eu
only=" $* "
here=$(realpath "$(dirname "$0")")
root=$(realpath "$here/../..")
cd "$root"
demo=tmp/demo
shop=$demo/shop
text=tmp/pictures # what the screen says, to read or compare
plant="python3 -m fault_planter $shop --record $demo/record.jsonl"
mkdir -p "$text"
shot() { # NAME, then what render.py takes
    name=$1
    shift
    case $only in "  " | *" ${name%%-*} "*) ;; *) return 0 ;; esac
    echo "$(date +%T) $name"
    sh "$here/demo.sh" > "$text/demo.txt"
    python3 "$here/render.py" --hide "$root" "$here/$name.svg" "$@" > "$text/$name.txt"
}

shot 01-look "make -s look" --to 'missed string_to_string'
shot 02-look-in-a-pane --pane --from '╭' --to 'missed func.go' "make -s look"
shot 03-live --until '13 of 21' "$plant"
shot 04-report --from '╭' --to 'not noticed' "$plant"
shot 05-checks --from 'commands:' --to 'notes:' "$plant"
shot 06-past-bugs --from '╭' --to 'commands:' "$plant --count 0 --past 5"
shot 07-closed --from '╭' "$plant > $text/first.txt 2>&1
cat >> $shop/test_shop.py <<'END'


class Edge(unittest.TestCase):
    def test_exactly_50_00_ships_for_free(self):
        self.assertEqual(shop.shipping(5000), 0)
END
$plant"
shot 08-branch --from '╭' --to 'checks:' "git -C $shop switch -q gift-wrap; $plant --since main"
shot 09-budget --from '╭' --to 'commands:' "$plant --past 0 --budget 20s"
shot 10-seed "$plant --past 0 --count 4 --seed 7 2>&1 | grep 'of 4'; echo; $plant --past 0 --count 4 --seed 7 2>&1 | grep 'of 4'"
shot 11-harmless --from '╭' --to 'commands:' "mkdir -p $shop/.fault-planter
echo '96a54e6a0dd7 taking off nothing changes nothing' > $shop/.fault-planter/harmless.txt
git -C $shop add .fault-planter
git -C $shop commit -q -m 'mark a harmless fault'
$plant --past 0"
shot 12-flaky --from 'flaky check' --to 'commands:' "git -C $shop switch -q flaky; $plant --past 0 --count 4"
shot 13-contained "$plant --check \"touch \$PWD/$shop/HACKED\"; ls $shop; git -C $shop status --short"
shot 14-json "$plant --past 0 --count 1 --json > $demo/run.json; echo status \$?; head -32 $demo/run.json"
shot 15-plain "$plant --past 0 --count 3 2>&1 | head -18"
shot 16-record "$plant --past 0 --count 1 > $text/first.txt 2>&1; tail -n 1 $demo/record.jsonl | python3 -m json.tool"
shot 17-c "python3 -m fault_planter $demo/till --past 0 --record $demo/record.jsonl"
shot 18-refused "$plant --check 'echo no tests here; false'; echo status \$?"
shot 19-stopped "$plant --past 0 & sleep 8; kill -INT \$!; wait \$!; echo status \$?; git -C $shop status --short"
