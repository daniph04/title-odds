# Research notes

How Title Odds was tested, what went wrong, and what I would not trust yet. The short version is in the [main README](../README.md).

## The test

Every constant was fitted on 2024-25 and 2025-26. The first version was then frozen in a commit and run once on 11 other seasons, from 2003-04 to 2022-23, with 1,320 made-up leagues scored with real box scores.

Four things came later and were graded on the same 11 seasons, so those numbers are a later look and not a fresh out-of-sample test:

- The learned correction, trained walk-forward: each season only sees the ones before it.
- Opponents and missing teammates.
- The chance to play after ESPN's return date.
- The December 2026 review: the rest rule and the substitutes.

The clean test is this season. The page grades every Monday's forecast each morning.

## Trades

3,960 teams made one trade each in week 9. Both players had a season average within one point and a similar share of games played. Then the real season was played out.

| | Titles won | Change for you (95% range) | Seasons better off | The other team |
|---|---|---|---|---|
| No trade | 9.1% | | | |
| Random swap at the same price | 8.6% | −0.5 (−1.3 to +0.4) | 1 of 11 | +0.8 |
| Simple rule, no simulation | 10.5% | +1.4 (+0.3 to +2.5) | 8 of 11 | −1.6 |
| **Title Odds, best for you** | **11.9%** | **+2.8** (+0.9 to +4.6) | 8 of 11 | −2.0 |
| Title Odds, good for both teams | 9.4% | +0.4 (−0.2 to +1.0) | 6 of 11 | +0.2 |
| Best for you, without opponents, teammates and the rest rule | 12.5% | +3.4 (+1.3 to +5.5) | 10 of 11 | −2.9 |

## Title odds

| | Log loss | Favourite won |
|---|---|---|
| Blind pick | 2.303 | 9% |
| The standings | 2.054 | 23% |
| Each team keeps its scoring pace | 1.997 | 26% |
| Season averages, nobody gets hurt | 1.890 | 27% |
| The formula alone | 1.850 | 30% |
| With the learned correction | 1.838 | 30% |
| **With opponents, teammates and the rest rule too, what the page runs** | 1.846 | 30% |
| The page before the December 2026 review | 1.842 | 30% |

Two ideas made it worse: a neural net for the correction, and correcting each player by his own recent misses. Most of a hot month is luck.

## What each part adds

- **Learned correction.** Gradient boosting trained on old forecasts and what happened next. The average miss in points per game for the rest of the season goes from 3.67 to 3.61 with CatBoost, the one that ships ([`results/ml.json`](../results/ml.json)).
- **Opponents and teammates.** Up to about 9% for the easiest and hardest defences, 1% for home or away, and a few percent when a big teammate is out or comes back. It cut the miss per game by 0.5% and helped in all 11 seasons ([`results/context.json`](../results/context.json)). On the title odds it made no difference you can tell from luck when it was added: log loss 1.842 with it and 1.841 without. The same went for trades, 12.2% of titles against 12.0%.
- **Back from injury.** The old version treated a player as still out after his return date, and gave about 15% to first-week games that he then played 88% of the time. Now he gets 91% of a healthy player's chance. Players back from 8 or more missed games played 78% of their games, and it says 72%, where it used to say 38% ([`results/returns.json`](../results/returns.json)).
- **First game back.** A regular back from 8 or more missed games scores about 16% under his forecast in that game, then close to normal. The plan was to discount his first seven games. That failed on the exam, so the first game alone is a second try: it cut the squared error in that game by 9% (1.2% to 16.8%), in 10 of 11 seasons ([`results/ramp.json`](../results/ramp.json)).

## Two mistakes managers make

Both came up in a real league. They were checked on box scores, with the rules written down first ([`results/streaks.json`](../results/streaks.json)). Neither changed the numbers. The first one is now said on the player page.

