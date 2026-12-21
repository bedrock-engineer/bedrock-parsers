"""Write bro-xml/schemagen/output/relational-schemas/<type>-relational-schema.json for the
BRO types given, or every type with table decisions.

uv run python -m bro_xml_schemagen.relational_schemas [cpt ...]
"""

import sys

from . import types, write

for name in sys.argv[1:] or types():
    print(write(name))
