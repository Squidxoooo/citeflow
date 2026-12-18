"""Allow `python -m citeflow` as well as the installed `citeflow` command."""

from citeflow.cli import main

raise SystemExit(main())