- **Dropping a good player after a bad week.** Regulars who scored 75% of their average or less over five games scored 95% of it in their next ten, and 45% more than in the bad week. Hot ones went the other way: 24% under the hot week, 5% over their average. The forecast already gets both right: it is within 1% for cold players (−1.0% to +2.4%) and 2% for hot ones (−0.3% to +3.6%). ESPN's "last 7 days" column is the worst guide of the three. The player page now says this when a regular is far from his average.
- **Picking up a fill-in.** A backup who scored more while a starter was out did not drop back to his old numbers when the starter returned. He scored 2% over the forecast, and 20% over what he had scored with the starter. Moving the forecast toward his with-and-without numbers saved 0.3% of the squared error (−0.2% to +0.7%, 6 of 11 seasons), so it did not ship. It is not a reason to trust a hot week either: the forecast is the better guide.

## Where the forecast misses

Every other Monday from week 3 to week 15, the 150 best players, on the 11 exam seasons and the 2 tuning seasons. The miss in fantasy points splits exactly into three parts ([`results/errors.json`](../results/errors.json)):

| Share of the squared miss | Next 14 days | Rest of the season |
|---|---|---|
| Games played | 58–69% | 69–80% |
| Minutes per game | 10–14% | 9–14% |
| Points per minute | 21–29% | 11–17% |

Who plays matters far more than how well. That is where the next work goes.

## Who plays

Eight ideas about rest and injuries, each with its rule written down first ([`results/availability.json`](../results/availability.json)). The forecast to beat is the learned chance to play. Sized on the tuning seasons, none passed on the exam seasons, where eight tries need t ≥ 3.3. Sized on every season but the one graded, the best reached t = 2.6. The first run also had a bug: it graded the last NBA week, which fantasy leagues do not play.

The reason is that teams rest players far more than they used to:

| | Second night of a back-to-back | Losing team, last five weeks |
|---|---|---|
| 2003-04: said, played | 86%, 83% | 84%, 76% |
| 2024-25: said, played | 78%, 66% | 70%, 45% |
| 2025-26: said, played | 75%, 65% | 68%, 47% |

So three changes went to 2023-24, the season kept apart until now, and it was opened once ([`holdout.py`](holdout.py), [`results/holdout.json`](../results/holdout.json)). They are a small cut for every game, a bigger one for the second night of a back-to-back, and a large one for the last five weeks of the season on a team that has won under 40% of its games. All three are sized on the four most recent seasons.

| 2023-24 | Said | With the change | Played |
|---|---|---|---|
| Every game | 79.9% | 76.4% | 76.2% |
| Second night of a back-to-back | 79.9% | | 72.4% |
| Losing team, last five weeks | 75.3% | | 51.3% |

The log loss of "did he play" fell by 0.0125 a game (0.004 to 0.022 over 2,000 resamples of players), so it ships, and the page uses it. The exam tables above grade the model from before this change. Fantasy playoffs fall in those last five weeks, so a player on a team that is tanking is worth less than his average says.

This season (2026-27) was not used to size it, and through 20 December, over 9,599 games, it helps too. The log loss fell from 0.4232 to 0.4204. On second nights it now says 76.2% where it said 82.2%, and they played 72.4%. On other nights it says 80.4% and they played 82.6%, so the small cut for every game runs a little low this early in the season. The page grades it every morning.

The cliff in that rule, the last five weeks and under 40% of wins, was replaced in December 2026 by a gradual one. See the review below.

A player with a return date from ESPN does not get this cut. I tried it on the games after a long absence, with the same sizes, and it failed: the log loss fell by 0.0026 a game, but the range over five seasons runs from −0.012 to +0.017 ([`returns.py`](returns.py), [`results/returns.json`](../results/returns.json)).

## The December 2026 review

A full pass over the forecast, after a player's playoff value fell by a fifth because his team lost one game. Nine things were wrong, and a tenth, the night off, turned up on 1 January. Each fix has its own check, and the small samples are marked.

