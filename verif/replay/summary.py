"""One line per held-out run from the replay's log (a line per test: test,
chips, clocks, verdict)."""
import collections
import sys

runs = collections.OrderedDict()
for line in open(sys.argv[1]):
    test, chips, clocks, verdict = line.rstrip("\n").split("\t")
    name = test.split("/test_")[0].rsplit("/", 1)[-1]
    r = runs.setdefault(name, [0, 0, 0, 0])
    r[0] += 1
    r[1] += int(chips)
    r[2] += int(clocks)
    r[3] += verdict != "identical"
print("| Run | Tests | Chips simulated | Clocks | Tests in which the Verilog differed |")
print("| --- | --- | --- | --- | --- |")
for name, (tests, chips, clocks, bad) in runs.items():
    print(f"| {name} | {tests} | {chips:,} | {clocks:,} | {bad} |")
t = [sum(r[i] for r in runs.values()) for i in range(4)]
print(f"| all {len(runs)} | {t[0]} | {t[1]:,} | {t[2]:,} | {t[3]} |")
sys.exit(1 if t[3] else 0)
