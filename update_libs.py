#!/usr/bin/env python3
# update_libs.py
# pylint: disable=line-too-long,missing-function-docstring,missing-module-docstring
#
# Retrieve the versions of packages from Arch Linux's (inc. AUR) and Alpine's repositories.
# Also try to extract versions from some download sites like basic mirrors.
#
# The code in documentation comments can also be used to test the functions by
# running "python -m doctest update_libs.py -v".
#   The "str" call is only needed to make the test pass on Python, you
#   do not need to include it when using this function.

import hashlib
import os
import re
import sys

from collections.abc import Callable
from functools import lru_cache

import requests
import toml

from natsort import natsorted

HEADERS = {
    'User-Agent': 'curl/8.22.0',
    'Accept': '*/*',
}

SESSION = requests.Session()
SESSION.headers.update(HEADERS)

def convert_version(ver: str):
    """Convert package versions to change `_` to `.`

    >>> convert_version('8_20_0')
    '8.20.30'
    >>> convert_version('3_53_1')
    '3.39.3'
    """

    return ver.replace("_", ".")
    # matches = re.match(r'(\d+)[\._](\d+)[\._](\d+)', ver)
    # return f'{int(matches.group(1)):d}{int(matches.group(2)):02d}{int(matches.group(3)):02d}00'


def pkgver(package: str):
    """Retrieve the current version of the package in Arch Linux repos
    API documentation: https://wiki.archlinux.org/index.php/Official_repositories_web_interface

    >>> str(pkgver('zlib'))
    '1.3.1'
    """

    # Though the URL contains "/search/", this only returns exact matches (see API documentation)
    url = f'https://archlinux.org/packages/search/json/?name={package}'
    with SESSION.get(url, stream=False, timeout=(2, 3)) as res:
        metadata = res.json()

    try:
        return metadata['results'][0]['pkgver']
    except IndexError:
        return 'Package not found'


def aurver(package: str):
    """Retrieve the current version of the package in AUR Arch Linux repos
    API documentation: https://wiki.archlinux.org/title/Aurweb_RPC_interface

    >>> str(aurver('mariadb-connector-c'))
    '3.3.7'
    """

    url = f'https://aur.archlinux.org/rpc/?v=5&type=info&arg[]={package}'
    with SESSION.get(url, stream=False, timeout=(2, 3)) as res:
        metadata = res.json()

    try:
        return metadata['results'][0]['Version'].rsplit('-', 1)[0]
    except IndexError:
        return 'Package not found'


def alpinever(package: str):
    """Retrieve the current version of the package in Alpine repos

    >>> str(alpinever('mariadb-connector-c'))
    '3.4.6'
    """

    try:
        url = f'https://gitlab.alpinelinux.org/alpine/aports/-/raw/master/main/{package}/APKBUILD?inline=false'
        max_bytes = 1024
        chunks: list[str] = []
        seen = 0

        with SESSION.get(url, stream=True, timeout=(2, 3)) as res:
            res.raise_for_status()
            if not res.encoding:
                res.encoding = 'utf-8'

            for chunk in res.iter_content(chunk_size=max_bytes, decode_unicode=True):
                if not chunk:
                    break
                chunks.append(chunk)
                seen += len(chunk)
                if seen >= max_bytes:
                    break

            apkbuild = ''.join(chunks)[:max_bytes]

        matches = re.search(r'pkgver=(.*)\n', apkbuild, re.MULTILINE)
        return f'{matches.group(1)}'
    except requests.exceptions.RequestException:
        return 'Package not found'


