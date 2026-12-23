"""Checks submitted device profiles. Usage: check_profiles.py <folder> <path> [<path> ...]
Paths are relative to the folder. Exits with 1 if anything should not be merged. Uses only Python's own library."""
import hashlib, json, re, sys
from pathlib import Path

MAX_BYTES = 200_000
TYPES = {'button', 'axis', 'hat up', 'hat right', 'hat down', 'hat left'}
# Things that could point to a person or a PC. Library.cs in the app looks for the same ones.
PERSONAL = {
    'a web address': r'(?i:https?:|www\.)',
    'an email address': r'[^\s@"]+@[^\s@"]+\.[A-Za-z]{2,}',
    'a device ID': r'[0-9A-Fa-f]{8}-?[0-9A-Fa-f]{4}-?[0-9A-Fa-f]{4}-?[0-9A-Fa-f]{4}-?[0-9A-Fa-f]{12}',
    'a folder path': r'[A-Za-z]:[\\/]|\\\\|/(?:Users|home)/',
    'a hardware path': r'(?i:vid_[0-9a-f]{4}|pid_[0-9a-f]{4})',
    'a long number, such as a serial or phone number': r'[0-9](?:[ ()-]{0,2}[0-9]){6,}|[0-9]{3}\.[0-9]{3}\.[0-9]{4}',
}

class Bad(Exception): pass

def need(ok, why):
    if not ok: raise Bad(why)

def fields(d, names, what):
    need(isinstance(d, dict) and set(d) == set(names), f'{what} must hold exactly: {", ".join(names)}')

def text(v, limit, what):
    need(isinstance(v, str) and len(v) <= limit and v.isprintable(), f'{what} is not plain text of up to {limit} characters')
    for name, pattern in PERSONAL.items(): need(not re.search(pattern, v), f'{what} seems to contain {name}')
    return v

def once(pairs):
    need(len({k for k, _ in pairs}) == len(pairs), 'an entry is named twice')
    return dict(pairs)

def folder(device): return re.sub('[^A-Za-z0-9]+', '-', device).strip('-')

def profile_id(p):
    rows = sorted(f"{s['control']}|{s['role']}|{int(s['springsBack'])}|" + ';'.join(f"{x['part']} {x['type']} {x['number']} {int(x['on'])}" for x in s['signals']) for s in p['steps'])
    return hashlib.sha256((p['device'] + '\n' + '\n'.join(rows)).encode()).hexdigest()[:12]

def check(root, path):
    m = re.fullmatch(r'profiles/([A-Za-z0-9-]{1,80})/([0-9a-f]{12})\.fdprofile', path)
    need(m, 'only new files named profiles/<device>/<id>.fdprofile can be submitted')
    file = root / path
    need(file.is_file() and not any(q.is_symlink() for q in (file, *file.parents)), 'not an ordinary file')
    need(file.stat().st_size <= MAX_BYTES, 'too large')
    try: p = json.loads(file.read_bytes().decode('utf-8-sig'), object_pairs_hook=once)
    except (ValueError, RecursionError): raise Bad('not readable. Was all of it pasted?') from None
    fields(p, ['format', 'version', 'device', 'created', 'connection', 'steps'], 'the profile')
    need(p['format'] == 'flight-desk-device' and type(p['version']) is int and p['version'] == 2, 'unknown format or version')
    text(p['device'], 80, 'the device name'); text(p['connection'], 200, 'the connection note')
    need(isinstance(p['created'], str) and re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', p['created']), 'the date is not a date')
    need(isinstance(p['steps'], list) and 0 < len(p['steps']) <= 1000, 'no steps, or too many')
    seen, heard = set(), 0
    for s in p['steps']:
        fields(s, ['control', 'role', 'springsBack', 'signals'], 'each step')
        key = text(s['control'], 80, 'a control name'), text(s['role'], 40, 'a position name')
        need(key not in seen, f'{key[0]}, {key[1]} is listed twice'); seen.add(key)
        need(type(s['springsBack']) is bool and isinstance(s['signals'], list) and len(s['signals']) <= 16, 'a step is malformed')
        for x in s['signals']:
            fields(x, ['part', 'type', 'number', 'on'], 'each signal'); heard += 1
            need(isinstance(x['part'], str) and re.fullmatch('[A-H]', x['part']) and isinstance(x['type'], str) and x['type'] in TYPES
                 and type(x['number']) is int and 1 <= x['number'] <= 256 and type(x['on']) is bool, 'a signal is malformed')
    need(heard, 'no signals')
    need(m[1] == folder(p['device']), f"it belongs in profiles/{folder(p['device'])}")
    need(m[2] == profile_id(p), 'the contents do not match the file name. Was it edited after the app made it?')
    return p['device'], len(p['steps'])

def main(root, paths):
    failed = not paths
    if not paths: print('FAIL no profile was submitted')
    for path in paths:
        try: device, steps = check(Path(root).resolve(), path); print(f'OK   {device}, {steps} steps')
        except Bad as why: failed = True; print(f'FAIL {ascii(path)}: {why}')
    return int(failed)

if __name__ == '__main__': sys.exit(main(sys.argv[1], sys.argv[2:]))
