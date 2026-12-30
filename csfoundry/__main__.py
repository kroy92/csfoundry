"""Lets an old project run python -m csfoundry, the same as python -m csfoundryevals."""

import sys

from csfoundryevals.cli import main

sys.exit(main())