def mirrorver(site: str, href_prefix: str, strip_prefix: str | None = None, re_postfix: str | None =r'[\/]?\"'):
    # pylint: disable=anomalous-backslash-in-string
    """Retrieve the current version of the package in Alpine repos
    >>> str(mirrorver('https://archive.mariadb.org/?C=M&O=D', r'connector-c-3\\.3\\.', 'connector-c-', r'\\/'))
    '3.3.8'

    >>> str(mirrorver('https://www.sqlite.org/chronology.html', r'releaselog\\/\\d_\\d+\\_\\d+', r'releaselog/', r'\\.html'))
    '3_46_0'
    """

    try:
        cache_key = f'cached_data_{site}'
        if not hasattr(mirrorver, cache_key):
            max_bytes = 20480
            chunks: list[str] = []
            seen = 0

            with SESSION.get(site, stream=True, timeout=(2, 3)) as res:
                res.raise_for_status()
                if not res.encoding:
                    res.encoding = 'utf-8'

                for chunk in res.iter_content(chunk_size=4096, decode_unicode=True):
                    if not chunk:
                        break
                    chunks.append(chunk)
                    seen += len(chunk)
                    if seen >= max_bytes:
                        break

                site_data = ''.join(chunks)[:max_bytes]
                setattr(mirrorver, cache_key, site_data)

        site_html = getattr(mirrorver, cache_key)
        matches_raw = re.findall(fr'href=\"({href_prefix}.*?){re_postfix}', site_html, re.MULTILINE)
        matches: list[str] = []
        for match in matches_raw:
            if isinstance(match, tuple):
                matches.append(match[len(match)-1])
            elif isinstance(match, str):
                matches.append(match)

        latest_version = natsorted(matches).pop().replace(strip_prefix, '')
        return f'{latest_version}'
    except requests.exceptions.RequestException:
        return 'Package not found'
    except IndexError:
        return 'No version found'


@lru_cache(maxsize=None)
def github_api(path: str):
    """Retrieve JSON from the GitHub API

    Unauthenticated requests are limited to 60 per hour, set GITHUB_TOKEN to raise this limit.
    """

    # Only add the token here, and not to SESSION, to prevent sending it to other sites
    token = os.environ.get('GITHUB_TOKEN')
    headers = {'Authorization': f'Bearer {token}'} if token else {}
    with SESSION.get(f'https://api.github.com/{path}', headers=headers, timeout=(5, 15)) as res:
        res.raise_for_status()
        return res.json()


def githubver(repo: str, version_filter: str = r'.*', strip_prefix: str | None = None):
    """Retrieve the current version of the package based upon tags from github

    >>> str(githubver('openssl/openssl', r'3\\.0\\.', r'openssl-'))
    '3.0.15'
    """

    try:
        metadata = github_api(f'repos/{repo}/tags?per_page=50')

        matches = [item['name'] for item in metadata if re.search(version_filter, item['name'])]
        latest_version = natsorted(matches).pop().replace(strip_prefix, '')
        return f'{latest_version}'
    except requests.exceptions.RequestException as err:
        print(f'{repo}: {err}', file=sys.stderr)
        return 'Package not found'
    except IndexError:
        return 'No version found'


def rustup_version():
    """
    Retrieve the current version of Rustup from https://static.rust-lang.org/rustup/release-stable.toml

    :return: The current Rustup version

    >>> str(rustup_version())
    '1.27.1'
    """

    with SESSION.get('https://static.rust-lang.org/rustup/release-stable.toml', stream=False, timeout=(2, 3)) as res:
        metadata = toml.loads(res.text)

    return metadata['version']


def libxml2ver(site: str):
    """Retrieve the current version of libmxl2

    >>> str(libxml2ver('https://download.gnome.org/sources/libxml2/cache.json'))
    '2.12.7'
    """

    with SESSION.get(site, stream=False, timeout=(2, 3)) as res:
        metadata = res.json()

    try:
        versions = metadata[2]['libxml2']
        latest_version = natsorted(versions).pop()
        return f'{latest_version}'
    except IndexError:
        return 'libxml2 versions not found'


def sqlite_release():
    """Retrieve the current version of SQLite, including the SHA3-256 hash and the year used in the download URL

    SQLite provides a machine-readable CSV inside a comment on the download page:
      PRODUCT,VERSION,RELATIVE-URL,SIZE-IN-BYTES,SHA3-HASH
    """

    try:
        with SESSION.get('https://www.sqlite.org/download.html', timeout=(5, 15)) as res:
            res.raise_for_status()
            match = re.search(
                r'^PRODUCT,([\d.]+),(\d{4})/sqlite-autoconf-\d+\.tar\.gz,\d+,([0-9a-f]{64})\s*$',
                res.text,
                re.MULTILINE,
            )
    except requests.exceptions.RequestException as err:
        print(f'sqlite: {err}', file=sys.stderr)
        return 'Package not found'

    if not match:
        return 'No version found'

    ver, year, sha3 = match.groups()
    return ver, {'sha3_256': sha3, 'year': year}


