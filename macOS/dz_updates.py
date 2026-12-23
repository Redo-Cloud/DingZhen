"""Only version information travels from the website to the app."""
import datetime
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time
from contextlib import contextmanager

HOST = 'tingyunlai.top'
FEED = '/updates/latest.json'
LIMIT = 32768
PLATFORMS = ('macOS-arm64', 'macOS-Intel-beta', 'Windows-x64')


def target():
    import platform
    if sys.platform == 'win32':
        return 'Windows-x64'
    return 'macOS-arm64' if platform.machine() == 'arm64' else 'macOS-Intel-beta'


def page():
    return 'https://' + HOST + '/?platform=' + target() + '#downloads'


def version(s):
    if not re.fullmatch(r'(0|[1-9][0-9]{0,4})(\.(0|[1-9][0-9]{0,4})){2}', s):
        raise ValueError('invalid version')
    return tuple(map(int, s.split('.')))


def validate(doc):
    if doc['schema'] != 1:
        raise ValueError('schema')
    for key in PLATFORMS:
        r = doc['releases'][key]
        version(r['version'])
        if not re.fullmatch('[0-9a-f]{64}', r['sha256']):
            raise ValueError('digest')
        changes = r['changes']
        if not isinstance(changes, list) or not 1 <= len(changes) <= 4:
            raise ValueError('changes')
        for text in changes:
            if not isinstance(text, str) or not text.strip() or len(text)>60 or not text.isprintable():
                raise ValueError('invalid text')
    return doc


def fetch():
    import http.client
    import ssl
    ca = Path(__file__).resolve().parent / 'third_party' / 'certifi' / 'cacert.pem'
    context = ssl.create_default_context(cafile=str(ca))
    conn = http.client.HTTPSConnection(HOST, timeout=5, context=context)
    try:
        conn.request('GET', FEED, headers={'Accept': 'application/json', 'Connection': 'close'})
        res = conn.getresponse()
        if res.status != 200:
            raise ValueError('status')
        data = res.read(LIMIT + 1)
        if len(data)>LIMIT:
            raise ValueError('oversize')
        return json.loads(data.decode('utf-8'))
    finally:
        conn.close()


def today():
    return datetime.date.today().isoformat()


def cached(path):
    try:
        with path.open('rb') as f:
            doc = json.loads(f.read(LIMIT*2))
        if doc['day'] == today():
            return validate(doc['data'])
    except Exception:
        pass


def save(path, doc):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        tmp = Path(f.name)
    try:
        tmp.write_text(json.dumps(dict(day=today(), data=doc),ensure_ascii=False), encoding='utf8')
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


@contextmanager
def single_writer(path):
    """Coordinate concurrent launches. OS releases the lock on process exit."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        handle = path.with_suffix('.lock').open('a+b')
    except OSError:
        yield True
        return
    with handle:
        try:
            if sys.platform == 'win32':
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield False
        else:
            yield True


def _newer(doc, current):
    release = doc['releases'][target()]
    if version(release['version']) > version(current):
        return release


def check_manual(directory, current, *, load=None):
    """Bypass the daily cache. None means a verified non-newer release, errors propagate."""
    path = Path(directory) / 'updates.json'
    with single_writer(path) as owner:
        if not owner:
            raise BlockingIOError('update check in progress')
        doc = validate((fetch if load is None else load)())
        release = _newer(doc, current)
        try:
            save(path, doc)
        except OSError:
            pass  # A read-only profile must not prevent a valid check.
        return release


def check(directory, current, *, load=None, pause=time.sleep):
    if load is None:
        load = fetch
    path = Path(directory) / 'updates.json'
    doc = cached(path)
    if not doc:
        with single_writer(path) as owner:
            if not owner:
                for _ in range(45):
                    pause(1)
                    doc = cached(path)
                    if doc:
                        break
            else:
                doc = cached(path)
                if not doc:
                    for delay in (0, 5, 20):
                        if delay:
                            pause(delay)
                        try:
                            doc = validate(load())
                        except Exception:
                            continue
                        try:
                            save(path, doc)
                        except OSError:
                            pass
                        break
    if doc:
        return _newer(doc, current)
