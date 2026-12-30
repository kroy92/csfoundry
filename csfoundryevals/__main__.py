"""Lets csfoundryevals run as python -m csfoundryevals, the same as the csfoundryevals command."""

import sys

from csfoundryevals.cli import main

sys.exit(main())
