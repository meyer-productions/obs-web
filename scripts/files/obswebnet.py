"""OBS-Web network settings (eth0: DHCP or static IPv4) – shared by the panel and `obs-web-net`.

Proxmox rewrites /etc/systemd/network/eth0.network and /etc/resolv.conf on every container start
(from the CT config, here ip=dhcp). A file is left alone while a marker `.pve-ignore.<name>` exists
next to it – that is how a static address set in OBS-Web survives restarts. DHCP removes the markers
again, so Proxmox manages the network as before.

Safety net for changes from the panel (a wrong address/gateway would lock everybody out):
  - the previous address stays on eth0 as a second address while the change is pending
  - the new address must be confirmed from a browser connected to it within CONFIRM_SECONDS
  - otherwise the previous files are restored automatically (also after a panel or container restart)
The console command applies immediately (whoever sits at the Proxmox console does not need a net).
"""
import ipaddress
import json
import os
import re
import subprocess
import threading
import time

IFACE = 'eth0'
NET_FILE = '/etc/systemd/network/eth0.network'
NET_IGNORE = '/etc/systemd/network/.pve-ignore.eth0.network'
RESOLV = '/etc/resolv.conf'
RESOLV_IGNORE = '/etc/.pve-ignore.resolv.conf'
STATE_DIR = '/var/lib/obs-web'
RESOLV_PVE = STATE_DIR + '/resolv.conf.pve'   # what Proxmox wrote before OBS-Web took over
PENDING = STATE_DIR + '/net-pending.json'
CONFIRM_SECONDS = 180
MARK = '# managed by OBS-Web (Settings > Network, obs-web-net)'
LOCK = threading.RLock()


class NetError(Exception):
    pass


# =========================================================================== read

def _run(cmd, timeout=15):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def _read(path):
    try:
        with open(path, encoding='utf-8') as f:
            return f.read()
    except OSError:
        return None


def live():
    """What the interface really has right now."""
    out = {'addresses': [], 'dynamic': [], 'gateway': '', 'mac': ''}
    try:
        for link in json.loads(_run(['ip', '-j', 'addr', 'show', 'dev', IFACE]).stdout or '[]'):
            out['mac'] = link.get('address', '')
            for a in link.get('addr_info', []):
                if a.get('family') == 'inet':
                    out['addresses'].append(f"{a['local']}/{a['prefixlen']}")
                    if a.get('dynamic'):
                        out['dynamic'].append(a['local'])
        routes = json.loads(_run(['ip', '-j', '-4', 'route', 'show', 'default', 'dev', IFACE]).stdout or '[]')
        out['gateway'] = routes[0].get('gateway', '') if routes else ''
    except (ValueError, OSError, subprocess.SubprocessError):
        pass
    return out


def _resolv_values():
    dns, search = [], ''
    for line in (_read(RESOLV) or '').splitlines():
        p = line.split()
        if len(p) >= 2 and p[0] == 'nameserver':
            dns.append(p[1])
        elif len(p) >= 2 and p[0] in ('search', 'domain'):
            search = ' '.join(p[1:])
    return dns, search


def configured():
    """The configuration as written in the files (mode, address/prefix, gateway, dns, search)."""
    text = _read(NET_FILE) or ''
    dns, search = _resolv_values()
    cfg = {'mode': 'dhcp', 'address': '', 'prefix': 24, 'gateway': '', 'dns': dns, 'search': search}
    if os.path.exists(NET_IGNORE) and not re.search(r'^\s*DHCP\s*=\s*(ipv4|yes|true)', text, re.M | re.I):
        cfg['mode'] = 'static'
        # first [Address] block = the configured address (a second one is the temporary previous address)
        m = re.search(r'^\s*Address\s*=\s*([\d.]+)/(\d+)', text, re.M)
        if m:
            cfg['address'], cfg['prefix'] = m.group(1), int(m.group(2))
        g = re.search(r'^\s*Gateway\s*=\s*([\d.]+)', text, re.M)
        cfg['gateway'] = g.group(1) if g else ''
    return cfg


def mask(prefix):
    return str(ipaddress.IPv4Network(f'0.0.0.0/{prefix}').netmask)


# =========================================================================== validate

def _ip(value, label):
    try:
        ip = ipaddress.IPv4Address(str(value).strip())
    except ValueError:
        raise NetError(f'{label}: not a valid IPv4 address.')
    if ip.is_loopback or ip.is_multicast or ip.is_unspecified or ip.is_link_local or ip.is_reserved:
        raise NetError(f'{label}: this address is not allowed.')
    return ip


