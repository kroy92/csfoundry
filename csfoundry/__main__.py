"""Lets csfoundry run as python -m csfoundry, the same as the csfoundry command."""

import sys

from csfoundry.cli import main

sys.exit(main())
