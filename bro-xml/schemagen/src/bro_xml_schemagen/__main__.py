"""Write bro-xml/schemas/<type>.schema.json for the BRO types given, or all of them.

uv run python -m bro_xml_schemagen [cpt ...]
"""

import sys

from .types import types, write

for name in sys.argv[1:] or list(types()):
    print(write(name))
