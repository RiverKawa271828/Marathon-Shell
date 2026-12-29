import sys
import zipfile
from pathlib import Path

here = Path(__file__).resolve().parent
with zipfile.ZipFile(sys.argv[1], 'w', compression=zipfile.ZIP_DEFLATED) as app:
    app.writestr('resume-protocol', b'1')
    for name in ('__main__.py', 'planner.py', 'boottrial.py', 'bootmenu.py', 'toolbox.py'):
        app.write(here/name, name)
