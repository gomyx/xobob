"""xobob: san trace.

Lists the subjectAltName DNS entries of each certificate in a PEM bundle and
flags bad ones. ``note``: no SAN, a duplicate entry, a wildcard that is not a
whole leftmost label (``a.*.x``, ``w*.x``), or a wildcard over a bare TLD
(``*.com``). ``repair``: trailing whitespace on PEM lines; --write strips it.

>>> problems(["a.test", "*.a.test"])
[]
>>> problems(["a.test", "A.test", "a.*.test", "*.com", "w*.test"])
['A.test: duplicate', 'a.*.test: wildcard must be the whole leftmost label', '*.com: wildcard over a bare TLD', 'w*.test: wildcard must be the whole leftmost label']
>>> cn, names = sans(CERT_DER)
>>> cn, names
('xobob.test', ['xobob.test', '*.xobob.test', 'a.*.xobob.test', 'xobob.test'])
>>> import tempfile, os
>>> p = os.path.join(tempfile.mkdtemp(), "b.pem")
>>> _ = open(p, "w").write(CERT_PEM + wrap(CLEAN_DER).replace("\\n", "  \\n"))
>>> run([p])
xobob [note] certificate #1: xobob.test (4 SANs) a.*.xobob.test: wildcard must be the whole leftmost label; xobob.test: duplicate
xobob [repair] certificate #2: xobob.test (4 SANs)
1
>>> run(["--fail-fast", "--format", "ndjson", p])
{"certificate": 1, "status": "note", "cn": "xobob.test", "sans": ["xobob.test", "*.xobob.test", "a.*.xobob.test", "xobob.test"], "problems": ["a.*.xobob.test: wildcard must be the whole leftmost label", "xobob.test: duplicate"]}
1
>>> run(["--write", "--format", "ndjson", p]) and None
{"certificate": 1, "status": "note", "cn": "xobob.test", "sans": ["xobob.test", "*.xobob.test", "a.*.xobob.test", "xobob.test"], "problems": ["a.*.xobob.test: wildcard must be the whole leftmost label", "xobob.test: duplicate"]}
{"certificate": 2, "status": "repair", "cn": "xobob.test", "sans": ["xobob.test", "*.xobob.test", "www.xobob.test", "zzzzz.test"], "problems": []}
>>> " \\n" in open(p + ".fixed").read()
False
>>> run([])
2
"""
import base64
import binascii
import json
import re
import sys

VERSION = "0.3.6"
USAGE = "usage: xobob [--format ndjson] [--write] [--fail-fast] FILE|-"
CN_OID = b"\x06\x03\x55\x04\x03"
SAN_OID = b"\x06\x03\x55\x1d\x11"
PEM = re.compile(r"-----BEGIN CERTIFICATE-----(.*?)-----END CERTIFICATE-----", re.S)


def _tlv(b, i):
    """Return (tag, value_start, value_end) of the DER element at i."""
    tag, n = b[i], b[i + 1]
    i += 2
    if n & 0x80:
        k = n & 0x7F
        n, i = int.from_bytes(b[i : i + k], "big"), i + k
    return tag, i, i + n


def sans(der):
    """Return (first CN found, [dNSName, ...]) for a DER certificate."""
    at = der.find(CN_OID)
    _, vs, ve = _tlv(der, at + len(CN_OID))
    names, at = [], der.find(SAN_OID)
    if at >= 0:
        pos = at + len(SAN_OID)
        pos += 3 if der[pos] == 0x01 else 0
        _, inner, _ = _tlv(der, pos)
        _, q, end = _tlv(der, inner)
        while q < end:
            tag, a, b = _tlv(der, q)
            if tag == 0x82:
                names.append(der[a:b].decode("ascii", "replace"))
            q = b
    return der[vs:ve].decode("utf-8", "replace"), names


def problems(names):
    """Describe each questionable SAN entry, in order."""
    seen, out = set(), []
    for n in names:
        low = n.lower()
        if low in seen:
            out.append(n + ": duplicate")
        seen.add(low)
        if "*" in n:
            labels = n.split(".")
            if labels[0] != "*" or "*" in "".join(labels[1:]):
                out.append(n + ": wildcard must be the whole leftmost label")
            elif len(labels) == 2:
                out.append(n + ": wildcard over a bare TLD")
    return out


