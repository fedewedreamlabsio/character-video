#!/usr/bin/env python3
"""Minimal fal.ai queue client (submit -> poll -> download), resumable per job id.

  fal.py run <endpoint> <out_dir> <job_id> '<json args>' [--yes]
JSON string values "@file:<path>" become data URIs; "@upload:<path>" are uploaded to fal storage (public URL). Outputs: <out_dir>/<job_id>.json (record) + every file URL in the result.
Key: the FAL_KEY environment variable, or FAL_KEY_FILE naming a file only you can read (mode 600).

Paid calls need --yes. The record is written before the request is sent, so a job is never submitted twice: rerun
the same command to resume polling. If a submit ended without a clear answer, the record says "unknown"; check the
fal dashboard before you remove it and submit again.
"""
import base64, json, mimetypes, os, sys, time, urllib.request, urllib.error
from pathlib import Path

UA = 'character-video/0.1'


def key():
    if os.environ.get('FAL_KEY'): return os.environ['FAL_KEY']
    if not os.environ.get('FAL_KEY_FILE'): sys.exit('set FAL_KEY, or FAL_KEY_FILE to a file holding the key')
    keyf = Path(os.environ['FAL_KEY_FILE']).expanduser()
    if keyf.stat().st_mode & 0o077: sys.exit(f'{keyf} must be mode 600')
    return keyf.read_text().strip()


def req(method, url, k, body=None):
    r = urllib.request.Request(url, method=method, data=None if body is None else json.dumps(body).encode(),
                               headers={'Authorization': 'Key ' + k, 'Content-Type': 'application/json', 'User-Agent': UA})
    try:
        with urllib.request.urlopen(r, timeout=120) as resp: return resp.status, json.load(resp)
    except urllib.error.HTTPError as e:
        return e.code, {'error': e.read(2000).decode(errors='replace').replace(k, '[K]')}
    except (OSError, ValueError) as e:
        return 0, {'error': f'network: {e}'}


def upload(p, k):
    """fal storage: initiate -> PUT -> public file_url (some models, e.g. Tripo, refuse data URIs)."""
    m = mimetypes.guess_type(p.name)[0] or 'application/octet-stream'
    code, d = req('POST', 'https://rest.alpha.fal.ai/storage/upload/initiate?storage_type=fal-cdn-v3', k, {'content_type': m, 'file_name': p.name})
    if code != 200 or 'upload_url' not in d: sys.exit(f'upload initiate failed: HTTP {code} {str(d)[:300]}')
    r = urllib.request.Request(d['upload_url'], method='PUT', data=p.read_bytes(), headers={'Content-Type': m, 'User-Agent': UA})
    with urllib.request.urlopen(r, timeout=300) as resp:
        if resp.status not in (200, 201, 204): sys.exit(f'upload PUT failed: {resp.status}')
    return d['file_url']


def resolve(o, k=None):
    if isinstance(o, str) and o.startswith('@upload:'):
        return upload(Path(o[8:]).expanduser(), k)
    if isinstance(o, str) and o.startswith('@file:'):
        p = Path(o[6:]).expanduser(); m = mimetypes.guess_type(p.name)[0] or 'application/octet-stream'
        return f'data:{m};base64,' + base64.b64encode(p.read_bytes()).decode()
    if isinstance(o, dict): return {a: resolve(b, k) for a, b in o.items()}
    if isinstance(o, list): return [resolve(x, k) for x in o]
    return o


def urls(o):
    if isinstance(o, dict):
        for a, b in o.items():
            if a == 'url' and isinstance(b, str) and b.startswith('http'): yield b
            else: yield from urls(b)
    elif isinstance(o, list):
        for x in o: yield from urls(x)


def run(endpoint, out, jid, args, yes):
    out = Path(out); out.mkdir(parents=True, exist_ok=True); rec_p = out / f'{jid}.json'; k = key()
    rec = json.loads(rec_p.read_text()) if rec_p.exists() else None
    if rec and rec.get('status') == 'done': print(f'{jid}: already done'); return
    if rec and rec.get('status') in ('unknown', 'submitting'):
        sys.exit(f'{jid}: an earlier submit had an unknown outcome; check the fal dashboard, then remove {rec_p}')
    if not rec or rec.get('status') == 'rejected':
        if not yes: sys.exit('add --yes to submit (paid)')
        rec = {'id': jid, 'endpoint': endpoint, 'status': 'submitting'}; rec_p.write_text(json.dumps(rec))
        code, d = req('POST', f'https://queue.fal.run/{endpoint}', k, resolve(args, k))
        if code not in (200, 201, 202) or 'request_id' not in d:
            rec['status'] = 'rejected' if 400 <= code < 500 else 'unknown'; rec['error'] = f'HTTP {code} {str(d.get("error", d))[:600]}'
            rec_p.write_text(json.dumps(rec, indent=1)); sys.exit(f"{jid}: {rec['status']} {rec['error']}")
        rec.update(status='queued', request_id=d['request_id'], status_url=d.get('status_url'), response_url=d.get('response_url'))
        rec_p.write_text(json.dumps(rec, indent=1))
    t0 = time.time()
    while time.time() - t0 < 1200:
        code, d = req('GET', rec['status_url'], k)
        st = d.get('status') if code in (200, 202) else None
        if st == 'COMPLETED': break
        if code >= 400 and code != 404: rec['status'] = 'failed'; rec['error'] = str(d)[:600]; rec_p.write_text(json.dumps(rec, indent=1)); sys.exit(f'{jid}: failed {d}')
        time.sleep(4)
    else: sys.exit(f'{jid}: still running; rerun to resume (no new charge)')
    code, res = req('GET', rec['response_url'], k)
    if code != 200: rec['status'] = 'failed'; rec['error'] = str(res)[:800]; rec_p.write_text(json.dumps(rec, indent=1)); sys.exit(f'{jid}: result HTTP {code} {res}')
    files = []
    for i, u in enumerate(dict.fromkeys(urls(res))):
        ext = Path(u.split('?')[0]).suffix or '.bin'; dst = out / f'{jid}-{i}{ext}'
        with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA}), timeout=300) as r, dst.open('wb') as f: f.write(r.read())
        files.append(str(dst))
    rec.update(status='done', result=res, files=files); rec_p.write_text(json.dumps(rec, indent=1))
    print(f'{jid}: done', *files, sep='\n  ')


if __name__ == '__main__':
    if len(sys.argv) < 6 or sys.argv[1] != 'run': sys.exit(__doc__)
    run(sys.argv[2], sys.argv[3], sys.argv[4], json.loads(sys.argv[5]), '--yes' in sys.argv)
