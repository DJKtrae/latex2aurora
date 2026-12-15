# Vendored TeX styles

`slashbox.sty` is copied from the local TeX Live tree because it is not
available as a `tlmgr` package in the current TeX Live repository.

Source header: `slashbox.sty by Koichi Yasuoka, May 27, 1993; minor
modification by Toru Sato, May 31, 1993`.

The TinyTeX Dockerfile copies this file into
`$TEXMFHOME/tex/latex/slashbox.sty` and runs `mktexlsr`, so documents that
load `\usepackage{slashbox}` work in the slim image.

Check the original package license before redistributing the file outside
this project.
