# xobob

xobob: point it at your TLS certificates, get a list of san trace findings, nothing more.

xobob - san trace for TLS certificates, in Python


## Documentation

- [Usage guide](./USAGE.md): commands, flags and exit codes
- [Design notes](./DESIGN.md): scope and the decisions behind the output format
- [FAQ](./FAQ.md): common questions about san trace
- [Changelog](./CHANGELOG.md): what changed in each release
- [Examples](./EXAMPLES.md): sample inputs and the reports they produce
- [Releases](https://github.com/gomyx/xobob/releases) and [wiki](https://github.com/gomyx/xobob/wiki)

## Running it

```sh
python3 src/main.py bundle.pem
```

From code:

```python
from main import run

code = run(["--fail-fast", "sample.tls"])
raise SystemExit(code)
```

Exit codes: 0 clean, 1 findings, 2 unreadable input.

## Motivation

Modern clients match a host name against the certificate's Subject Alternative Name (SAN) entries and ignore the subject CN when a SAN extension is present. The SAN list is therefore what a certificate actually covers, and it is easy to get wrong: wildcards in the wrong position, the same name twice, or no SAN at all. xobob reads a PEM bundle, lists each certificate's DNS SAN entries and flags the questionable ones. It does not check signatures, dates or trust.

## Getting it

```sh
pip install git+https://github.com/gomyx/xobob
```

Single file, standard library only. Works on Python 3.10 or newer. The tool is `src/main.py`.

## How a bundle is read

Each `-----BEGIN CERTIFICATE-----` block is one certificate, numbered from 1. Text outside the blocks is ignored. The base64 of each block is decoded and the DNS entries (`dNSName`) of the SAN extension are listed in the order they appear; IP and e-mail entries are not examined. The first common name in the certificate is shown as the label.

Statuses:

- `note`: no SAN extension; a duplicate entry (compared case-insensitively); a wildcard that is not exactly the leftmost label (`a.*.example.test`, `w*.example.test`); a wildcard directly over a one-label name such as `*.com`; or a block that cannot be decoded.
- `repair`: the certificate is fine but PEM lines end with trailing whitespace. `--write` strips it.
- `pass`: nothing to report.

Here is a bundle with the certificate from the unit tests, whose SAN list is `xobob.test`, `*.xobob.test`, `a.*.xobob.test`, `xobob.test`, followed by a second certificate with a clean list whose PEM lines have two trailing spaces:

```sh
python3 src/main.py bundle.pem
```

```text
xobob [note] certificate #1: xobob.test (4 SANs) a.*.xobob.test: wildcard must be the whole leftmost label; xobob.test: duplicate
xobob [repair] certificate #2: xobob.test (4 SANs)
```

The exit code is 1. The problems follow the count, separated by semicolons.

## Flags

| Option | Effect |
|---|---|
| `--format ndjson` | one JSON object per finding |
| `--write` | save a repaired copy as <input>.fixed |
| `-` | read from stdin |
| `--fail-fast` | stop at the first finding |

Unknown `--` flags exit with 2, and so does `--format` with any value other than `ndjson`.

### Tracing as JSON

```sh
python3 src/main.py --format ndjson bundle.pem
```

```text
{"certificate": 1, "status": "note", "cn": "xobob.test", "sans": ["xobob.test", "*.xobob.test", "a.*.xobob.test", "xobob.test"], "problems": ["a.*.xobob.test: wildcard must be the whole leftmost label", "xobob.test: duplicate"]}
{"certificate": 2, "status": "repair", "cn": "xobob.test", "sans": ["xobob.test", "*.xobob.test", "www.xobob.test", "zzzzz.test"], "problems": []}
```

Every certificate gets one object with its number, status, CN, the full `sans` list and the `problems` list. This is the form to use for tracing exactly which entries a certificate carries.

### Stopping at the first finding

```sh
python3 src/main.py --fail-fast bundle.pem
```

```text
xobob [note] certificate #1: xobob.test (4 SANs) a.*.xobob.test: wildcard must be the whole leftmost label; xobob.test: duplicate
```

### Writing a repaired copy

```sh
python3 src/main.py --write bundle.pem > /dev/null
grep -c ' $' bundle.pem.fixed
```

```text
0
```

The `.fixed` file contains each certificate again with 64-column lines and no trailing whitespace, so the count of lines ending in a space is 0. Blocks that could not be decoded are copied unchanged. The original is never modified.

## Reading from stdin

```sh
cat clean.pem | python3 src/main.py -
```

```text
xobob [pass] certificate #1: xobob.test (4 SANs)
```

## What it catches

- Missing SAN extensions, where only the CN would be left to match against.
- Duplicate names, which waste space and often point at a copy-paste mistake.
- Misplaced wildcards, which browsers reject.
- Undecodable blocks:

```text
xobob [note] certificate #1: ? (0 SANs) undecodable certificate
```

## Using it from code

`sans(der)` returns the CN and the list of DNS names from DER bytes, `problems(names)` returns the list of problems for a name list, and `run(argv)` returns the exit code without exiting.

```python
from main import problems

print(problems(["example.test", "*.com"]))
```

```text
['*.com: wildcard over a bare TLD']
```

## Wildcard rules in detail

| Entry | Result |
|---|---|
| `*.example.test` | fine |
| `example.test` | fine |
| `a.*.example.test` | wildcard must be the whole leftmost label |
| `w*.example.test` | wildcard must be the whole leftmost label |
| `*.*.example.test` | wildcard must be the whole leftmost label |
| `*.com` | wildcard over a bare TLD |
| `Example.test` after `example.test` | duplicate |

A duplicate is reported on the second and later occurrences only, and a single entry can produce more than one problem.

## In CI

Fail a pipeline when a bundle has any finding:

```sh
python3 src/main.py --format ndjson deploy/chain.pem > san-trace.ndjson || exit 1
```

The trace is still written when the check fails, so it can be kept as a build artifact. Use `--fail-fast` when you only need to know whether there is a problem and not how many.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | every certificate is `pass`, or the input held none |
| 1 | at least one certificate is `note` or `repair` |
| 2 | unreadable input, an unknown flag, a bad `--format` value, or a missing or extra file name |

`--write` does not change the code, so a run that produced a `.fixed` file still exits 1.

## Troubleshooting

- `(0 SANs) no SAN extension`: the certificate has no subjectAltName at all. Re-issue it with the names listed as SAN entries.
- `undecodable certificate`: the base64 is damaged or the block is not a certificate. A line cut off while copying is the usual cause.
- A name you expect is missing from the list: only DNS entries are shown, so IP addresses and e-mail addresses will not appear.
- Nothing printed and exit code 0: the input has no `-----BEGIN CERTIFICATE-----` line.

## Known gaps

Only `dNSName` entries are listed. A wildcard over a multi-label public suffix such as `*.co.uk` is not detected, because there is no suffix list. Only the first CN found in the certificate is shown, which for a certificate whose issuer name comes first may be the issuer's. Only blocks labelled `CERTIFICATE` are read.

## Questions

**Will it modify my certificates?**
No. `--write` creates a separate file and leaves the original alone.

**Is the ordering deterministic?**
Yes. Certificates are reported in file order and SAN entries in certificate order.

**What if the file cannot be read?**
The message goes to standard error and the exit code is 2:

```text
xobob: cannot read input: [Errno 2] No such file or directory: 'nope.pem'
```

## Tests

The file has doctests with a small embedded certificate:

```sh
python3 -m doctest src/main.py
```

No output means they passed.

## Helping out

Bug reports with a tiny reproducing certificate get fixed first.

## Choices made

Strict by default, with flags to loosen. Output is ordered and reproducible. Ambiguity is reported, never guessed.

## History

- v0.1.0: initial tagged release.