def with_hashes(ver: str, **lookups: Callable[[str], str]):
    """Combine a version with one or more hashes

    Every keyword is used as label, and its function is called with the found version.
    A failed lookup never prevents the other packages from being printed.

    >>> with_hashes('1.2.3', sha256=lambda v: f'hash-of-{v}')
    ('1.2.3', {'sha256': 'hash-of-1.2.3'})
    >>> with_hashes('Package not found', sha256=lambda v: f'hash-of-{v}')
    ('Package not found', {})
    """

    hash_dict: dict[str, str] = {}
    if ver[:1].isdigit():
        for label, lookup in lookups.items():
            try:
                hash_dict[label] = lookup(ver)
            except (requests.exceptions.RequestException, LookupError) as err:
                print(f'{label} for version {ver}: {err}', file=sys.stderr)
                hash_dict[label] = 'Hash not found'

    return ver, hash_dict


def checksum_file(url: str, filename: str | None = None):
    """Retrieve a SHA256 hash from a checksum file published by the project
    The filename defaults to the name of the checksum file without `.sha256`

    >>> checksum_file('https://ftp.postgresql.org/pub/source/v18.7/postgresql-18.7.tar.bz2.sha256')
    '441dfae4280cae3e0425e5f876f80559fb0731c140f1aae22b3e5a54d0411bfd'
    """

    filename = filename or url.rsplit('/', 1)[-1].removesuffix('.sha256')
    with SESSION.get(url, timeout=(5, 15)) as res:
        res.raise_for_status()

        # Either `<hash>`, `<hash>  <file>`, `<hash> *<file>` or `<hash>  ./<file>`
        for line in res.text.splitlines():
            match = re.fullmatch(r'([0-9a-f]{64})(?:\s+\*?(?:\./)?(\S+))?\s*', line)
            if match and match.group(2) in (None, filename):
                return match.group(1)

    raise LookupError(f'{filename} not found in {url}')


def github_digest(repo: str, tag: str, asset: str):
    """Retrieve the SHA256 hash GitHub calculated for an uploaded release asset
    This is not available for the generated `/archive/refs/tags/` files

    >>> github_digest('madler/zlib', 'v1.4', 'zlib-1.4.tar.xz')
    '4f11c512053d7bab8d9e9b89bde3575add3e4c50a383b42ef6cb837035fc5a7c'
    """

    for item in github_api(f'repos/{repo}/releases/tags/{tag}')['assets']:
        if item['name'] == asset and (item.get('digest') or '').startswith('sha256:'):
            return item['digest'].removeprefix('sha256:')

    raise LookupError(f'No digest for {asset} in {repo} {tag}')


def homebrew_hash(formula: str, url: str):
    """Retrieve the SHA256 hash from Homebrew, only if it is for exactly the same download URL"""

    with SESSION.get(f'https://formulae.brew.sh/api/formula/{formula}.json', timeout=(5, 15)) as res:
        res.raise_for_status()
        stable = res.json()['urls']['stable']

    if stable['url'] != url:
        raise LookupError(f'Homebrew uses {stable["url"]} instead of {url}')
    return stable['checksum']


def download_hash(url: str):
    """Download a file and calculate the SHA256 hash, only use this for small files without a published hash"""

    sha256 = hashlib.sha256()
    with SESSION.get(url, stream=True, timeout=(5, 15)) as res:
        res.raise_for_status()
        # Use the raw stream, since iter_content() could decompress the data
        for chunk in res.raw.stream(65536, decode_content=False):
            sha256.update(chunk)

    return sha256.hexdigest()


def postgresql_hash(ver: str):
    return checksum_file(f'https://ftp.postgresql.org/pub/source/v{ver}/postgresql-{ver}.tar.bz2.sha256')


def sccache_hash(ver: str, arch: str):
    return checksum_file(f'https://github.com/mozilla/sccache/releases/download/v{ver}/sccache-v{ver}-{arch}-unknown-linux-musl.tar.gz.sha256')


