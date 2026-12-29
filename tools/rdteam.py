"""Command line entry point of rd-team."""
import os
import sys

if sys.argv[1:2] == ["hook"] and not os.environ.get("RDTEAM_ROLE"):
    sys.exit(0)  # not a team session: stay silent, even with an unsupported Python
if sys.version_info < (3, 10):
    sys.exit("rd-team needs Python 3.10 or newer, this is " + sys.version.split()[0])

from rdteam_lib.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
