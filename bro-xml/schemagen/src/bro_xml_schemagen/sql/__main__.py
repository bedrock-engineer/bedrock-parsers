"""Write the SQL of each table to bro-xml/schemagen/output/sql/<name>/<table>.sql, and for
a GeoPackage to sql/geopackage/<name>/<table>.sql, for the relational schemas given, or
all. Always write sql/views/, which take columns of every BRO registration type. With all of them, the
folders of a relational schema that is gone go too.

uv run python -m bro_xml_schemagen.sql [cpt ...]
"""

import sys

from . import VIEWS, names, prune, write

if not sys.argv[1:]:
    prune()
for name in dict.fromkeys([*(sys.argv[1:] or names()), VIEWS]):
    print(write(name))
