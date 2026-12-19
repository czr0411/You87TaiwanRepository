"""Turn managed Web Clips into unsigned iPhone apps."""
import argparse
import io
import plistlib
import re
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import ZipFile, ZIP_DEFLATED

from PIL import Image


def decode(data):
    if data.startswith(b'0'):  # ASN.1 SEQUENCE
        data = subprocess.run(
            ['openssl', 'cms', '-verify', '-binary', '-inform', 'DER', '-noverify'],
            input=data, stdout=subprocess.PIPE, check=True
        ).stdout
    profile = plistlib.loads(data)
    items = profile.get('PayloadContent') if isinstance(profile, dict) else None
    if not isinstance(items, list):
        raise ValueError('Expected a profile with PayloadContent array')
    clips = []
    for item in items:
        if not isinstance(item, dict) or item.get('PayloadType') != 'com.apple.webClip.managed':
            continue
        label, url = item.get('Label'), item.get('URL')
        full, icon = item.get('FullScreen', False), item.get('Icon')
        if not isinstance(label, str) or not label.strip():
            raise ValueError('Missing Web Clip label')
        if not isinstance(url, str) or re.search(r'[\s\\\x00-\x1f]', url):
            raise ValueError('Invalid URL')
        parts = urlsplit(url)
        if (parts.scheme not in ('http', 'https') or not parts.hostname
                or parts.username is not None or parts.port == 0):
            raise ValueError('Expected HTTP(S) URL without credentials')
        if not isinstance(full, bool):
            raise ValueError('FullScreen must be boolean')
        if icon is not None:
            if not isinstance(icon, bytes):
                raise ValueError('Icon must be plist data')
            with Image.open(io.BytesIO(icon), formats=['PNG', 'JPEG']) as image:
                if max(image.size) > 4096:
                    raise ValueError('Icon too large')
                icon = image.convert('RGBA')
        clips.append((label, url, full, icon))
    if not clips:
        raise ValueError('No managed Web Clips found')
    return clips


def identifiers(base, count):
    if not re.fullmatch(r'[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+', base) or len(base) > 180:
        raise ValueError('Invalid bundle ID')
    return [base if count == 1 else f'{base}.clip{i+1}' for i in range(count)]


def package(binary, clip, bundle, output):
    label, url, full, icon = clip
    info = dict(CFBundleIdentifier=bundle, CFBundleDisplayName=label, CFBundleName=label,
                CFBundleExecutable='Clip', CFBundlePackageType='APPL', CFBundleVersion='1',
                CFBundleShortVersionString='1.0', CFBundleInfoDictionaryVersion='6.0',
                LSRequiresIPhoneOS=True, MinimumOSVersion='15.0', UIDeviceFamily=[1],
                CFBundleSupportedPlatforms=['iPhoneOS'], UILaunchScreen={},
                ClipURL=url, FullScreen=full)
    if urlsplit(url).scheme == 'http':
        info['NSAppTransportSecurity'] = {'NSAllowsArbitraryLoadsInWebContent': True}
    root = 'Payload/Clip.app/'
    with ZipFile(output / (bundle + '.ipa'), 'w', ZIP_DEFLATED) as ipa:
        ipa.write(binary, root + 'Clip')
        if icon is not None:
            info['CFBundleIcons'] = {'CFBundlePrimaryIcon': {'CFBundleIconFiles': ['Icon60']}}
            for scale in (2, 3):
                png = io.BytesIO()
                icon.resize((60 * scale,) * 2, Image.Resampling.LANCZOS).save(png, 'PNG')
                ipa.writestr(root + f'Icon60@{scale}x.png', png.getvalue())
        ipa.writestr(root + 'Info.plist', plistlib.dumps(info))


def build(profile, base, output):
    if profile.suffix.lower() != '.mobileconfig' or profile.stat().st_size > 16 * 1024**2:
        raise ValueError('Expected .mobileconfig up to 16 MiB')
    clips = decode(profile.read_bytes())
    ids = identifiers(base, len(clips))
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        binary = Path(tmp) / 'Clip'
        sdk = subprocess.check_output(['xcrun', '--sdk', 'iphoneos', '--show-sdk-path'],
                                      text=True).strip()
        subprocess.run(['xcrun', 'swiftc', '-sdk', sdk, '-target', 'arm64-apple-ios15.0',
                        '-O', '-parse-as-library', Path(__file__).with_name('Clip.swift'),
                        '-o', binary], check=True)
        if subprocess.run(['codesign', '-d', binary], stderr=subprocess.DEVNULL).returncode == 0:
            subprocess.run(['codesign', '--remove-signature', binary], check=True)
        subprocess.run(['xcrun', 'lipo', binary, '-verify_arch', 'arm64'], check=True)
        for clip, bundle in zip(clips, ids):
            package(binary, clip, bundle, output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('profile', type=Path)
    parser.add_argument('--bundle-id', default='org.example.webclip')
    parser.add_argument('--output', type=Path, default=Path('dist'))
    args = parser.parse_args()
    try:
        build(args.profile, args.bundle_id, args.output)
    except (ValueError, OSError, plistlib.InvalidFileException, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
