"""Package one distribution policy. The installed updater has no profile switch."""
import argparse
from pathlib import Path
import zipfile

here = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument('output')
parser.add_argument('--profile', choices=('marathon', 'nura'), default='marathon')
args = parser.parse_args()
with zipfile.ZipFile(args.output, 'w', compression=zipfile.ZIP_DEFLATED) as app:
    app.writestr('resume-protocol', b'1')
    app.writestr('distribution', args.profile.encode('ascii'))
    if args.profile == 'marathon':
        app.writestr('slot-protocol', b'1')
    for name in ('__main__.py', 'planner.py', 'boottrial.py', 'bootmenu.py', 'toolbox.py'):
        app.write(here/name, name)
