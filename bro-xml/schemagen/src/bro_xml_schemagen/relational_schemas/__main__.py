"""Write bro-xml/schemagen/output/relational-schemas/<bro type>-relational-schema.json for the
names given, or all: every type with table decisions, and source-file.

uv run python -m bro_xml_schemagen.relational_schemas [cpt ...]
"""

import sys

from . import names, write

for name in sys.argv[1:] or names():
    print(write(name))
