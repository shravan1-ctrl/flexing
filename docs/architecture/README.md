# Architecture document sources

`7Rs_Technical_Architecture.docx` (in the repo root) is generated, not hand-edited.
Both scripts are deterministic, so re-running them reproduces the same document.

```bash
python -m pip install pillow python-docx
python docs/architecture/make_arch_diagrams.py   # writes fig1-3 PNGs next to this file
python docs/architecture/build_arch_doc.py       # writes 7Rs_Technical_Architecture.docx
```

- `make_arch_diagrams.py` draws the three figures with Pillow at 2x supersampling.
  The canvas is 1700 logical px wide; the document places each figure at 9.8 in on a
  landscape page, which keeps the smallest labels print-legible.
- `build_arch_doc.py` composes the Word document (cover, contents, 13 sections,
  Appendix A) and embeds the PNGs. Figures sit at the end of sections 2, 6 and 8 so
  the portrait pages before them stay full.

Edit the scripts, not the `.docx`. If a rule weight, threshold or sample outcome in
`classifier.py` changes, update Appendix A here in the same commit so the two do not
drift apart.
