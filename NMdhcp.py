import argparse
import paramiko
import re
import sys
import time

def _recv_all(chan):
    out = ""
    while chan.recv_ready():
        out += chan.recv(65535).decode("utf-8", errors="ignore")
    return out

def _wait_prompt(chan, timeout=20):
    buf = ""
    end = time.time() + timeout
    while time.time() < end:
        if chan.recv_ready():
            buf += chan.recv(65535).decode("utf-8", errors="ignore")
            if re.search(r"[^\r\n]+[>#]\s*$", buf):
                return buf
        else:
            time.sleep(0.1)
    return buf

def _send_cmd(chan, cmd, timeout=20):
    chan.send(cmd + "\n")
    return _wait_prompt(chan, timeout)

def _ssh_to_ios(host, username, password, timeout=10):
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(hostname=host, username=username, password=password, look_for_keys=False, allow_agent=False, timeout=timeout)
    chan = client.invoke_shell()
    time.sleep(0.5)
    _recv_all(chan)
    chan.send("\n")
    _wait_prompt(chan, 10)
    return client, chan

def _get_r5_ipv6_from_cdp(cdp_output):
    m = re.search(r"Device ID:\s*R5\.lab\.local.*?IPv6 address:\s*([0-9A-Fa-f:]+)\s*\(global unicast\)", cdp_output, re.S)
    if m:
        return m.group(1)
    m = re.search(r"Device ID:\s*R5\.lab\.local.*?IPv6 address:\s*([0-9A-Fa-f:]+)\s*\(link-local\)", cdp_output, re.S)
    if m:
        return m.group(1)
    return None

def _ios_ssh_to_r5_from_r4(chan, r5_ipv6, username, password):
    attempts = [
        f"ssh -l {username} {r5_ipv6}",
        f"ssh -6 -l {username} {r5_ipv6}",
    ]
    last = ""
    for cmd in attempts:
        chan.send(cmd + "\n")
        buf = ""
        end = time.time() + 40
        while time.time() < end:
            if chan.recv_ready():
                buf += chan.recv(65535).decode("utf-8", errors="ignore")
                low = buf.lower()

                if "continue connecting" in low:
                    chan.send("yes\n")
                    buf = ""
                    continue

                if re.search(r"password:\s*$", buf, re.I):
                    chan.send(password + "\n")
                    buf = ""
                    continue

                if "permission denied" in low or "authentication failed" in low or "% authentication failed" in low:
                    break

                if "invalid input" in low or "unknown command" in low:
                    break

                if re.search(r"R5[>#]\s*$", buf):
                    return

                if re.search(r"R4[>#]\s*$", buf):
                    break
            else:
                time.sleep(0.1)

        last = buf
        chan.send("\n")
        _wait_prompt(chan, 5)

    raise RuntimeError("SSH to R5 failed. Last output:\n" + (last.strip() or "<no output>"))

def _ensure_enable_on_r5(chan, enable_password):
    chan.send("\n")
    out = _wait_prompt(chan, 10)
    if re.search(r"R5>\s*$", out):
        chan.send("enable\n")
        out2 = ""
        end = time.time() + 10
        while time.time() < end:
            if chan.recv_ready():
                out2 += chan.recv(65535).decode("utf-8", errors="ignore")
                if re.search(r"Password:\s*$", out2, re.I):
                    chan.send(enable_password + "\n")
                    break
            else:
                time.sleep(0.1)
        _wait_prompt(chan, 10)
    _send_cmd(chan, "terminal length 0", 10)

def _configure_host_pools(chan, r2_ip, r3_ip, mask, r2_mac, r3_mac, default_router):
    cmds = [
        "conf t",
        "ip dhcp pool R2_F0_0",
        f"host {r2_ip} {mask}",
        f"hardware-address {r2_mac}",
        f"default-router {default_router}",
        "exit",
        "ip dhcp pool R3_F0_0",
        f"host {r3_ip} {mask}",
        f"hardware-address {r3_mac}",
        f"default-router {default_router}",
        "exit",
        "end",
    ]
    for c in cmds:
        _send_cmd(chan, c, 15)

def _get_dhcp_client_ips(chan):
    out = _send_cmd(chan, "show ip dhcp binding", 25)
    ips = re.findall(r"(?m)^\s*(\d{1,3}(?:\.\d{1,3}){3})\s", out)
    seen = set()
    res = []
    for ip in ips:
        if ip not in seen:
            seen.add(ip)
            res.append(ip)
    return res

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--r4-ip", default="192.0.2.1")
    ap.add_argument("--username", required=True)
    ap.add_argument("--password", required=True)
    ap.add_argument("--enable", default=None)
    ap.add_argument("--r2-mac", default="ca02.31b1.0000")
    ap.add_argument("--r3-mac", default="ca03.31c0.0000")
    ap.add_argument("--r2-ip", default="10.0.2.51")
    ap.add_argument("--r3-ip", default="10.0.2.52")
    ap.add_argument("--mask", default="255.255.255.0")
    ap.add_argument("--default-router", default="10.0.2.5")
    args = ap.parse_args()

    r4_client, r4_chan = _ssh_to_ios(args.r4_ip, args.username, args.password)
    _send_cmd(r4_chan, "terminal length 0", 10)
    cdp = _send_cmd(r4_chan, "show cdp neighbors detail", 25)
    r5_ipv6 = _get_r5_ipv6_from_cdp(cdp)
    if not r5_ipv6:
        raise RuntimeError("Could not find R5 IPv6 address from R4 CDP output")

    _ios_ssh_to_r5_from_r4(r4_chan, r5_ipv6, args.username, args.password)
    _ensure_enable_on_r5(r4_chan, args.enable or args.password)
    _configure_host_pools(r4_chan, args.r2_ip, args.r3_ip, args.mask, args.r2_mac, args.r3_mac, args.default_router)
    ips = _get_dhcp_client_ips(r4_chan)
    sys.stdout.write(str(ips) + "\n")
    r4_client.close()

if __name__ == "__main__":
    main()
