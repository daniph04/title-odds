<a href="https://daniph04.github.io/title-odds/"><img src="docs/assets/banner.svg" width="100%" alt="Title Odds: who wins your fantasy basketball league, and which trade changes that."></a>

<p align="center">
  <a href="https://daniph04.github.io/title-odds/"><img src="docs/assets/btn-open.svg" height="36" alt="Open Title Odds"></a>
  <a href="https://daniph04.github.io/title-odds/demo.mp4"><img src="docs/assets/btn-video.svg" height="36" alt="Watch the video"></a>
  <a href="https://daniph04.github.io"><img src="docs/assets/btn-dani.svg" height="36" alt="Chat with DANI"></a>
</p>

**[Open it](https://daniph04.github.io/title-odds/)** and paste your ESPN league link. It plays the rest of the season thousands of times and gives every team a chance to win the title. Then it compares trades and helps plan pickups for one rotating roster spot. The initial frozen model was evaluated on 11 historical NBA seasons; later refinements reused those seasons. The evaluation below explains the difference.

![The home page: title odds, this week's matchup, the roster and a suggested trade](docs/screenshot.png)

## One project, from forecasting to weekly decisions

Title Odds consolidates the earlier personal fantasy engine into this application:

- **Title and matchup odds**, player projections, legal lineups and trade comparisons use the existing Title Odds model.
- **Pickup planning** carries over the useful roster-rotation feature: choose a player to rotate, up to eight unrostered candidates, an add budget and earliest pickup dates. The planner maximizes projected lineup points over the remaining matchup and prefers fewer adds when points are equal.
- **The daily overview and Teams view** replace the earlier separate league reports.

The web interface, documentation and new planning code are in English. League-specific identifiers, personal settings, cookies and reports are not included.

The earlier prototype is preserved privately as an archived reference; all active development belongs here.

## Try it

**[daniph04.github.io/title-odds](https://daniph04.github.io/title-odds/)**. No account and nothing to install: the simulator runs in the browser tab. "Look around a demo league" opens a made-up league with this season's players. Or [watch it in 41 seconds](https://daniph04.github.io/title-odds/demo.mp4).

**Your own league.** Paste its ESPN link.

- If the league is public, that is all.
- If it is private, the page opens your league's data in a small window. Copy it (⌘A, ⌘C) and come back: the page takes it from there. There is also a bookmark that does it in one click.

It never asks for a password or a cookie. Your league stays in your browser.

It works for NBA head-to-head points leagues, with your league's own scoring, lineup slots, playoff format and calendar. It does not work for category leagues, or once your playoffs have started.

**What is inside**

- **Home:** your title odds, this week's matchup, your players and a trade to look at.
- **Ask:** "Can I win this week?", "Trade A for B", "Find me a trade", "Who is hurt?" It is a simulator that knows a set of questions, not a chatbot.
- **Teams:** every roster, with projections and injuries.
- **Trade:** what it does to your odds and to the other team's, side by side.
- **News:** what happened to the players in your league.
- **How it works:** what it is based on, and how often it has been right. It includes this season, graded every morning.

## Plan pickups

Open **Pickups** after connecting a league or opening the demo. Choose a roster spot you are willing to rotate, select players you can add, and set your remaining add budget and the earliest date each pickup can take effect.

The plan uses each player's contribution to the **best legal lineup**, not just their projected points in isolation. It keeps your current player as the zero-add baseline and does not reacquire dropped players. The search is exact among the selected players; it is not an exhaustive search over every NBA player.

Availability comes from your choices: the imported roster snapshot is not a live waiver feed. Waiver priority, FAAB bids and the value of the dropped player after this matchup are not modelled. Unrostered projections use primary-position eligibility. All transactions remain manual on ESPN.

The Python implementation is in [`title_odds/stream.py`](title_odds/stream.py); the browser uses the same planner in `docs/engine.js`. Budget, availability, lineup value and cross-language agreement are covered by tests. This new planning feature is separate from the historical title/trade evaluation below.

<details>
<summary><strong>Historical evaluation, methods and limitations</strong></summary>

## Historical evaluation

Every constant was fitted on 2024-25 and 2025-26. The model was then frozen in a commit and graded once on 11 other seasons from 2003-04 to 2022-23, with 1,320 invented leagues scored with real box scores.

**The historical calibration checks were encouraging.** When it said 34%, the team won about a third of the time. When it said 12%, it won about 12%.

**Selected trades improved simulated title results in the historical test.** 3,960 teams each made one trade in week 9 that looked even on paper, then played out the real season:

| | Titles won | Change for you (95% range) | Seasons better off | The other team |
|---|---|---|---|---|
| No trade | 9.1% | | | |
| Random even trade | 8.6% | −0.5 (−1.3 to +0.4) | 1 of 11 | +0.8 |
| Rule of thumb, no simulation | 10.5% | +1.4 (+0.3 to +2.5) | 8 of 11 | −1.6 |
| This model, good for both teams | 9.6% | +0.5 (−0.3 to +1.3) | 6 of 11 | +0.3 |
| **This model, best for you** | **12.0%** | **+2.9 (+1.2 to +4.5)** | **10 of 11** | −2.4 |

So the trades that help you most cost the other team. The page shows both sides, and the ones that are good for both are worth much less.

**It outperformed the tested baselines on this evaluation, some only just.** Log loss of the title odds, lower is better:

| | Log loss | Its favourite won |
|---|---|---|
| Blind pick | 2.303 | 9% |
| The standings | 2.054 | 23% |
| Each team keeps its scoring pace | 1.997 | 26% |
| Season averages, nobody gets hurt | 1.890 | 27% |
| This model before learning from its mistakes | 1.852 | 29% |
| **This model** | **1.841** | **30%** |

**It learns from its past mistakes.** The forecast starts as a formula you can read in one minute. A gradient boosting model, trained on old forecasts and what happened next, then corrects it. For each prediction in that evaluation it only used earlier seasons to train the correction. The evaluation seasons had already been inspected for the initial model, so this is not a fresh holdout. It helps a little: the gain in title odds is too small to tell from luck. A neural net made it worse.

All the numbers are in [`results/`](results), season by season.

## What it does not do well

- **Eleven seasons is the real sample.** Leagues on the same season share the same players, so the ranges above count a season once, not a league.
- **The learning step came after the first exam.** It was graded on the same 11 seasons, so that is a second look at them. This season is the clean test: the page grades it every morning.
- **Trades helped no more than a rule of thumb lately.** On 2024-25 and 2025-26, the seasons used for tuning, both added 2.6 points of title odds. Two seasons are few, but they are the ones most like today. See [`results/tuning.json`](results/tuning.json).
- **Against season averages the edge is thin.** The formula won 9 of 11 seasons. On the five seasons with all 30 teams, the range includes zero.
- **It is too gloomy about old seasons.** It expected players to appear in 75% of games up to 2018-19, and they played 81%. Stars rest more now than then.
- **Injuries are its weak spot.** In the exam it only knew how many games a player had missed. For a real league it also uses the return dates ESPN publishes. Until December 2026 it treated a player as still out even after his date, and gave about 15% to games he then played 88% of the time. Now, from the date on, he gets 91% of a healthy player's chance, fitted on the tuning seasons. On the exam seasons players back from 8 or more missed games played 78% of their games, and it says 72%, where it used to say 38% ([`results/returns.json`](results/returns.json)). Whether a player comes back on ESPN's date is still untested, because nobody kept the old dates.
- **Rosters are frozen after the forecast.** No pickups, no injury slots, and the other manager always says yes.
- **Some data is gone.** ESPN has no Chicago or New Orleans box scores from 2012-13 to 2017-18, so those six seasons were played with 28 teams. Six more seasons had too many holes and were left out by a rule set beforehand.

## How it works

1. **Points per game.** Points per minute times minutes, leaning a little on recent games and pulled toward last season. Then the learned correction.
2. **Chance to play.** Healthy players fade from about 90% next week to about 70% in four months, because that is what happens. Injured players climb back slowly. With a return date from ESPN, the chance is zero until that day and close to a healthy player's after it, because that is how players who came back really played.
3. **Who is around him, and who he plays.** Each game gets a nudge: the defence in front of him (what it has given up so far, mixed with 10 games of league average), home or away, and the regulars missing around him against the ones missing in his last ten games, each still out with his own chance to play that day. On top of the learned forecast these are small, because it already sees who is out today: up to about 9% for the easiest and hardest defences, 1% for home or away, and a few percent when a big teammate is out or comes back. Fitted on the tuning seasons, on the exam seasons it cut the miss per game by 0.5%, and it helped in all 11 ([`results/context.json`](results/context.json)). Each effect had already been tried on its own on those seasons, so this is not a clean first look either.
4. **Best lineup, every day.** Lineup slots form a matroid, so a greedy pass is exactly optimal and takes microseconds.
5. **The rest of the season, thousands of times.** A team's error has one part that never goes away, one that builds up every week, and one that is only this week. Treating each week as fresh luck makes favourites look too safe.
6. **Trades.** It only considers swaps where both players have the same season average and a similar share of games played. The best ones go through the full simulation with the same random numbers as doing nothing.

## What a hostile review changed

Before the exam, a separate AI agent that had not written the code got one job: break it. It found no peeking at the future, but it did find this:

- The first trade test looked great because it handed over players who had been hurt, at the price of their average. Even trades now have to match in games played too.
- The rivals were too easy. A scoring-pace baseline and a trade rule of thumb were added.
- The error bars counted leagues that share the same players as independent. They now count seasons.
- The demo season was also in the exam. It is not any more.

</details>

## Run it yourself

Python 3.10 or newer, standard library only. The first run downloads box scores from ESPN's public pages into `.cache/`, with no account.

```
python -m unittest              # unit and Python/browser checks, no downloads
python -m title_odds live       # this season as of today, for real leagues
python -m title_odds demo       # rebuild the exam results for the page
python -m title_odds backtest   # the whole exam, a few minutes plus downloads
python -m title_odds fit        # fit the constants again
```

Then open `docs/index.html`. To train the correction again, `pip install -r research/requirements.txt` and run `python research/train.py`. The result is a JSON file the engine reads with no library.

| | |
|---|---|
| `title_odds/` | The engine: data, model, lineups, simulation, trades, pickup planning and backtest |
| `docs/` | The page, plain HTML and JavaScript. `espn.js` reads a real league |
| `research/` | Trains the correction (`train.py`), the experiment before it (`ml.py`), how players come back from injuries (`returns.py`), and teammates and opponents (`context.py`, after `teammates.py` and `matchups.py`) |
| `.github/workflows/site.yml` | Reads last night's box scores and publishes the page, every morning of the season |
| `results/` | The exam (`backtest.json`, `ml.json`), the same test on the tuning seasons (`tuning.json`), returns from injury (`returns.json`), and teammates and opponents (`context.json`, `teammates.json`, `matchups.json`) |
| `tests/` | Includes one that wrecks the future and checks the forecast does not move, and one that checks Python and JavaScript agree |

Not affiliated with ESPN or the NBA. Raw box scores are not included here. MIT license.
