"""Write bro-xml/schemagen/output/sql/<flavor>/<name>.sql for the relational schemas given, or
all.

uv run python -m bro_xml_schemagen.sql [cpt ...]
"""

import sys

from ..relational_schemas import names
from . import write

for name in sys.argv[1:] or names():
    print(write(name))
