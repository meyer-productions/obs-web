#!/usr/bin/env python3
"""OBS-Web – create the LXC on Proxmox and run setup.sh inside it.

    python scripts/provision.py check              read-only: API, node, storage, template, container state
    python scripts/provision.py create             create + start the container (if it does not exist), then setup
    python scripts/provision.py setup              run setup.sh again in the existing container
    python scripts/provision.py recreate --yes     DESTROY the container and build it from scratch

Settings come from .env (see .env.example). The Proxmox certificate is pinned (PVE_FINGERPRINT).
SSH access for the setup uses ~/.ssh/obsweb_ed25519 (created if missing).
"""
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pve  # noqa: E402

E = pve.ENV
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEY = os.path.expanduser('~/.ssh/obsweb_ed25519')
NODE = E.get('PVE_NODE') or sys.exit('PVE_NODE missing in .env')
VMID = int(E.get('CT_VMID') or sys.exit('CT_VMID missing in .env'))
TIMEZONE = E.get('OBSWEB_TIMEZONE') or 'UTC'
LANGUAGE = E.get('OBSWEB_LANGUAGE') or 'en-US'
if not re.fullmatch(r'[A-Za-z0-9_+/-]+', TIMEZONE) or not re.fullmatch(r'[A-Za-z]{2,3}-[A-Za-z]{2,4}', LANGUAGE):
    sys.exit('OBSWEB_TIMEZONE / OBSWEB_LANGUAGE invalid in .env (e.g. Europe/Zurich, de-DE)')
SSH = ['ssh', '-i', KEY, '-o', 'StrictHostKeyChecking=accept-new', '-o', 'ConnectTimeout=5', '-o', 'BatchMode=yes']


def ct_exists():
    return any(g['vmid'] == VMID for g in pve.call('GET', '/cluster/resources?type=vm'))


def template_volid():
    store = E.get('CT_TEMPLATE_STORAGE') or 'local'
    prefix = E.get('CT_TEMPLATE') or 'ubuntu-24.04-standard'
    have = [c['volid'] for c in pve.call('GET', f'/nodes/{NODE}/storage/{store}/content?content=vztmpl')]
    hit = sorted(v for v in have if prefix in v)
    if hit:
        return hit[-1]
    name = sorted(a['template'] for a in pve.call('GET', f'/nodes/{NODE}/aplinfo')
                  if a.get('section') == 'system' and a['template'].startswith(prefix))[-1]
    print(f'Downloading template {name} ...')
    up = pve.call('POST', f'/nodes/{NODE}/aplinfo', {'storage': store, 'template': name})
    if pve.wait(NODE, up) != 'OK':
        sys.exit('template download failed')
    return f'{store}:vztmpl/{name}'


