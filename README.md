# xobob

A tiny Python checker: long path for file paths, readable in one sitting.

Long path checks for file paths (python, single file, no dependencies)

## Documentation

- [Usage](./USAGE.md)
- [Design](./DESIGN.md)

## Setup

```sh
pip install git+https://github.com/gomyx/xobob
```

Zero dependencies; requires Python 3.10 or newer.

## Quick start

```sh
python -m xobob sample.path
```

From code:

```python
from main import run

code = run(["--stop", "sample.path"])
raise SystemExit(code)
```

Returns 0 if nothing was found, 1 if any check failed, 2 if the input could not be read.

## Command-line options

| Option | Effect |
|---|---|
| `--first N` | check only the first N paths |
| `--stop` | halt after the first failing check |
| `--from-stdin` | take input on standard input |
| `--apply` | write fixes to a new file |
| `--json` | emit a JSON array of findings |

## The problem

What goes wrong in practice: path length limits differ between systems and APIs; and separately, Unicode file names may be stored in NFC or NFD depending on the OS.

## Checks

- Case-insensitive file systems make Readme.md and README.md collide.
- Symlinks can make two different paths point to one file.
- Reserved names like CON and NUL cannot be files on Windows.

## Common questions

**Same input, same output?**
Yes, byte for byte.

**Why not a full framework?**
This is meant to be dropped into a script without adding a dependency tree.


## Reporting issues

Please paste the exact input; most bugs are edge cases.

## Reference

Path length limits differ between systems and APIs. Unicode file names may be stored in NFC or NFD depending on the OS. Case-insensitive file systems make Readme.md and README.md collide. Symlinks can make two different paths point to one file. Reserved names like CON and NUL cannot be files on Windows. Windows accepts both slashes but some APIs only one.

## Example run

```
[OK] xobob path=1 path length limits differ between systems and APIs
[FIXABLE] xobob path=2 Unicode file names may be stored in NFC or NFD depending on 
[WARN] xobob path=3 case-insensitive file systems make Readme.md and README.md c
[FIXABLE] xobob path=4 symlinks can make two different paths point to one file
[WARN] xobob path=5 reserved names like CON and NUL cannot be files on Windows
[FIXABLE] xobob path=6 Windows accepts both slashes but some APIs only one
[FIXABLE] xobob path=7 path length limits differ between systems and APIs
```

## How it is tested

Tests run every check against small inputs and compare the result with a golden file. Regressions get a new golden file.

## Principles

Unclear input is flagged rather than interpreted. Results on stdout, errors on stderr. Fails closed; options open it up.

## Releases

- No release yet.
