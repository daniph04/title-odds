<a href="https://daniph04.github.io/title-odds/"><img src="docs/assets/banner.svg" width="100%" alt="Title Odds: which trade really helps you win your fantasy basketball league?"></a>

<p align="center">
  <a href="https://daniph04.github.io/title-odds/"><img src="docs/assets/btn-open.svg" height="36" alt="Open Title Odds"></a>
  <a href="https://daniph04.github.io/title-odds/demo.mp4"><img src="docs/assets/btn-video.svg" height="36" alt="Watch the video"></a>
  <a href="https://daniph04.github.io"><img src="docs/assets/btn-dani.svg" height="36" alt="Chat with DANI"></a>
</p>

**Which trade really helps you win your fantasy basketball league?**

**The problem.** Most people judge a player by his average so far. But he might be hurt, or have a hard schedule ahead.

**What I did.** I made a free web page that plays the rest of the season 4,000 times and counts how often each team wins. Then it tries different trades and shows you which ones help the most. The idea and the way to test it are mine, and I built it with AI coding tools.

**What came out.** I tested it on 11 past NBA seasons, using made-up leagues and real player stats. Teams that made its favorite trade won the title about 12 times out of 100. Teams that didn't trade won about 9 times out of 100. In 2 of the 11 seasons it didn't help.

**What I learned.** If you try enough ideas, one of them will look good just by luck. So I used a check that comes from investment funds. It says that if I had tried 30 ideas that don't work, the best one would look this good only about 4 times in 100. That's a good sign, but not the final word: I have looked at those old seasons more than once. The real test is this season, and the page grades itself every morning.

*Want the details? The numbers, the method and what went wrong are below.*

![Title odds, this week's matchup, the roster and a trade to look at](docs/screenshot.png)

**[Try it in your browser](https://daniph04.github.io/title-odds/)** with a demo league, or paste the link to your own ESPN league. There is no sign-up, and your league never leaves your browser.

## Backtest

I tuned the model on 2024-25 and 2025-26, froze it, and ran it on 11 older seasons with 1,320 made-up leagues and real box scores.

### Trades

3,960 teams each made one trade in week 9. Both players had the same market price, so any gain had to come from better pricing.

| Strategy | Titles won | Edge (95% range) | Winning seasons |
|---|---|---|---|
| No trade | 9.1% | | |
| Random swap at the same price | 8.6% | −0.5 (−1.3 to +0.4) | 1 of 11 |
| Simple rule, no simulation | 10.5% | +1.4 (+0.3 to +2.5) | 8 of 11 |
| **Title Odds, best for you** | **12.2%** | **+3.2** (+1.4 to +4.9) | 9 of 11 |
| Title Odds, good for both teams | 9.9% | +0.8 (+0.1 to +1.5) | 8 of 11 |

### Calibration

When it says 34%, the team wins the title 34% of the time. When it says 12%, it happens 12% of the time. Above 50% it gets a little too confident: it said 55% and the team won 49%, in 197 cases.

### Against the benchmarks

Log loss of the title odds, where lower is better:

| | Log loss | Favourite won |
|---|---|---|
| Blind pick | 2.303 | 9% |
| The standings | 2.054 | 23% |
| Each team keeps its scoring pace | 1.997 | 26% |
| Season averages, nobody gets hurt | 1.890 | 27% |
| **Title Odds** | **1.842** | **30%** |

The first version saw those seasons once. The learned correction, the opponents and the teammates came later, so these numbers are a second look at the same data. The live out-of-sample test is this season, and the page grades it every morning.

## Where it can lose

- Somebody is on the other side of the trade. The best ones add 3.2 points to your title odds and take 2.6 from the other team. The ones that help both teams add only 0.8.
- The edge may be shrinking. On the two most recent seasons a simple rule did almost as well, +2.6 against +2.8.
- Injuries and rest are the biggest risk. About three quarters of its miss over a season comes from how many games a player plays, not from how well he plays. It uses ESPN's return dates, and nobody knows how often those hold. ESPN keeps no history of its injury list, so since 20 December 2026 a workflow saves it twice a day in [`history/injuries/`](history/injuries/), to measure that later.
- It assumes the other manager says yes. Real markets are less liquid.
- Eleven seasons is a small sample. I count each season once, because leagues in the same season share the same players.

The full tables, what did not work and the bugs I found are in the [research notes](research/README.md).

## Where the idea came from

A fantasy league is a small market, so I borrowed ideas from trading.

| Trading | Here |
|---|---|
| Asset | A player |
| Market price | His season average |
| Fair value | The points he should still score, with injuries, opponents and schedule priced in |
| Portfolio | Your roster |
| Edge | Title odds you gain with a trade |
| Monte Carlo | The rest of the season, played 4,000 times |
| Benchmark | Standings, season averages and a simple trade rule |
| Backtest | 11 NBA seasons the first model had never seen |

## How it works

1. It prices every player from his points per minute and his minutes, pulled toward last season. Boosted trees then correct the mistakes that formula made in past seasons.
2. It adjusts each game for the defence he faces, home or away, and the teammates who are out.
3. It prices the risk that he does not play. That risk grows as the season goes on, is higher on the second night of a back-to-back, and much higher in the last weeks for a team that is losing. A regular back from a long absence gets a smaller forecast for his first game.
4. It sets the best lineup for every team, every day, and plays the season thousands of times. A trade is tested with the same luck as doing nothing.

It also plans pickups. Pick the roster spot you would rotate, the free agents you like and how many adds you have left, and it finds the order that scores the most this week.

It reads NBA head-to-head points leagues on ESPN. Category leagues do not work yet. For a private league, the page shows you how to copy the data over, with no password.

## Run it

Python 3.10 or newer, with nothing to install.

```
python -m unittest              # tests, no downloads
python -m title_odds live       # this season, up to last night
python -m title_odds backtest   # the whole backtest, 10 minutes or so after the downloads
```

Then open `docs/index.html`. The engine is in `title_odds/`, the page in `docs/`, and the research in `research/`. GitHub Actions adds last night's games and publishes the page every morning of the season.

Not affiliated with ESPN or the NBA. MIT license.