| What was wrong | What it does now | Check |
|---|---|---|
| Rest on losing teams was a cliff: only the last five weeks, only under 40% of wins. A team at 12-18 and the same team at 12-19 were two different forecasts. | The effect grows from ten weeks before the end to its full size in the last one, and slides with the record, pulled toward .500. The other teams play a little more late in the season. | Log loss of "did he play" down 0.0026 a game against the cliff, in 4 of 5 seasons left out. Late and losing: it said 60.0%, now 56.1%, they played 55.8% ([`rest.py`](rest.py), [`results/rest.json`](../results/rest.json)) |
| A regular who had missed a game or two was read as half injured. | A small lift for him. | It said 64.4%, now 68.7%, they played 68.4%. Better in 5 of 5 seasons left out |
| ESPN's return dates were taken at their word. | A discount that fades over about two weeks after the date, and a smaller one when the date is today. | 90 cases, 56 players: they made the first game on or after the date 38% of the time (28% to 49%) where the page said 82%. **Provisional**: eight days of lists ([`dates.py`](dates.py), [`results/dates.json`](../results/dates.json)) |
| "Day-to-day" meant nothing to the page. | His chance for the next two games is capped at what those players did. | They played 54% of their next games (86 cases) and 59% of the ones after (68). The third game was back to normal. **Provisional** |
| A regular who sat out and is on no injury list was read as hurt. | He is read as healthy: he rested. | 21 cases: they played 81%, a healthy player's forecast says 89%. Under 22 minutes a game the rule is off, because there the missed game is more often the coach's choice. **Provisional** |
| A night off was read as an injury: a player ESPN lists as out for rest got the doubt of a hurt one, for that game and for weeks after. | From the date ESPN gives, he plays like anybody healthy. Not if he has already missed three or more. | 7 cases up to 1 January: 6 played the game they were due back for. Read as injured it said 37%, as healthy it says 89%. The day after, ESPN still called 6 of them day-to-day, and all 6 played. **Provisional**, and the smallest sample here (`python -m research.dates rest`) |
| After a night off, the page went back to the plain formula for the rest of the season. One game missed in January took seven points off a star's chance to play in the playoffs. | He gets the learned chance he would have without the missed game, moved for rest like everybody else. | Five seasons of regulars, every Monday ([`results/nightoff.json`](../results/nightoff.json)): the learned chance has the lower log loss in 5 of 5 seasons for healthy players, and in 5 of 5 from the third week on for those who had just missed a game or two. This season, which it never saw, agrees. |
| A player back after missing most of the season was read as somebody who would keep missing games. | The share of games he played before the absence is never read below 60%, where the study of returns starts. | 81 players over 23 seasons: it said 59%, they played 70%, and with the floor it says 64% ([`returns.py`](returns.py)) |
| Lineups were the best lineup of expected points. That forgets the substitute who plays when a starter sits, so deep teams and teams with doubtful stars ran low. | The expected lineup, exactly, over who turns up. | Inside one league and week, the teams it lifts most do score more: slope 1.14 (1.05 to 1.24), and the error falls in 5 of 5 seasons. Forecasts were 3.7% low and are now 1.9% low ([`lineups.py`](lineups.py), [`results/lineups.json`](../results/lineups.json)) |
| A team with a player in the injured place was counted with one player more than it can have. | The day he can be back, the player who costs fewest points goes. The page shows your title odds for each choice. | Tests |
| Today's games were dropped as soon as anybody in the league had points. | Tip-off times: today still counts for the teams that have not started. | Tests |

Running `python -m title_odds fit` also erased every setting that was not its own from `params.json`. Fixed.

**Did the title odds get better?** That is the question the page is for, so both big parts were switched on and off over fourteen seasons ([`parts.py`](parts.py), [`results/parts.json`](../results/parts.json)):

| Log loss of the title forecast, better than before (95% range) | All 14 seasons | 2021-22 to 2025-26 | The 9 older ones |
|---|---|---|---|
| Rest rule only | +0.001 (−0.018 to +0.020), 8 of 14 | +0.025 (−0.010 to +0.059), 4 of 5 | −0.012 (−0.034 to +0.011), 4 of 9 |
| Substitutes only | +0.007 (0.000 to +0.014), 11 of 14 | +0.010 (−0.009 to +0.030), 4 of 5 | +0.005 (−0.004 to +0.014), 7 of 9 |
| Both, what the page runs | +0.007 (−0.013 to +0.028), 9 of 14 | +0.032 (−0.005 to +0.068), 5 of 5 | −0.006 (−0.031 to +0.019), 4 of 9 |

