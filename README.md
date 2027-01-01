<a href="https://daniph04.github.io/title-odds/"><img src="docs/assets/banner.svg" width="100%" alt="Title Odds: which trade really helps you win your fantasy basketball league?"></a>

<p align="center">
  <a href="https://daniph04.github.io/title-odds/"><img src="docs/assets/btn-open.svg" height="36" alt="Open Title Odds"></a>
  <a href="https://daniph04.github.io/title-odds/demo.mp4"><img src="docs/assets/btn-video.svg" height="36" alt="Watch the video"></a>
  <a href="https://daniph04.github.io"><img src="docs/assets/btn-dani.svg" height="36" alt="Chat with DANI"></a>
</p>

**Which trade really helps you win your fantasy basketball league?**

I play fantasy basketball, and I wanted to know if a trade was good for me or just looked good. So I made a page that plays the rest of the season 4,000 times and counts how often each team wins.

It doesn't always work. In 11 past NBA seasons with made-up leagues, teams that made its favorite trade won 11.9% of the time and teams that didn't trade won 9.1%, but in 3 of those seasons it didn't help. This season is the real test, and the page checks its own predictions every morning.

The idea and the way to test it are mine. I built it with AI coding tools.

*Want the details? The numbers, the method and what went wrong are below.*

![Title odds, this week's matchup, the roster and a trade to look at](docs/screenshot.png)

**[Try it in your browser](https://daniph04.github.io/title-odds/)** with a demo league, or paste the link to your own ESPN league. There is no sign-up, and your league never leaves your browser.

## Backtest

I tuned the model on 2024-25 and 2025-26, froze it, and ran it on 11 older seasons with 1,320 made-up leagues and real box scores.

These tables grade the page as it runs now. Before the [December 2026 review](research/README.md#the-december-2026-review) the same leagues gave its best trades 12.2% of titles and a log loss of 1.842. Both gaps are small enough to be luck.

### Trades

3,960 teams each made one trade in week 9. Both players had the same market price, so any gain had to come from better pricing.

| Strategy | Titles won | Edge (95% range) | Winning seasons |
|---|---|---|---|
| No trade | 9.1% | | |
| Random swap at the same price | 8.6% | −0.5 (−1.3 to +0.4) | 1 of 11 |
| Simple rule, no simulation | 10.5% | +1.4 (+0.3 to +2.5) | 8 of 11 |
| **Title Odds, best for you** | **11.9%** | **+2.8** (+0.9 to +4.6) | 8 of 11 |
| Title Odds, good for both teams | 9.4% | +0.4 (−0.2 to +1.0) | 6 of 11 |

### Calibration

When it says 12%, the team wins the title 12% of the time. Higher up it is a little too confident: when it said 34% they won 32%, and when it said 56% they won 52%, in 280 cases.

### Against the benchmarks

Log loss of the title odds, where lower is better:

| | Log loss | Favourite won |
|---|---|---|
| Blind pick | 2.303 | 9% |
| The standings | 2.054 | 23% |
| Each team keeps its scoring pace | 1.997 | 26% |
| Season averages, nobody gets hurt | 1.890 | 27% |
| **Title Odds** | **1.846** | **30%** |

The first version saw those seasons once. The learned correction, the opponents, the teammates and the December review came later, so these numbers are a later look at the same data. The live out-of-sample test is this season, and the page grades it every morning.

## Where it can lose

- Somebody is on the other side of the trade. The best ones add 2.8 points to your title odds and take 2.0 from the other team. The ones that help both teams add only 0.4, and luck alone could do that.
- The two most recent seasons prove little. Its best trades added 4.7 points and a simple rule 2.6, but the model was tuned on those seasons and the whole gap comes from one of them.
- Injuries and rest are the biggest risk. About three quarters of its miss over a season comes from how many games a player plays, not from how well he plays. ESPN's return dates slip: in the first week of lists I saved, players made the first game on or after their date 38% of the time, where the page had said 82%. The page now counts on less, but that is sized on 90 cases. A workflow saves the list twice a day in [`history/injuries/`](history/injuries/) to size it properly.
- Favourites may win a little less often than it says. Teams it gave 25% or more won 3 points less often than that over fourteen seasons, with a range from 6 less to about even ([`results/parts.json`](results/parts.json)).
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
3. It prices the risk that he does not play. That risk grows as the season goes on and is higher on the second night of a back-to-back. From ten weeks before the end it moves with his team's record: losing teams rest their players, the others play a little more. A return date from ESPN counts for less than it says, because dates slip, unless he is only resting: a night off is not an injury. A day-to-day tag makes the next two games close to a coin toss.
4. It sets the best lineup for every team, every day, among the players who turn up: when a starter sits out, somebody comes off the bench. A player in the injured place needs a roster place the day he is back, so somebody goes. Then it plays the season thousands of times. A trade is tested with the same luck as doing nothing.

## Run it

Python 3.10 or newer, with nothing to install.

```
python -m unittest              # tests, no downloads
python -m title_odds live       # this season, up to last night
python -m title_odds backtest   # the whole backtest, 10 minutes or so after the downloads
```

Then open `docs/index.html`. The engine is in `title_odds/`, the page in `docs/`, and the research in `research/`. GitHub Actions adds last night's games and publishes the page every morning of the season.

Not affiliated with ESPN or the NBA. MIT license.
