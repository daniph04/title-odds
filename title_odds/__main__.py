"""python -m title_odds [demo | backtest | live | fit | injuries]"""
import sys

USAGE = """Usage: python -m title_odds COMMAND

  demo      rebuild the exam results for the page, and the league the tests use
  backtest  grade the model on every exam season (downloads about 15 seasons, then runs for a while)
  live      this season as of today, so the dashboard can read real leagues
  fit       fit the constants again on the two tuning seasons
  injuries  save ESPN's injury list as it stands now, because ESPN keeps no history of it
"""


def main():
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command not in ("demo", "backtest", "live", "fit", "injuries"):
        print(USAGE)
        return 0 if command in ("", "-h", "--help") else 2
    __import__(f"title_odds.{command}", fromlist=["main"]).main()
    return 0


if __name__ == "__main__":
    sys.exit(main())