Read it plainly: better in every recent season, and no range leaves zero out. The rest rule was sized on the five recent seasons, so those are not a clean test of it, and it does not travel back to the years when teams rested players less. The page only forecasts today's NBA, so it ships. This season is the clean test.

**The full backtest, played again.** The tables at the top are from the same 1,320 leagues with the reviewed page. The old page, run again next to it, gave its old numbers to the last digit.

| | Before | After | Difference (95% range) |
|---|---|---|---|
| Best trade for you | +3.2 | +2.8 | −0.4 (−1.5 to +0.8), up in 4 of 11 seasons |
| Trade good for both teams | +0.8 | +0.4 | −0.4 (−1.1 to +0.2), up in 4 of 11 |
| Log loss of the title odds | 1.842 | 1.846 | 0.004 worse (0.027 worse to 0.018 better), better in 7 of 11 |

So on seasons up to 2022-23 the review bought nothing you can see, and trades that suit both teams are no longer clear of luck. On 2024-25 and 2025-26 the log loss went from 1.913 to 1.835 and the best trades from +2.8 to +4.7, but those are two of the seasons the rest rule was sized on.

The same run suggests that favourites win less often than the page says. Teams it gave 25% or more won 2.9 points less often than that (−6.2 to +0.3 over the fourteen seasons), and 1.5 less before the review (−5.6 to +2.6). On the five recent seasons the two are alike, 4.5 and 3.9. The simulation's noise is not the cause: measured again on what the page runs, it came out at 0.039, 0.028 and 0.121, a little under the 0.041, 0.032 and 0.128 in use, so it stays. It is in the weak spots below.

## Checks from quant trading

The checks a trading desk runs on a backtest, each with its rule written down before the result ([`results/edge.json`](../results/edge.json), [`results/quant.json`](../results/quant.json)). They were run again on the reviewed page in December 2026.

