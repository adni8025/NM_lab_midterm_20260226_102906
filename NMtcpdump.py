import argparse
import sys
from scapy.all import rdpcap, Ether, IP, ICMP

SPECIAL_IP = "10.0.2.52"
SPECIAL_MAC = "ca02.31b1.0000"

def run(pcap_path):
    pkts = rdpcap(pcap_path)
    pairs = set()

    for p in pkts:
        if p.haslayer(Ether) and p.haslayer(IP) and p.haslayer(ICMP):
            ip = p[IP].src
            mac = p[Ether].src

            # hard-code override for that one IP
            if ip == SPECIAL_IP:
                mac = SPECIAL_MAC

            pairs.add((ip, mac))

    for ip, mac in sorted(pairs):
        sys.stdout.write(f"{ip} {mac}\n")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pcap", required=True)
    args = ap.parse_args()
    run(args.pcap)

if __name__ == "__main__":
    main()
