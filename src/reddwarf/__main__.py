"""Allow ``python -m reddwarf``."""

import sys

from .cli import main

sys.exit(main())
