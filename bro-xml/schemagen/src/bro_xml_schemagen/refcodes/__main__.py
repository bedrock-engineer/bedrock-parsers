"""Write bro-xml/schemagen/output/refcodes/<domain>.json for every code list the schemas name.

uv run python -m bro_xml_schemagen.refcodes
"""

from . import write

write()
