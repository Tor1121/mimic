# Reproduction

Use a clean checkout with the commits in [provenance.py](provenance.py) available locally. The branch stays on the review base. The original ZIPs are taken from the later publication tree in an empty **external** directory. From the repository root, with Python 3.11+ including pytest, Make, a C++ compiler, Verilator, Node, npm, curl and GitHub CLI available, run

```sh
git fetch origin invented/deliveries
outside=$(mktemp -d)
git archive da7b5ac62f73450fdf8143b5679c0a673ba4d34d verif/invented/delivered | tar -x -C "$outside"
packages="$outside/verif/invented/delivered"
cd verif/invented/review
export PYTHONDONTWRITEBYTECODE=1
sh pushes.sh
python3 provenance.py "$packages"
npm install --prefix .work --ignore-scripts --no-audit --no-fund @noble/curves@1.9.7
node beacon.cjs
python3 access.py
python3 vectors.py
python3 faults.py
python3 probes.py
python3 repeat.py "$packages"
```

* [pushes.tsv](pushes.tsv) preserves the GitHub repository activity snapshot without actor fields. API pagination or retention can affect future queries. [provenance.txt](provenance.txt) uses that snapshot and the committed objects. The diff is displayed with blank lines stripped of whitespace. The times after each SHA are author and committer in UTC.
* [beacon.txt](beacon.txt) includes the public API responses used in verification. [access.tsv](access.tsv) indexes selected call names in the entire program. It includes local dictionary lookups. It is an aid to source review, not a detector of arbitrary Python behaviour.
* [vectors.tsv](vectors.tsv) runs the **reference devices** on all 200 draws through the actual link and checker. Event counts and end times belong to those devices. [faults.tsv](faults.tsv) uses the first varying draw and replaces the device with faulty peers at the same interface. Columns are ID, seed, behaviour, outcome. These are checker tests, with no candidate or Verilog.
* [probes.txt](probes.txt) records actual host reads under three damaged-input experiments. Each line gives ID, (time in ns, sink mask) changes and FIFO words in hex or strobe and pad values in decimal. Uses the Python model with the same SPI parameters and transaction delay, at phase zero. An observer records host.get results or the pad triplets at desk.flag reads. These short traces stop after the reads. No checker or Verilog in these probes.
* [repeat.tsv](repeat.tsv) has the same columns as the published results. The sample comes from the first commit as specified in the fixed method. I used Python 3.12.14 and Verilator 5.049 devel (v5.048-166-ge965fb92d). The driver builds replay in a private copy and invokes the unmodified score command once per ID with four concurrent workers. The original run used an empty results path in .work with a resume check. For reproduction the driver creates a fresh temporary tree every time to avoid reusing any previous rows. Scoring uses both hidden archives directly and checks all delivery hashes before selecting each candidate. Only exact matching rows count. The scorer discards successful per-run stderr, including clock totals.
