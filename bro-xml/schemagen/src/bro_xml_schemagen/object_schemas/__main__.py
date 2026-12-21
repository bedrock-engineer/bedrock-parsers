"""Write bro-xml/schemagen/output/object-schemas/<bro type>-object.schema.json for the BRO types given, or all.

uv run python -m bro_xml_schemagen.object_schemas [cpt ...]
"""

import sys

from . import types, write

for name in sys.argv[1:] or list(types()):
    print(write(name))