if __name__ == '__main__':
    PACKAGES: dict[str, str | tuple[str, dict[str, str]]] = {
        # Print the latest versions available from there main mirrors/release-pages
        'SCCACHE': with_hashes(
            githubver('mozilla/sccache', r'v\d\..*', r'v'),
            x86_64=lambda v: sccache_hash(v, 'x86_64'),
            aarch64=lambda v: sccache_hash(v, 'aarch64'),
        ),
        'FORITFY': with_hashes(
            githubver('jvoisin/fortify-headers', r'\d\..*', r''),
            sha256=lambda v: download_hash(f'https://github.com/jvoisin/fortify-headers/archive/refs/tags/{v}.tar.gz'),
        ),
        'ZLIB': with_hashes(
            mirrorver('https://zlib.net/', r'zlib-\d\.\d+', r'zlib-', r'\.tar\.gz'),
            sha256=lambda v: github_digest('madler/zlib', f'v{v}', f'zlib-{v}.tar.xz'),
        ),
        'SSL': with_hashes(
            githubver('openssl/openssl', r'openssl-3\.5\..*', r'openssl-'),
            sha256=lambda v: checksum_file(f'https://github.com/openssl/openssl/releases/download/openssl-{v}/openssl-{v}.tar.gz.sha256'),
        ),
        'AWS-LC': with_hashes(
            githubver('aws/aws-lc', r'v\d\..*', r'v'),
            sha256=lambda v: homebrew_hash('aws-lc', f'https://github.com/aws/aws-lc/archive/refs/tags/v{v}.tar.gz'),
        ),
        'CURL': with_hashes(
            convert_version(githubver('curl/curl', r'^curl-\d_', 'curl-')),
            sha256=lambda v: github_digest('curl/curl', f'curl-{v.replace(".", "_")}', f'curl-{v}.tar.xz'),
        ),
        'PQ_15': with_hashes(mirrorver('https://ftp.postgresql.org/pub/source/', r'v15\.', 'v'), sha256=postgresql_hash),
        'PQ_16': with_hashes(mirrorver('https://ftp.postgresql.org/pub/source/', r'v16\.', 'v'), sha256=postgresql_hash),
        'PQ_17': with_hashes(mirrorver('https://ftp.postgresql.org/pub/source/', r'v17\.', 'v'), sha256=postgresql_hash),
        'PQ_18': with_hashes(mirrorver('https://ftp.postgresql.org/pub/source/', r'v18\.', 'v'), sha256=postgresql_hash),
        'PQ_19': with_hashes(mirrorver('https://ftp.postgresql.org/pub/source/', r'v19\.', 'v'), sha256=postgresql_hash),
        'SQLITE': sqlite_release(),
        'MARIADB': with_hashes(
            mirrorver('https://archive.mariadb.org/?C=M&O=D', r'connector-c-3\.4\.+', 'connector-c-', r'\/'),
            # This is the hash of the archive.mariadb.org tarball, not of the GitHub tag archive
            sha256=lambda v: checksum_file(f'https://archive.mariadb.org/connector-c-{v}/sha256sums.txt', f'mariadb-connector-c-{v}-src.tar.gz'),
        ),
        # 'MYSQL': mirrorver('https://dev.mysql.com/downloads/mysql/?tpl=files&os=src&version=8.4', r'\/downloads\/gpg\/\?file=mysql-8.4', r'/downloads/gpg/?file=mysql-', r'\.tar\.gz.*'),
        'LIBXML2': with_hashes(
            githubver('GNOME/libxml2', r'v2\..*', r'v'),
            # This is the hash of the download.gnome.org tarball, not of the GitHub tag archive
            sha256=lambda v: checksum_file(f'https://download.gnome.org/sources/libxml2/{v.rsplit(".", 1)[0]}/libxml2-{v}.sha256sum', f'libxml2-{v}.tar.xz'),
        ),
        # Also print some other version or from other resources just to compare
        '---': '---',
        'SSL3_X': githubver('openssl/openssl', r'openssl-.*', r'openssl-'),
        'SSL3_3': githubver('openssl/openssl', r'openssl-3\.3\..*', r'openssl-'),
        'SSL_ARCH': pkgver('openssl'),
        'CURL_ARCH': pkgver('curl'),
        'ZLIB_ARCH': pkgver('zlib'),
        'RUSTUP': rustup_version(),
        'PQ_ARCH': pkgver('postgresql'),
        'PQ_ALPINE': alpinever('postgresql18'),
        'SQLITE_ARCH': convert_version(pkgver('sqlite')),
        'MARIADB_3_X': mirrorver('https://archive.mariadb.org/?C=M&O=D', r'connector-c-3\.\d+\.', 'connector-c-', r'\/'),
        'MARIADB_ALPINE': alpinever('mariadb-connector-c'),
        'LIBXML2_ARCH': pkgver('libxml2'),
        'LIBXML2_ALPINE': alpinever('libxml2'),
    }

    # Show a list of packages with current versions, and the hashes when available
    for pkg, release in PACKAGES.items():
        if pkg == '---':
            print(f'{pkg}')
            continue

        version, hashes = (release, {}) if isinstance(release, str) else release
        columns = [f'{pkg}="{version}"'.ljust(20), *(f'{label}="{value}"' for label, value in hashes.items())]
        print('  '.join(columns).rstrip())