def _prefix(value):
    v = str(value).strip().lstrip('/')
    try:
        p = int(v) if v.isdigit() else ipaddress.IPv4Network(f'0.0.0.0/{v}').prefixlen
    except ValueError:
        raise NetError('Subnet mask: e.g. 255.255.255.0 or 24.')
    if not 8 <= p <= 30:
        raise NetError('Subnet mask: /8 to /30 are allowed (255.0.0.0 to 255.255.255.252).')
    return p


def validate(data):
    mode = data.get('mode')
    if mode == 'dhcp':
        return {'mode': 'dhcp'}
    if mode != 'static':
        raise NetError('Unknown mode.')
    addr = _ip(data.get('address', ''), 'IP address')
    prefix = _prefix(data.get('prefix', '24'))
    net = ipaddress.IPv4Network(f'{addr}/{prefix}', strict=False)
    if addr in (net.network_address, net.broadcast_address):
        raise NetError('IP address: the network or broadcast address is not possible.')
    gw = _ip(data.get('gateway', ''), 'Gateway')
    if gw not in net:
        raise NetError(f'Gateway {gw} is not in the network {net}.')
    if gw == addr:
        raise NetError('Gateway and IP address must not be the same.')
    dns = [str(_ip(d, 'DNS server')) for d in data.get('dns', []) if str(d).strip()][:3]
    if not dns:
        raise NetError('At least one DNS server is required (often the gateway).')
    search = ' '.join(str(data.get('search', '')).split())[:120]
    if search and not re.fullmatch(r'[A-Za-z0-9.-]+( [A-Za-z0-9.-]+)*', search):
        raise NetError('Search domain: only letters, digits, dot and hyphen.')
    return {'mode': 'static', 'address': str(addr), 'prefix': prefix, 'gateway': str(gw), 'dns': dns,
            'search': search}


def in_use(address):
    """Does another device answer on this address? (ping + neighbour table; DAD in networkd as well)"""
    if any(a.split('/')[0] == address for a in live()['addresses']):
        return False
    _run(['ping', '-c', '2', '-W', '1', '-I', IFACE, address], timeout=6)
    neigh = _run(['ip', 'neigh', 'show', address, 'dev', IFACE]).stdout
    return bool(re.search(r'lladdr \S+ (REACHABLE|STALE|DELAY|PROBE)', neigh))


# =========================================================================== write

def _network_text(cfg, keep=None):
    lines = [MARK, '[Match]', f'Name = {IFACE}', '', '[Network]',
             f'Description = Interface {IFACE} configured by OBS-Web', 'IPv6AcceptRA = false']
    if cfg['mode'] == 'dhcp':
        lines.append('DHCP = ipv4')
    else:
        lines.append(f"Gateway = {cfg['gateway']}")
        lines += [f'DNS = {d}' for d in cfg['dns']]
        if cfg.get('search'):
            lines.append(f"Domains = {cfg['search']}")
        lines += ['', '[Address]', f"Address = {cfg['address']}/{cfg['prefix']}", 'DuplicateAddressDetection = ipv4']
    if keep:  # previous address, only while the change is pending
        lines += ['', '# previous address – removed when the change is confirmed', '[Address]', f'Address = {keep}']
    return '\n'.join(lines) + '\n'


def _write(path, text, mode=0o644):
    tmp = path + '.obsweb.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(text)
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def _touch(path):
    with open(path, 'a', encoding='utf-8'):
        pass


def _rm(path):
    try:
        os.remove(path)
    except FileNotFoundError:
        pass


def snapshot():
    return {'net': _read(NET_FILE), 'resolv': _read(RESOLV),
            'net_ignore': os.path.exists(NET_IGNORE), 'resolv_ignore': os.path.exists(RESOLV_IGNORE)}


def _restore(snap):
    if snap.get('net') is not None:
        _write(NET_FILE, snap['net'])
    if snap.get('resolv') is not None:
        _write(RESOLV, snap['resolv'])
    for path, keep in ((NET_IGNORE, snap.get('net_ignore')), (RESOLV_IGNORE, snap.get('resolv_ignore'))):
        _touch(path) if keep else _rm(path)


