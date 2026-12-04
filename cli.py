#!/usr/bin/env python3
"""Chat with CareConnect in the terminal.

  python cli.py                 # Maria, nurse on 4 West (S-2001)
  python cli.py --user S-2002   # Jordan, unit clerk     S-2003 Priya, IT analyst
                                # S-2004 Dr. Chen (remote) S-2005 Riley, front desk   P-1001 Sam, patient
"""
import argparse

from careconnect.graph import CareConnect


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--user", default="S-2001")
    a = p.parse_args()
    bot, chat = CareConnect(), CareConnect.new_chat()
    print(f"CareConnect AI (demo, synthetic data). You are {a.user}. Type 'quit' to stop.\n")
    while (msg := input("you> ").strip()) not in {"quit", "exit"}:
        if msg:
            r = bot.send(msg, a.user, chat)
            print(f"\ncareconnect> {r['reply']}\n  [{r['category']} via {r['how']} | "
                  f"{' > '.join(t['agent'] for t in r['trace'])} | {r['outcome']} | {r['seconds']} s]\n")


if __name__ == "__main__":
    main()
