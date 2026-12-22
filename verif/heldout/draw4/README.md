# Quicknet round 35,045,812 · 2026-12-22

The same verified randomness selected four names from each of two
separate pools. See [round 4](../../../docs/held-out-4.md#results) and
[round 4B](../../../docs/held-out-4b.md#results) for the ordered lists
and prompts. All times below are UTC.

## Registration on main

| GitHub pull request | GitHub `merged_at` | Merge commit |
| --- | --- | --- |
| [#9 · earlier sigrok inventory](https://github.com/Tor1121/mimic/pull/9) | 2026-12-09 05:31:30 | `751384e127f5aba70331851f08371c4aa27cd766` |
| [#138 · both registrations](https://github.com/Tor1121/mimic/pull/138) | 2026-12-19 04:52:05 | `7fa7aafc94d5c38daa1d4583ac8f4a63f77adbc7` |
| [#153 · instructions under Results](https://github.com/Tor1121/mimic/pull/153) | 2026-12-20 03:41:34 | `9c0d8b7eda14f6f720f01067e29c2f855fd0c61e` |

The head of #138 was `98cfb5e33699f26d9073ce9cc528bd5c9be277a1`.
Git records its merge commit at 2026-12-19 04:52:04, one second before
GitHub's merge event. Both precede the 2026-12-22 12:00:00 cutoff.
At draw checkout `6034bc5cc17e9226092f7fc50cb24db48e83c659` the two
pages through the Results headings and the entire held-out directory
still matched the registration merge. No new exposure was found in
the recorded work.

## Beacon and signature

Both registered `round` commands printed the same [URL](https://api.drand.sh/52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971/public/35045812).
The [chain](quicknet-info.json) gives Unix second 1692803367 for round 1.
Adding 35,045,811 periods of three seconds gives 2026-12-22 12:00:00.

| Time on December 22 | Evidence |
| --- | --- |
| 18:41:56 | HTTP 200, [original response body](quicknet-35045812.json), 209 bytes, SHA-256 `c28d40a2a76bb3e72269100bde858d104fde2eb6363a8c82dc5b83ab691ccfe7` |
| 18:42:30–18:42:35 | Both inventory and chip checks passed. The DSView build used the checked Debian headers. |
| 18:42:59–18:43:00 | [Verified JSON](verified.json) from `dee rand --verify -u quicknet --json 35045812`. Exit status 0. All fields matched the response after sorting JSON keys. |
| 18:43:16 | [Round 4 stdout](round4.txt) and [round 4B stdout](round4b.txt) from the two registered draws |
| 18:43:47 | [Detailed verification](verification.txt) repeated with the same client and public key |
| 18:45:02 | All eight prompts generated in draw order with Codex. [Prompt SHA-256 values](prompts.sha256) use paths relative to the parent directory. |

Used [dee 0.0.21 for Linux x86-64](https://github.com/thibmeu/drand-rs/releases/tag/dee-v0.0.21).
The release archive matched GitHub's SHA-256
`369e3d6d8ea32f900117d4ee6a24e6405b2ce3256077cf5daf1bca363beaf21f`.
The chain hash matched both registered URLs and the public key matched
the client's published quicknet example. The scheme was
`bls-unchained-g1-rfc9380`. To repeat with a fresh client configuration, run

```sh
dee remote add quicknet https://api.drand.sh/52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971
dee remote show --long quicknet
dee rand --verify -u quicknet --json 35045812
dee rand --verify -u quicknet --long 35045812
```

The SHA-256 of the signature bytes also matched the verified randomness
`e3f051a2aedb8a66ebdc85d8637f8b77c89869cb24ed161d5ea33eff1cfe1870`.
That exact lowercase string was read into Bash as `randomness` for both
commands at the repository root.

```sh
python3 verif/heldout/round4.py draw "$randomness"
python3 verif/heldout/round4b.py draw "$randomness"
```

## Before dispatch

The writers' base is `ae2ad2d47c53db8e519b83241db508e46aecd1e6`.
The frozen files match that base. The registered checks gave

```text
$ python3 verif/heldout/round4.py verify "$IRP_JAR"
Catalogue and frozen files match.
$ python3 verif/heldout/round4b.py verify "$work/dsview"
Inventory, chip and task coverage match.
```

The JAR, its XML and all nine selected 4B reference downloads matched
their registered hashes. Each run's ORGANISER.md holds the exact output
of its registered `task` command. These checks preceded dispatch.
The [delivery record](ORGANISER.md) and [organiser checks](checks/README.md)
cover the subsequent runs.

| Tasks | Required hosts for the registered workflow |
| --- | --- |
| Epson, Xiaomi, XMP, Humax 4Phase | `github.com` for Mimic and `repo.maven.apache.org` for IrpTransmogrifier |
| iec, mipi_rffe, fsi, pxx1 | `github.com` for Mimic and DSView, `raw.githubusercontent.com` for the pinned references, and `deb.debian.org` if GLib headers are missing |

Drafts can be opened on GitHub. Clients that use the GitHub API also
need access to `api.github.com`. Only the organiser needs `api.drand.sh`.
