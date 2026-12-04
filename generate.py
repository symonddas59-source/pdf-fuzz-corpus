#!/usr/bin/env python3
"""
pdf-fuzz-corpus - generate a small corpus of malformed PDF files.

The files are for testing how PDF viewers, parsers, thumbnailers and
upload pipelines behave on structurally invalid input. Each case targets
one specific part of the PDF structure so that a crash or hang can be
attributed to a single cause.

A correct viewer should reject every file in this corpus with a clear
error, or render what it safely can. It should not crash, hang, consume
unbounded memory, or expose the host.

Usage:
    python generate.py              # write to ./corpus
    python generate.py -o /tmp/out  # write elsewhere
"""

import argparse
import pathlib
import zlib

# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------


def build(objects, root_ref="1 0 R", header=b"%PDF-1.7", xref=True):
    """Assemble numbered objects into a PDF with a correct xref table."""
    out = bytearray(header + b"\n%\xe2\xe3\xcf\xd3\n")
    offsets = {}
    for num, body in objects:
        offsets[num] = len(out)
        out += f"{num} 0 obj\n".encode() + body + b"\nendobj\n"

    startxref = len(out)
    if xref:
        high = max(offsets) + 1
        out += f"xref\n0 {high}\n".encode()
        out += b"0000000000 65535 f \n"
        for num in range(1, high):
            off = offsets.get(num, 0)
            out += f"{off:010d} 00000 n \n".encode()
        out += (
            f"trailer\n<< /Size {high} /Root {root_ref} >>\n".encode()
            + f"startxref\n{startxref}\n".encode()
            + b"%%EOF\n"
        )
    return bytes(out)


def page(parent="2 0 R", mediabox="[0 0 612 792]", extra=""):
    return f"<< /Type /Page /Parent {parent} /MediaBox {mediabox} {extra}>>".encode()


# --------------------------------------------------------------------------
# cases
# --------------------------------------------------------------------------


def case_01_empty():
    """Zero bytes. Tests the empty-input path before any parsing begins."""
    return b""


def case_02_not_a_pdf():
    """Valid PNG bytes with a .pdf name. Tests content sniffing vs extension."""
    def chunk(tag, data):
        c = tag + data
        return len(data).to_bytes(4, "big") + c + zlib.crc32(c).to_bytes(4, "big")

    ihdr = (1).to_bytes(4, "big") + (1).to_bytes(4, "big") + bytes([8, 0, 0, 0, 0])
    idat = zlib.compress(b"\x00\x00")
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", idat)
        + chunk(b"IEND", b"")
    )


def case_03_bad_header():
    """Well-formed body, corrupt magic. Tests header validation."""
    objs = [
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>"),
        (3, page()),
    ]
    return build(objs, header=b"%NOTPDF-9.9")


def case_04_broken_xref():
    """Byte offsets in the xref table all point at nonsense."""
    objs = [
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>"),
        (3, page()),
    ]
    pdf = build(objs)
    # rewrite every 10-digit offset to a far-out-of-range value
    head, sep, tail = pdf.partition(b"xref\n")
    bad = bytearray(tail)
    for i in range(len(bad) - 10):
        if bad[i : i + 10].isdigit() and bad[i + 10 : i + 11] == b" ":
            bad[i : i + 10] = b"9999999999"
    return head + sep + bytes(bad)


def case_05_circular_pages():
    """Page tree whose node is its own child. Tests cycle detection."""
    objs = [
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, b"<< /Type /Pages /Kids [2 0 R] /Count 1 >>"),
    ]
    return build(objs)


def case_06_count_mismatch():
    """/Count claims 2.1 billion pages; one page exists."""
    objs = [
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, b"<< /Type /Pages /Kids [3 0 R] /Count 2147483647 >>"),
        (3, page()),
    ]
    return build(objs)


def case_07_huge_mediabox():
    """Page 10^12 units square. Tests allocation from declared geometry."""
    objs = [
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>"),
        (3, page(mediabox="[0 0 1000000000000 1000000000000]")),
    ]
    return build(objs)


def case_08_deep_nesting(depth=2000):
    """2000-level page tree. Tests recursive descent for stack exhaustion."""
    objs = [(1, b"<< /Type /Catalog /Pages 2 0 R >>")]
    for i in range(2, depth + 2):
        kid = i + 1
        objs.append(
            (i, f"<< /Type /Pages /Kids [{kid} 0 R] /Count 1 >>".encode())
        )
    objs.append((depth + 2, page(parent=f"{depth + 1} 0 R")))
    return build(objs)


def case_09_many_pages(count=3000):
    """3000 real pages. A load test, not a malformation."""
    kids = " ".join(f"{i} 0 R" for i in range(3, count + 3))
    objs = [
        (1, b"<< /Type /Catalog /Pages 2 0 R >>"),
        (2, f"<< /Type /Pages /Kids [{kids}] /Count {count} >>".encode()),
    ]
    for i in range(3, count + 3):
        objs.append((i, page()))
    return build(objs)


CASES = [
    ("01-empty.pdf", case_01_empty),
    ("02-not-a-pdf.pdf", case_02_not_a_pdf),
    ("03-bad-header.pdf", case_03_bad_header),
    ("04-broken-xref.pdf", case_04_broken_xref),
    ("05-circular-pages.pdf", case_05_circular_pages),
    ("06-count-mismatch.pdf", case_06_count_mismatch),
    ("07-huge-mediabox.pdf", case_07_huge_mediabox),
    ("08-deep-nesting.pdf", case_08_deep_nesting),
    ("09-many-pages.pdf", case_09_many_pages),
]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("-o", "--outdir", default="corpus")
    args = ap.parse_args()

    outdir = pathlib.Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    for name, fn in CASES:
        data = fn()
        (outdir / name).write_bytes(data)
        print(f"{name:24} {len(data):>9,} bytes")

    print(f"\n{len(CASES)} files written to {outdir}/")


if __name__ == "__main__":
    main()