def ct_ip(timeout=180):
    for _ in range(timeout // 3):
        try:
            for i in pve.call('GET', f'/nodes/{NODE}/lxc/{VMID}/interfaces') or []:
                if i.get('name') == 'eth0' and i.get('inet'):
                    return i['inet'].split('/')[0]
        except RuntimeError:
            pass
        time.sleep(3)
    sys.exit('container got no IPv4 address')


def wait_ssh(ip, timeout=120):
    for _ in range(timeout // 3):
        if subprocess.run(SSH + [f'root@{ip}', 'true'], capture_output=True).returncode == 0:
            return
        time.sleep(3)
    sys.exit(f'SSH to {ip} not reachable')


def check():
    v = pve.call('GET', '/version')
    print(f"Proxmox VE {v['version']} – node {NODE}")
    st = pve.call('GET', f'/nodes/{NODE}/status')
    print(f"  CPU {st['cpuinfo']['model']}, RAM {round(st['memory']['total'] / 2**30)} GB")
    gpus = [d for d in pve.call('GET', f'/nodes/{NODE}/hardware/pci') if str(d.get('class', '')).startswith('0x03')]
    for d in gpus:
        print(f"  GPU {d['id']} {d.get('vendor_name')} {d.get('device_name')}")
    if ct_exists():
        cur = pve.call('GET', f'/nodes/{NODE}/lxc/{VMID}/status/current')
        cfg = pve.call('GET', f'/nodes/{NODE}/lxc/{VMID}/config')
        print(f"  CT {VMID} {cfg.get('hostname')}: {cur['status']}, net0 {cfg.get('net0')}, dev0 {cfg.get('dev0', '-')}")
    else:
        print(f'  CT {VMID}: does not exist')


def create():
    if ct_exists():
        print(f'CT {VMID} exists already')
        return
    if not os.path.exists(KEY):
        subprocess.run(['ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-C', 'obs-web-lxc setup', '-f', KEY], check=True)
    net = f"name=eth0,bridge={E.get('CT_BRIDGE') or 'vmbr0'},firewall=0"
    if E.get('CT_HWADDR'):
        net += f",hwaddr={E['CT_HWADDR']}"
    if E.get('CT_VLAN'):
        net += f",tag={E['CT_VLAN']}"
    ip = E.get('CT_IP') or 'dhcp'
    net += f',ip={ip}'
    if ip != 'dhcp' and E.get('CT_GATEWAY'):
        net += f",gw={E['CT_GATEWAY']}"
    params = {
        'vmid': VMID, 'hostname': E.get('CT_HOSTNAME') or 'obs-web', 'ostemplate': template_volid(),
        'cores': int(E.get('CT_CORES') or 4), 'memory': int(E.get('CT_MEMORY_MB') or 4096), 'swap': 1024,
        'rootfs': f"{E.get('CT_STORAGE') or 'local-lvm'}:{int(E.get('CT_DISK_GB') or 16)}",
        'net0': net, 'unprivileged': 1, 'features': 'nesting=1', 'onboot': 1, 'start': 1,
        'ssh-public-keys': open(KEY + '.pub').read().strip(),
        'description': 'OBS-Web-LXC (meyer.productions) – OBS + NDI in the browser\nhttps://<IP>/ · obs-web status',
    }
    if E.get('CT_POOL'):
        params['pool'] = E['CT_POOL']
    if E.get('CT_DNS'):
        params['nameserver'] = E['CT_DNS']
    print(f'Creating CT {VMID} on {NODE} ...')
    up = pve.call('POST', f'/nodes/{NODE}/lxc', params)
    r = pve.wait(NODE, up)
    if r != 'OK':
        print('\n'.join(pve.tasklog(NODE, up)))
        sys.exit(f'create failed: {r}')


def setup():
    ip = ct_ip()
    print(f'CT {VMID}: {ip}')
    wait_ssh(ip)
    # setup.sh + files/ (admin panel, Kasm client additions) -> /root/obs-web/
    subprocess.run(SSH + [f'root@{ip}', 'rm -rf /root/obs-web && mkdir -p /root/obs-web'], check=True)
    subprocess.run(['scp', '-q', '-r', '-i', KEY, os.path.join(ROOT, 'scripts', 'setup.sh'),
                    os.path.join(ROOT, 'scripts', 'files'), os.path.join(ROOT, 'VERSION'), f'root@{ip}:/root/obs-web/'], check=True)
    conf = ''.join(f'{k}={v}\n' for k, v in (('OBSWEB_TIMEZONE', TIMEZONE), ('OBSWEB_LANGUAGE', LANGUAGE)))
    subprocess.run(SSH + [f'root@{ip}', 'cat > /root/obs-web/setup.env'], input=conf.encode(), check=True)
    # setup runs detached in the container (long apt/flatpak steps must not depend on the SSH session)
    # The exit code is written to /root/setup.rc when setup.sh has finished (no quoting-sensitive pgrep).
    subprocess.run(SSH + [f'root@{ip}', "rm -f /root/setup.rc; nohup sh -c 'bash /root/obs-web/setup.sh > /root/setup.log 2>&1; "
                                        "echo $? > /root/setup.rc' < /dev/null > /dev/null 2>&1 &"], check=True)
    print('setup.sh running (log: /root/setup.log) ...')
    rc = ''
    while not rc:
        time.sleep(10)
        rc = subprocess.run(SSH + [f'root@{ip}', 'cat /root/setup.rc 2>/dev/null'], capture_output=True, text=True).stdout.strip()
    out = subprocess.run(SSH + [f'root@{ip}', 'tail -n 16 /root/setup.log'], capture_output=True, text=True).stdout
    print(out)
    if rc != '0' or 'ERROR' in out:
        sys.exit(f'setup failed (exit code {rc})')


def destroy():
    if not ct_exists():
        return
    print(f'Destroying CT {VMID} ...')
    if pve.call('GET', f'/nodes/{NODE}/lxc/{VMID}/status/current')['status'] == 'running':
        # the rebuilt container gets a new SSH host key – forget the old one
        old_ip = ct_ip(timeout=15)
        subprocess.run(['ssh-keygen', '-R', old_ip], capture_output=True)
        pve.wait(NODE, pve.call('POST', f'/nodes/{NODE}/lxc/{VMID}/status/stop', {}))
    r = pve.wait(NODE, pve.call('DELETE', f'/nodes/{NODE}/lxc/{VMID}?purge=1&destroy-unreferenced-disks=1'))
    if r != 'OK':
        sys.exit(f'destroy failed: {r}')


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'check'
    if cmd == 'check':
        check()
    elif cmd == 'create':
        create()
        setup()
    elif cmd == 'setup':
        setup()
    elif cmd == 'recreate':
        if '--yes' not in sys.argv:
            sys.exit('recreate destroys the container – run with --yes')
        destroy()
        create()
        setup()
    else:
        sys.exit(__doc__)
