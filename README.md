# pdf-fuzz-corpus

A small, reproducible corpus of malformed PDF files for testing how viewers,
parsers, thumbnailers and upload pipelines behave on structurally invalid input.

Each case targets **one** part of the PDF structure, so that a crash, hang or
unbounded allocation can be attributed to a single cause. The corpus is generated
by a script rather than shipped as opaque binaries, so you can read exactly what
each file does and change it.

A correct consumer should reject every file here with a clear error, or render
what it can safely render. It should not crash, hang, exhaust memory, or expose
the host.

## Quick start

```bash
python generate.py          # writes 9 files to ./corpus
python check.py             # parses each one, reports the outcome
```

`generate.py` has no dependencies. `check.py` needs `pypdf`.

## The cases

| File | Targets | What a consumer should do |
|---|---|---|
| `01-empty.pdf` | zero-length input | reject before parsing |
| `02-not-a-pdf.pdf` | a real PNG named `.pdf` | sniff content, not the extension |
| `03-bad-header.pdf` | corrupt magic, valid body | reject, or recover deliberately |
| `04-broken-xref.pdf` | every xref offset invalid | rebuild by scanning, or reject |
| `05-circular-pages.pdf` | page tree node is its own child | detect the cycle, not loop forever |
| `06-count-mismatch.pdf` | `/Count 2147483647`, one real page | never preallocate from `/Count` |
| `07-huge-mediabox.pdf` | page 10^12 units square | clamp geometry before allocating |
| `08-deep-nesting.pdf` | 2000-level page tree | bound recursion depth |
| `09-many-pages.pdf` | 3000 valid pages | a load test, not a malformation |

Cases 6 and 7 are the ones that matter most in practice: both invite a consumer
to allocate memory from a number an attacker controls, before any of the real
content has been read.

## Baseline: pypdf

```
file                     outcome    detail
------------------------------------------------------------------------
01-empty.pdf             REJECTED   EmptyFileError: Cannot read an empty file
02-not-a-pdf.pdf         REJECTED   PdfStreamError: Stream has ended unexpectedly
03-bad-header.pdf        PARSED     1 pages
04-broken-xref.pdf       PARSED     1 pages
05-circular-pages.pdf    REJECTED   PdfReadError: Detected cyclic page references.
06-count-mismatch.pdf    PARSED     1 pages
07-huge-mediabox.pdf     PARSED     1 pages
08-deep-nesting.pdf      REJECTED   LimitReachedError: Maximum page tree depth reached
09-many-pages.pdf        PARSED     3000 pages
------------------------------------------------------------------------
9 files, 0 hang/crash
```

**No hangs and no crashes**, which is the right result. Three cases are rejected
outright, and the cyclic-reference and page-depth errors show those defences are
explicit rather than accidental.

The interesting part is what it *accepts*. `03` has a corrupt header and `04` has
no usable xref table at all, yet both parse to a page. pypdf recovers by scanning
for objects and ignoring the broken offsets.

That recovery is reasonable on its own — real PDFs in the wild are often damaged —
but it is worth knowing about when more than one component sees the same file.
A validator that rejects a file and a renderer that repairs it will disagree about
what the document contains, and that disagreement is where parser-differential bugs
live. If you gate uploads on one library and render with another, test both against
this corpus and compare the two columns, not just the error count.

## Using it against something else

`check.py` is deliberately small: it parses each file in a separate process with a
wall-clock limit, so a hang is recorded as `HANG` and a hard crash as `CRASH`
instead of killing the harness. To test another library, replace the body of
`parse()`. To test an application rather than a library, feed `corpus/*.pdf` to it
and watch for unhandled exceptions, memory growth, and requests that never return.

When testing a service, note that `09-many-pages.pdf` is a legitimate load test and
may be slow by design — distinguish "slow" from "hung" before reporting anything.

## Scope

These files are structurally malformed. They contain no exploit payloads, no
JavaScript, no embedded files, and no shellcode. The goal is to find
robustness failures in parsing, not to attack a host.

Use it on software you own or are authorised to test.

## License

MIT - see [LICENSE](LICENSE).
