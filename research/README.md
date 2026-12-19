# Research notes

How Title Odds was tested, what went wrong, and what I would not trust yet. The short version is in the [main README](../README.md).

## The test

Every constant was fitted on 2024-25 and 2025-26. The first version was then frozen in a commit and run once on 11 other seasons, from 2003-04 to 2022-23, with 1,320 made-up leagues scored with real box scores.

Three things came later and were graded on the same 11 seasons, so those numbers are a second look and not a fresh out-of-sample test:

- The learned correction, trained walk-forward: each season only sees the ones before it.
- Opponents and missing teammates.
- The chance to play after ESPN's return date.

The clean test is this season. The page grades every Monday's forecast each morning.

## Trades

3,960 teams made one trade each in week 9. Both players had a season average within one point and a similar share of games played. Then the real season was played out.

| | Titles won | Change for you (95% range) | Seasons better off | The other team |
|---|---|---|---|---|
| No trade | 9.1% | | | |
| Random swap at the same price | 8.6% | −0.5 (−1.3 to +0.4) | 1 of 11 | +0.8 |
| Simple rule, no simulation | 10.5% | +1.4 (+0.3 to +2.5) | 8 of 11 | −1.6 |
| **Title Odds, best for you** | **12.2%** | **+3.2** (+1.4 to +4.9) | 9 of 11 | −2.6 |
| Title Odds, good for both teams | 9.9% | +0.8 (+0.1 to +1.5) | 8 of 11 | +0.4 |
| Best for you, without opponents and teammates | 12.0% | +2.9 (+1.2 to +4.5) | 10 of 11 | −2.4 |

## Title odds

| | Log loss | Favourite won |
|---|---|---|
| Blind pick | 2.303 | 9% |
| The standings | 2.054 | 23% |
| Each team keeps its scoring pace | 1.997 | 26% |
| Season averages, nobody gets hurt | 1.890 | 27% |
| The formula alone | 1.852 | 29% |
| With the learned correction | 1.841 | 30% |
| **With opponents and teammates too, what the page runs** | 1.842 | 30% |

Two ideas made it worse: a neural net for the correction, and correcting each player by his own recent misses. Most of a hot month is luck.

## What each part adds

- **Learned correction.** Gradient boosting trained on old forecasts and what happened next. The average miss in points per game for the rest of the season goes from 3.67 to 3.61 with CatBoost, the one that ships ([`results/ml.json`](../results/ml.json)).
- **Opponents and teammates.** Up to about 9% for the easiest and hardest defences, 1% for home or away, and a few percent when a big teammate is out or comes back. It cut the miss per game by 0.5% and helped in all 11 seasons ([`results/context.json`](../results/context.json)). On the title odds it made no difference you can tell from luck: log loss 1.842 with it and 1.841 without. The same goes for trades, 12.2% of titles against 12.0%.
- **Back from injury.** The old version treated a player as still out after his return date, and gave about 15% to first-week games that he then played 88% of the time. Now he gets 91% of a healthy player's chance. Players back from 8 or more missed games played 78% of their games, and it says 72%, where it used to say 38% ([`results/returns.json`](../results/returns.json)).
- **First game back.** A regular back from 8 or more missed games scores about 16% under his forecast in that game, then close to normal. The plan was to discount his first seven games. That failed on the exam, so the first game alone is a second try: it cut the squared error in that game by 9% (1.2% to 16.8%), in 10 of 11 seasons ([`results/ramp.json`](../results/ramp.json)).

## Two mistakes managers make

Both came up in a real league. They were checked on box scores, with the rules written down first ([`results/streaks.json`](../results/streaks.json)). Neither changed the numbers. The first one is now said on the player page.

- **Dropping a good player after a bad week.** Regulars who scored 75% of their average or less over five games scored 95% of it in their next ten, and 45% more than in the bad week. Hot ones went the other way: 24% under the hot week, 5% over their average. The forecast already gets both right: it is within 1% for cold players (−1.0% to +2.4%) and 2% for hot ones (−0.3% to +3.6%). ESPN's "last 7 days" column is the worst guide of the three. The player page now says this when a regular is far from his average.
- **Picking up a fill-in.** A backup who scored more while a starter was out did not drop back to his old numbers when the starter returned. He scored 2% over the forecast, and 20% over what he had scored with the starter. Moving the forecast toward his with-and-without numbers saved 0.3% of the squared error (−0.2% to +0.7%, 6 of 11 seasons), so it did not ship. It is not a reason to trust a hot week either: the forecast is the better guide.

## Known weak spots

- **Recent seasons.** On 2024-25 and 2025-26, the tuning seasons, the model's best trades added 2.8 points of title odds and the simple rule 2.6. Two seasons are few, but they are the ones most like today ([`results/tuning.json`](../results/tuning.json)).
- **Season averages are hard to beat.** The model beat them in 10 of 11 seasons. On the five seasons with all 30 teams it won four, and the range includes zero.
- **Old seasons had less rest.** Up to 2018-19 it expected players in 75% of games and they played 81%.
- **Return dates.** Whether players come back on ESPN's date is untested, because nobody kept the old dates.
- **Frozen rosters.** The title odds do not count future pickups or injured-reserve moves, and every trade is accepted.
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
| `streaks.py` | Bad weeks, good weeks and fill-ins |
| `../results/` | Every number above, season by season. `tuning.json` is the same test on the two tuning seasons |
