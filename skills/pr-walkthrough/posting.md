# Posting mechanics

The two how-to parts of [SKILL.md](SKILL.md): the before/after screenshots of section 5
and the dashboard's checks. What a walkthrough says is decided there, not here.

## Before/after screenshots

Render a copy, never the
attached file: in a copy, hide every other sheet and delete the `_xlnm.Print_*`
defined names (deleting sheets breaks formulas; LibreOffice still exports a hidden
sheet that has a print area: 731 pages on one deal), then
`soffice -env:UserInstallation=file://<your scratch>/lo-profile --headless --convert-to pdf`
(your own profile, one conversion at a time; parallel runs hang), find the
tab's page with `pdftotext` (search a label on it), `pdftoppm -png -r 110 -f N -l N`,
and crop to the cells. Formula view does not reach the PDF: to show formulas, add a
`FORMULATEXT` column in the copy and label it as added for the screenshot. Open and
look at every PNG before embedding it: it shows the named tab, the cells and the
change. To stop LibreOffice, kill only the PID you started, never `pkill -f soffice`:
other agents render at the same time (2026-11-09, #388).

## The dashboard's checks

A name is explained by a paragraph, list
item or table row that says something about it: at least three words of text outside
code spans, and at least one per touched name it holds. A run of names ("Also touched:
`a`, `b`, `c`") explains none of them (owner 2026-12-15).

Each changed block shows once (owner 2026-10-29:
repeated diffs bury the explanation), under the paragraph that explains it best: the
one naming the block's own function, then the one also naming its file, then section 4
(section 8 for tests), then the paragraph naming the fewest blocks. So name a function
in the bullet that explains it, and name the file for blocks a bullet covers only by
usage (imports, call-site swaps).

`owner-dash … check N` refetches the diff at the current head and re-runs the checks.

The owner reads walkthroughs (with their diffs inline), reviews and the matrix at
`http://localhost:8765` (`owner-dash serve`); matrix rows expand to the walkthrough.
