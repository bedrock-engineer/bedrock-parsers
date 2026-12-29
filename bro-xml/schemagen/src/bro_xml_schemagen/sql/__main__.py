"""Write bro-xml/schemagen/output/sql/<name>.sql for the relational schemas given, or all,
and always sql/views/, which take columns of every BRO registration type.

uv run python -m bro_xml_schemagen.sql [cpt ...]
"""

import sys

from . import VIEWS, names, write

for name in dict.fromkeys([*(sys.argv[1:] or names()), VIEWS]):
    print(write(name))
