import io
import plistlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from PIL import Image
from convert import build, decode, identifiers, package


def sample():
    png = io.BytesIO()
    Image.new('RGB', (64, 64), 'red').save(png, 'PNG')
    return dict(PayloadType='com.apple.webClip.managed', URL='https://example.org/',
                Label='範例 & Demo', FullScreen=True, Icon=png.getvalue())


def profile(*items, fmt=plistlib.FMT_XML):
    return plistlib.dumps(dict(PayloadType='Configuration', PayloadContent=list(items)), fmt=fmt)


class Tests(unittest.TestCase):
    def test_formats(self):
        for fmt in (plistlib.FMT_XML, plistlib.FMT_BINARY):
            other = sample()
            del other['FullScreen'], other['Icon']
            clips = decode(profile({}, sample(), other, fmt=fmt))
            self.assertEqual(len(clips), 2)
            self.assertEqual(clips[1][2:], (False, None))
            self.assertEqual(identifiers('org.demo', 2), ['org.demo.clip1', 'org.demo.clip2'])
            self.assertEqual(identifiers('org.demo', 1), ['org.demo'])

    def test_invalid(self):
        for patch in [dict(URL='file:///tmp'), dict(URL='https://'), dict(Label=' '),
                      dict(FullScreen=1), dict(Icon=b'bad'), dict(PayloadType='other')]:
            with self.assertRaises((ValueError, OSError)):
                decode(profile(sample() | patch))
        with self.assertRaises(ValueError):
            identifiers('../escape', 1)

    def test_cms(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(['openssl', 'req', '-newkey', 'rsa:2048', '-nodes', '-x509',
                            '-subj', '/CN=Test', '-keyout', 'key', '-out', 'cert'],
                           cwd=tmp, stderr=subprocess.PIPE, check=True)
            signed = subprocess.check_output(
                ['openssl', 'cms', '-sign', '-binary', '-nodetach', '-signer', 'cert',
                 '-inkey', 'key', '-outform', 'DER'], input=profile(sample()), cwd=tmp)
            self.assertEqual(decode(signed)[0][1], sample()['URL'])
            with self.assertRaises(subprocess.CalledProcessError):
                decode(signed.replace(b'example.org', b'example.net'))

    def test_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            binary = folder / 'Clip'
            binary.write_bytes(b'test')
            binary.chmod(0o755)
            package(binary, decode(profile(sample()))[0], 'org.demo', folder)
            with ZipFile(folder / 'org.demo.ipa') as ipa:
                root = 'Payload/Clip.app/'
                info = plistlib.loads(ipa.read(root + 'Info.plist'))
                self.assertEqual(info['CFBundleDisplayName'], sample()['Label'])
                self.assertTrue(info['FullScreen'])
                self.assertEqual(info['ClipURL'], sample()['URL'])
                self.assertTrue(ipa.getinfo(root + 'Clip').external_attr >> 16 & 0o111)
                icon = Image.open(io.BytesIO(ipa.read(root + 'Icon60@3x.png')))
                self.assertEqual(icon.size, (180, 180))
                self.assertEqual(icon.getpixel((0, 0))[:3], (255, 0, 0))
                self.assertEqual(len(ipa.namelist()), 4)

    @unittest.skipUnless(sys.platform == 'darwin', 'requires Xcode')
    def test_xcode(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'test.mobileconfig'
            path.write_bytes(profile(sample(), sample()))
            build(path, 'org.demo', path.parent)
            self.assertEqual(len(list(path.parent.glob('*.ipa'))), 2)