def wrap(der):
    b64 = base64.b64encode(der).decode()
    lines = [b64[i : i + 64] for i in range(0, len(b64), 64)]
    return "\n".join(["-----BEGIN CERTIFICATE-----"] + lines + ["-----END CERTIFICATE-----"]) + "\n"


def run(argv):
    """Check the inputs named in argv and return an exit code."""
    as_json = write = fail_fast = use_stdin = False
    paths = []
    args = list(argv)
    while args:
        a = args.pop(0)
        if a == "--format":
            if not args or args.pop(0) != "ndjson":
                print("xobob: --format only supports ndjson", file=sys.stderr)
                return 2
            as_json = True
        elif a == "--write":
            write = True
        elif a == "--fail-fast":
            fail_fast = True
        elif a == "-":
            use_stdin = True
        elif a.startswith("--"):
            print("xobob: unknown flag " + a, file=sys.stderr)
            return 2
        else:
            paths.append(a)
    if not use_stdin and len(paths) != 1:
        print(USAGE, file=sys.stderr)
        return 2
    try:
        text = sys.stdin.read() if use_stdin else open(paths[0], encoding="utf-8").read()
    except (OSError, UnicodeDecodeError) as exc:
        print("xobob: cannot read input: %s" % exc, file=sys.stderr)
        return 2
    out, findings = [], 0
    for n, m in enumerate(PEM.finditer(text), 1):
        try:
            der = base64.b64decode("".join(m.group(1).split()), validate=True)
            cn, names = sans(der)
        except (binascii.Error, ValueError, IndexError):
            out.append(m.group(0) + "\n")
            status, cn, names, probs = "note", "?", [], ["undecodable certificate"]
        else:
            out.append(wrap(der))
            probs = problems(names) or (["no SAN extension"] if not names else [])
            dirty = any(l != l.rstrip() for l in m.group(1).split("\n"))
            status = "note" if probs else ("repair" if dirty else "pass")
        findings += status != "pass"
        if as_json:
            print(json.dumps({"certificate": n, "status": status, "cn": cn, "sans": names, "problems": probs}))
        else:
            tail = (" " + "; ".join(probs)) if probs else ""
            print(("xobob [%s] certificate #%d: %s (%d SANs)%s" % (status, n, cn, len(names), tail))[:200])
        if fail_fast and status != "pass":
            break
    if write and not use_stdin:
        with open(paths[0] + ".fixed", "w", encoding="utf-8") as fh:
            fh.write("".join(out))
    return 1 if findings else 0

CERT_PEM = """-----BEGIN CERTIFICATE-----
MIIBZjCCAQygAwIBAgIJAMs7zCTa395vMAoGCCqGSM49BAMCMBUxEzARBgNVBAMM
CnhvYm9iLnRlc3QwIBcNMjYxMjE4MDg0MzQ4WhgPMjEyNjExMjQwODQzNDhaMBUx
EzARBgNVBAMMCnhvYm9iLnRlc3QwWTATBgcqhkjOPQIBBggqhkjOPQMBBwNCAAR3
ebua/5SeMrD8jwQKtW5jxEOO/DDccDwVvddFXmRsWmy8RTH7UXYfHt+ziGpKujvA
lfDqp5t8flE2+7B/rUsWo0MwQTA/BgNVHREEODA2ggp4b2JvYi50ZXN0ggwqLnhv
Ym9iLnRlc3SCDmEuKi54b2JvYi50ZXN0ggp4b2JvYi50ZXN0MAoGCCqGSM49BAMC
A0gAMEUCIQDVMlNUt84Hhi6Fxb2Fqt+pUYGIWgq8kLyI48fsI+uj0AIgLilCvmHK
RQ248P+wvYj2YY1E63m/7PZZT6kDGDGx7eI=
-----END CERTIFICATE-----
"""
CERT_DER = base64.b64decode("".join(CERT_PEM.split("-----")[2].split()))
_I = CERT_DER.rfind(b"\x82\x0axobob.test")
CLEAN_DER = (CERT_DER[:_I + 2] + b"zzzzz.test" + CERT_DER[_I + 12:]).replace(b"a.*.xobob.test", b"www.xobob.test")


if __name__ == "__main__":
    raise SystemExit(run(sys.argv[1:]))