- **Is the trade edge luck?** The best trades add 2.8 points a season, with t = 3.3 over 11 seasons. A strategy with no edge gets there 0.4% of the time, and the best of 30 useless ones 11%. That is a deflated Sharpe ratio of 0.86 ([Bailey and López de Prado, 2014](https://doi.org/10.3905/jpm.2014.40.5.094)). Before the December review it was 0.96 and 3.6%, so the case is weaker than it was: probably not luck, but not settled.
- **Do trades deliver what they promise?** The trades it picked promised 4.3 points of title odds and delivered 2.8 (+0.9 to +4.6). The best of many estimates usually disappoints, the [optimizer's curse](https://doi.org/10.1287/mnsc.1050.0451). The gap of 1.5 (−0.3 to +3.3) is not quite clear of luck. Before the review it was 0.8.
- **Small promises.** Trades that promised over 3 points delivered +3.9 (+1.5 to +6.2). The ones that promised less delivered +0.8 (−0.3 to +1.9), which luck alone could do, though they did add points in the playoffs, 80 on average (39 to 122). The line at 3 was drawn after seeing the results. The page ignores changes under 0.8 points.
- **Choosing the rule by backtest.** Picking the best of 13 trade rules on half the seasons put it below the median on the other half 4% of the time, the [probability of backtest overfitting](https://doi.org/10.21314/JCF.2016.322). Before the review it was 66%. A number that moves this much on 11 seasons is not one to lean on, so the rule set before the test stays.
- **Rejected:** recalibrating the title odds (+0.001 of log loss, better in 6 of 11 seasons), trading only when the formula and the season average agree (no gain you can tell from luck), and a second model that picks among the trades, known as meta-labeling (−0.4 and −0.7 points of title odds, 3 of 11 seasons up).
- **Waiting for this season:** mixing 10% of each team's scoring pace into the title odds. It failed before the review and passes now, +0.006 of log loss (+0.001 to +0.011), in 9 of 11 seasons. Trying the same ideas again until one passes is how luck gets in, so it does not ship on this alone.
- **Teammates' nights.** Two regulars of the same team move together by a correlation of 0.02 (0.018 to 0.024), against 0.00 for players on different teams. Real, but under the 0.05 set beforehand as worth modelling.

## Known weak spots

- **Recent seasons.** On 2024-25 and 2025-26, the tuning seasons, the page's best trades added 4.7 points of title odds and the simple rule 2.6. The page won one season (7.2 against 1.9) and lost the other (2.2 against 3.3), so it settles nothing ([`results/tuning.json`](../results/tuning.json)).
- **Trades that suit both teams.** They added 0.4 points (−0.2 to +1.0). Luck alone could do that.
- **Season averages are hard to beat.** The page beat them in 8 of 11 seasons and the formula alone in 10. On the five seasons with all 30 teams the formula won four, and the range includes zero.
- **Old seasons had less rest.** Up to 2018-19 it expected players in 75% of games and they played 81%.
- **Return dates.** They slip, and the discount for it is sized on eight days of saved lists. So are the day-to-day cap and the rule for players who rested, and the one for players ESPN lists as resting stands on seven cases. All of them will be sized again as the lists pile up.
- **Favourites.** Teams it gave 25% or more won about 3 points less often than it said, and the range runs from 6 less to about even. Read a 30% as a little under 30%.
- **The rest rule is for today's NBA.** On seasons before 2019-20 it made the title forecast slightly worse.
- **Frozen rosters.** The title odds do not count future pickups, and every trade is accepted. A player due back from the injured place does push somebody out.
- **Missing data.** ESPN has no Chicago or New Orleans box scores from 2012-13 to 2017-18, so those six seasons were played with 28 teams. Six more seasons had too many holes and were left out by a rule set beforehand.
- **Pickup planner.** It is exact among the players you choose, and it is covered by tests, but it was not part of this backtest.

## Bugs found before the first test

I had a separate AI agent try to break the code before the frozen run. It found no look-ahead, but it did find these, all fixed before the test:

- The first trade test looked great because it handed over injured players at the price of their average. Even trades now match in games played too.
- The benchmarks were too easy. I added each team's scoring pace and a trade rule of thumb.
- Leagues that share the same players were counted as independent. The ranges now count seasons.
- The demo season was also in the test. It is not any more.

## Details

- Lineup slots form a matroid, so a greedy pass gives the best lineup exactly and takes microseconds.
- A team's error has three parts: one that never goes away, one that builds up every week, and one that is only this week. With fresh luck every week, favourites look too safe.
- Trades are compared with the same random numbers as doing nothing.
- Python and the browser run the same model, and a test checks that they agree. Another test wrecks the future and checks that the forecast does not move.

## Files

| | |
|---|---|
| `train.py` | Trains the learned correction. Needs `pip install -r research/requirements.txt` |
| `ml.py` | The comparison of models behind it |
| `context.py` | Opponents and teammates, after `matchups.py` and `teammates.py` |
| `returns.py` | Players back from injury |
| `ramp.py` | The first game back from a long absence |
| `rest.py` | The rest rule: its sizes, and the check with each season left out. Needs numpy |
| `dates.py` | ESPN's return dates, day-to-day tags and rested players, from the saved injury lists |
| `nightoff.py` | What the page says about the weeks after a night off: the formula against the learned chance |
| `lineups.py`, `parts.py` | The substitutes, and whether they and the rest rule make the title odds better. `lineups.py` needs numpy |
| `streaks.py` | Bad weeks, good weeks and fill-ins |
| `errors.py` | Where the forecast misses |
| `availability.py`, `holdout.py` | Who plays, and the one look at 2023-24. Need numpy, and catboost for the second |
| `edge.py`, `quant.py` | The checks from quant trading. `edge.py collect` plays the leagues first |
| `../results/` | Every number above, season by season. `tuning.json` is the same test on the two tuning seasons |
