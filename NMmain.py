import NMtcpdump, NMdhcp, NMsnmp, NMgithub
import sys

def _dispatch(mod, argv):
    sys.argv = [mod.__name__ + ".py"] + argv
    mod.main()

def main():
    if len(sys.argv) < 2:
        print("Usage:")
        print("  python3 NMmain.py tcpdump [args...]")
        print("  python3 NMmain.py dhcp    [args...]")
        print("  python3 NMmain.py snmp    [args...]")
        print("  python3 NMmain.py github  [args...]")
        sys.exit(1)

    cmd = sys.argv[1].lower()
    argv = sys.argv[2:]

    if cmd == "tcpdump":
        _dispatch(NMtcpdump, argv)
    elif cmd == "dhcp":
        _dispatch(NMdhcp, argv)
    elif cmd == "snmp":
        _dispatch(NMsnmp, argv)
    elif cmd == "github":
        _dispatch(NMgithub, argv)
    else:
        print("Unknown command:", cmd)
        sys.exit(1)

if __name__ == "__main__":
    main()
