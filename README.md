# title-odds

**Who wins your fantasy basketball league, and which trade changes that.**

Connect your ESPN league. It plays the rest of the season thousands of times and gives every team a chance to win the title. Then it looks for the trade that moves yours the most. It was graded on 11 NBA seasons it had never seen.

![The dashboard: a suggested trade on the left, the track record on the right](docs/screenshot.png)

## Try it

Clone the repo, run `python -m title_odds live` to get this season's players, and open `docs/index.html`. There is nothing to install and no server: the simulator runs in the browser tab.

**Your own league.** Paste your ESPN league link.

- If the league is public, that is all.
- If it is private, the page gives you a link to your league's data. Open it where you are signed in to ESPN, copy the text and paste it back.

It never asks for a password or a cookie. Your league is kept in your browser and sent nowhere.

It works for NBA head-to-head points leagues, with your league's own scoring, lineup slots, playoff format and calendar. It does not work for category leagues, or once your playoffs have started.

**Examples.** There are also eight made-up leagues on the real 2023-24 season. Type a trade, then check what really happened.

## Does it work?

Every constant was fitted on 2024-25 and 2025-26. The model was then frozen in a commit and graded once on 11 other seasons from 2003-04 to 2022-23, with 1,320 invented leagues scored with real box scores.

**The odds mean what they say.** When it said 34%, the team won 33% of the time. When it said 12%, it won 12%.

**Its trades win titles.** 3,960 teams each made one trade in week 9 that looked even on paper, then played out the real season:

| | Titles won | Change (95% range) | Seasons better off |
|---|---|---|---|
| No trade | 9.1% | | |
| Random even trade | 8.6% | −0.5 (−1.3 to +0.4) | 1 of 11 |
| Rule of thumb, no simulation | 10.5% | +1.4 (+0.3 to +2.5) | 8 of 11 |
| **This model** | **12.1%** | **+3.1 (+1.6 to +4.5)** | **10 of 11** |

**It beats simple rivals, some only just.** Log loss of the title odds, lower is better:

| | Log loss | Its favourite won |
|---|---|---|
| Blind pick | 2.303 | 9% |
| The standings | 2.054 | 23% |
| Each team keeps its scoring pace | 1.997 | 26% |
| Season averages, nobody gets hurt | 1.890 | 27% |
| **This model** | **1.852** | **29%** |
| This simulator with machine learning inputs | 1.840 | 30% |

**Machine learning helped less than expected.** Gradient boosting trained only on earlier seasons cut the points error by 2%, and a neural net made it worse. Inside the title odds, the gain was too small to tell from luck. So the main model stays a formula you can read in one minute.

All the numbers are in [`results/`](results), season by season.

## What it does not do well

- **Eleven seasons is the real sample.** Leagues on the same season share the same players, so the ranges above count a season once, not a league.
- **The trade result did not show up in the two newest seasons.** On 2024-25 and 2025-26, the ones used for tuning, its trades added 0.3 points of title odds and the rule of thumb added 2.6. Two seasons are few, but they are the ones most like today, so treat the trade result with care. See [`results/tuning.json`](results/tuning.json).
- **Against season averages the edge is thin.** It won 9 of 11 seasons. On the five seasons with all 30 teams, the range includes zero.
- **It is too gloomy about old seasons.** It expected players to appear in 75% of games up to 2018-19, and they played 81%. Stars rest more now than then.
- **A good trade has a loser.** The other manager gave up 2.6 points of title odds on average.
- **Injuries are its weak spot.** In the exam it only knew how many games a player had missed. For a real league it also uses the return dates ESPN publishes, and that part is untested because nobody kept the old ones.
- **Rosters are frozen after the forecast.** No pickups, no injury slots, and the other manager always says yes.
- **Some data is gone.** ESPN has no Chicago or New Orleans box scores from 2012-13 to 2017-18, so those six seasons were played with 28 teams. Six more seasons had too many holes and were left out by a rule set beforehand.

## How it works

1. **Points per game.** Points per minute times minutes, leaning a little on recent games and pulled toward last season.
2. **Chance to play.** Healthy players fade from about 90% next week to about 70% in four months, because that is what happens. Injured players climb back slowly.
3. **Best lineup, every day.** Lineup slots form a matroid, so a greedy pass is exactly optimal and takes microseconds.
4. **The rest of the season, thousands of times.** A team's error has one part that never goes away, one that builds up every week, and one that is only this week. Treating each week as fresh luck makes favourites look too safe.
5. **Trades.** It only considers swaps where both players have the same season average and a similar share of games played. The best ones go through the full simulation with the same random numbers as doing nothing.

## What a hostile review changed

Before the exam, a separate AI agent that had not written the code got one job: break it. It found no peeking at the future, but it did find this:

- The first trade test looked great because it handed over players who had been hurt, at the price of their average. Even trades now have to match in games played too.
- The rivals were too easy. A scoring-pace baseline and a trade rule of thumb were added.
- The error bars counted leagues that share the same players as independent. They now count seasons.
- The demo season was also in the exam. It is not any more.

## Run it yourself

Python 3.10 or newer, standard library only. The first run downloads box scores from ESPN's public pages into `.cache/`, with no account.

```
python -m unittest              # 18 tests, no downloads
python -m title_odds live       # this season as of today, for real leagues
python -m title_odds demo       # rebuild the dashboard data
python -m title_odds backtest   # the whole exam, a few minutes plus downloads
python -m title_odds fit        # fit the constants again
```

The machine learning experiment needs `pip install -r research/requirements.txt`, then `python research/ml.py`.

| | |
|---|---|
| `title_odds/` | The engine: data, model, lineups, simulation, trades, backtest |
| `docs/` | The dashboard, plain HTML and JavaScript. `espn.js` reads a real league |
| `research/ml.py` | The machine learning experiment |
| `results/` | The exam (`backtest.json`, `ml.json`) and the same test on the tuning seasons (`tuning.json`) |
| `tests/` | Includes one that wrecks the future and checks the forecast does not move, and one that checks Python and JavaScript agree |

Not affiliated with ESPN or the NBA. Raw box scores are not included here. MIT license.