def _write_cfg(cfg, keep=None):
    os.makedirs(STATE_DIR, mode=0o700, exist_ok=True)
    if cfg['mode'] == 'static':
        if not os.path.exists(RESOLV_IGNORE) and (_read(RESOLV) or '').strip():
            _write(RESOLV_PVE, _read(RESOLV), 0o600)
        _touch(NET_IGNORE)
        _touch(RESOLV_IGNORE)
        _write(NET_FILE, _network_text(cfg, keep))
        resolv = [MARK]
        if cfg.get('search'):
            resolv.append(f"search {cfg['search']}")
        resolv += [f'nameserver {d}' for d in cfg['dns']]
        _write(RESOLV, '\n'.join(resolv) + '\n')
    else:
        _write(NET_FILE, _network_text(cfg, keep))
        _rm(NET_IGNORE)  # Proxmox manages eth0.network again from the next container start on
        pve = _read(RESOLV_PVE)
        if pve and os.path.exists(RESOLV_IGNORE):
            _write(RESOLV, pve)
        _rm(RESOLV_IGNORE)


def _reload():
    _run(['networkctl', 'reload'])
    _run(['networkctl', 'reconfigure', IFACE])
    for _ in range(16):  # up to ~8 s for the address to come back (DAD, DHCP)
        if live()['addresses']:
            break
        time.sleep(0.5)


# =========================================================================== pending change (panel)

def pending():
    try:
        with open(PENDING, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _save_pending(p):
    os.makedirs(STATE_DIR, mode=0o700, exist_ok=True)
    _write(PENDING, json.dumps(p), 0o600)


def same(a, b):
    keys = ('mode', 'address', 'prefix', 'gateway', 'dns', 'search')
    if a['mode'] == b['mode'] == 'dhcp':
        return True
    return all(a.get(k) == b.get(k) for k in keys)


def start_change(new, current_host):
    """Apply `new` with the safety net. current_host = address the browser uses right now."""
    with LOCK:
        if pending():
            raise NetError('A change is already waiting for confirmation.')
        if same(new, configured()):
            raise NetError('No change compared to the current settings.')
        if new['mode'] == 'static' and in_use(new['address']):
            raise NetError(f"The address {new['address']} is already in use on the network.")
        cur = live()
        keep = next((a for a in cur['addresses'] if a.split('/')[0] == current_host), None) \
            or (cur['addresses'][0] if cur['addresses'] else None)
        if keep and new['mode'] == 'static' and keep.split('/')[0] == new['address']:
            keep = None  # same address, only gateway/DNS/mask change
        snap = snapshot()
        _save_pending({'deadline': time.time() + CONFIRM_SECONDS, 'snapshot': snap, 'new': new,
                       'keep': keep, 'started': time.time()})
        return keep


def activate():
    """Second half of start_change (runs after the HTTP response was sent)."""
    with LOCK:
        p = pending()
        if not p:
            return
        _write_cfg(p['new'], p.get('keep'))
        _reload()


def targets(p=None):
    """Addresses from which the pending change may be confirmed."""
    p = p or pending()
    if not p:
        return []
    if p['new']['mode'] == 'static':
        return [p['new']['address']]
    keep = (p.get('keep') or '').split('/')[0]
    cur = live()
    return [a for a in cur['dynamic'] if a != keep] or [a for a in cur['dynamic']]


def confirm(host):
    with LOCK:
        p = pending()
        if not p:
            raise NetError('There is no pending change.')
        if host not in targets(p):
            raise NetError('Please confirm through the new address – that proves it works.')
        _write_cfg(p['new'])  # without the previous address
        _rm(PENDING)
        _reload()


def revert(reason=''):
    with LOCK:
        p = pending()
        if not p:
            return False
        _restore(p['snapshot'])
        _rm(PENDING)
        _reload()
        if reason:
            print(f'obs-web-net: previous network settings restored ({reason})', flush=True)
        return True


def watchdog():
    """Panel thread: restore the previous settings when a change was not confirmed in time."""
    def loop():
        while True:
            try:
                p = pending()
                if p and time.time() > p['deadline']:
                    revert('not confirmed in time')
            except Exception as e:  # noqa: BLE001 – keep watching
                print(f'obs-web-net watchdog: {e}', flush=True)
            time.sleep(2)
    threading.Thread(target=loop, daemon=True).start()


def apply_now(new):
    """Console: apply immediately, without the safety net."""
    with LOCK:
        _rm(PENDING)
        _write_cfg(new)
        _reload()


def state(host=''):
    """Everything the panel shows."""
    p = pending()
    cfg = configured()
    out = {'configured': cfg, 'masks': {p: mask(p) for p in range(8, 31)}, 'live': live(), 'pending': None}
    if p:
        t = targets(p)
        out['pending'] = {'remaining': max(0, int(p['deadline'] - time.time())), 'new': p['new'],
                          'targets': t, 'here': host in t, 'keep': p.get('keep')}
    return out
