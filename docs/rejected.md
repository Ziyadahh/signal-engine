# Rejected ideas

None of these ideas is new. They come from books, papers, courses and forums, and some are ours.
The page has no settings, no names of assets and no results of the paper account.

About seventy ideas were tested in the private engine, and several of them share one row here.
None of the ideas in the tables is in use, with one exception: the few steady shares of the
evaluation contract still run, on paper only. A few passed all the marks that had been written for
them. Some contracts did, and then a coin passed the same marks. The sizing by swing did, before
there was a mark for noise. The book without its ranking did, by one day of 21, and that choice is
still open. One small rule passed as well, no very short averages. It is not in the tables, because
it waits for the next fitting of the models.

Every number on this page is from the private record: it comes from tests on past prices that
cannot be repeated with this repository.

A rejection is a statement about our data, our costs and our marks. It does not say that an idea
is wrong everywhere.

## The marks

Except for five rows, they were written down before each run. Two of the five are the oldest rows:
leaving everything when a fear index is high, and the trend filter for the whole market. Two are
small looks at the second book: pausing the payments, and mixing it into the trend book. The fifth
is the sizing by swing: its simple forms passed the only mark of that time, and the noise mark
came five months later. The list grew during the work. For the contracts the coin came after some
of them had passed. The fourth mark was added when the one day of the month that had always been
tested turned out to be a lucky one.

1. **The same on both sides.** The same prices, costs and names, and dividends counted for both.
2. **Beat the plain rule.** The plain rule is an old one: hold a name while it closes above its
   average of the last 200 days. An idea had to match or beat it on the same names, in the older
   years and in the recent ones.
3. **Beat 95 of 100 random rivals.** Random days, random names or a random order, with
   everything else the same. For a ranking the rival is a lottery among the same names. In other
   words: luck may do as well in at most 5 of 100 tries.
4. **Every day of the month.** A monthly rule can change its names on any of about 21 trading
   days. An idea is judged on all 21, and "better on 12 of 21" is a draw.
5. **Names without hindsight.** A list of today's winners knows the future. Where it mattered,
   the test ran on lists as they were at the time, or on lists drawn by lot.
6. **A draw goes to the simpler rule.** A difference smaller than the noise mark is no difference.

What was measured, with its usual name:

- **The result for each unit of risk** is the Sharpe ratio, for a year of 252 trading days and with
  no interest taken off.
- **The worst fall** is the maximum drawdown on daily closes, and **the swing** is the volatility.
- **The noise mark** is how much a result moves when one number of the ranking changes a little.
  For the long list of names that is 0.11 of the Sharpe ratio and 2 points of the worst fall, for
  example 22 of 100 instead of 20. For the short list it is 0.10 and 3.5 points.

The marks are the first of the steps on the page [How an idea is judged](how_an_idea_is_judged.md).
Most tests were checked by other AI sessions, which had not run them. They recounted the key
numbers with their own code and tried to break the verdict. Several verdicts changed that way.

## Which names to hold

| Idea, and what it promised | How it was tested, and why it was rejected |
| --- | --- |
| **Rank by a longer look-back, or by a slow and a fast one together**<br>A steadier order | *Against the ranking in use, every possible day*<br>The two together were mostly level. The longer ones were mostly worse, and better in the older years of one list |
| **Rank by the change over six months, or three, six and twelve**<br>Classic momentum | *Against 2,000 orders drawn by lot, on two lists without hindsight*<br>Close on one list only: the six months beat 94 of 100, or 88 with dividends. On the other: 13. The mark was 95 |
| **Leave out the most recent month**<br>Less of the short swing back that follows a strong month | *Every possible day*<br>Ahead on 0 to 4 of 21 days |
| **Rank only the names whose own signal says yes**<br>No place for a name that will not be bought | *Both ways, on a long and a short list*<br>On the long list the worst fall grew by half. On the short list it made no difference |
| **Rank each kind of asset in its own list**<br>Wild assets no longer crowd out calm ones | *Against one list, with our models and with the plain rule*<br>Better in one book, worse in another. Where it helped, the plain rule with the same split fell less |
| **More places in the book, or fewer**<br>A smaller fall, or a stronger pick | *Every possible day*<br>More places: under the noise mark. Fewer places: worse since 2018, with a deeper fall |
| **Change the names every week or every two weeks**<br>A faster answer to a turn | *Every possible day, against the monthly change*<br>No win. The weekly change was better than the middle day since 2018, worse before. The day of the month mattered more than how often |
| **Cut the money into four parts, a week apart**<br>Less luck of the day | *Old and recent years, one real and two made-up crashes*<br>The unluckiest version fell 29 of 100, not 41. It earned no more, and missed two of six marks. As a question of safety it is still open |
| **Keep one of several funds that hold much the same shares**<br>Less of one bet counted several times | *With and without the others*<br>No difference |
| **A list that renews itself every year by a fixed rule**<br>Names chosen without knowing the future | *Older and recent years, both had to pass*<br>Passed in the recent years, failed in the older ones. With today's list both looked far better. That gap is hindsight |

The lists that had to pass were named before the run. That matters in the second row: on a newer
list, which did not count, the change over six months was better than 98 of 100 orders.

## When to be in the market

| Idea, and what it promised | How it was tested, and why it was rejected |
| --- | --- |
| **Leave everything when a fear index is high**<br>Protection in a crash | *With and without, same rules*<br>A lower result for each unit of risk, and the same worst fall |
| **A trend filter for the whole market above the models**<br>Fewer deep falls | *Six settings, with and without the filter*<br>A lower result for each unit of risk in all six, and the worst fall was no smaller |
| **The plain rule as a second condition**<br>Fewer deep falls | *With the ranking, and with a fixed place for each name*<br>With the ranking: little or no gain. With fixed places it held well in a made-up crash, and was clearly worse in the older years |
| **Sell at once when a signal ends, not at the monthly change**<br>A smaller worst fall | *Every possible day, older and recent years*<br>The worst fall shrank, mostly through one spring. In nine ordinary years it was better on 0 or 1 of 21 days |
| **Hold the safe asset only while its own trend is up**<br>No refuge that is falling itself | *36 combinations of rules and periods*<br>A lower result for each unit of risk in all 36 |
| **Bonds or dividend payers as the place for idle money**<br>A calmer refuge | *Against the refuge in use*<br>Weaker since 2018. Before that, bonds made the worst fall smaller. None was better in both times |
| **Buy only near an all-time high**<br>Strength that has proved itself | *Seven sets of names and years, against the plain rule*<br>Behind the plain rule in at least five of the seven |
| **A Kalman filter as one more indicator**<br>A trend estimate with less lag | *In the training years only, name by name*<br>Better on 2 of 13 names |
| **An oscillator that leaves at its middle line, or buys above it**<br>A simpler rule with one number less | *Against the form in use*<br>The same, or a little worse |
| **Several models of different speed on one asset**<br>Speeds that cover each other's weak times | *A pilot on four names*<br>The fast model passed on one name, and there the mix did not beat the slow model |
| **Half the plain rule, half our model**<br>Less harm when the model is wrong | *Seven sets of names and years*<br>It did what it promised, and it made the book no better. It reached its mark in none of the seven |
| **Size positions by how much they swing**<br>A smoother ride | *Inside the book, in several forms*<br>Most forms paid for a smaller fall with a lower result for each unit of risk. One simple form was a little ahead on both, under the noise mark, and earned less |
| **The same sizing as a book of its own**<br>Many markets, so that a bad one matters less | *Thirty funds, against the plain rule*<br>Ahead of the plain rule in the older years, and behind it since |

## A second book of cheap and healthy companies

This book buys a few companies each quarter by a ranking on their reports and never sells.

| Idea, and what it promised | How it was tested, and why it was rejected |
| --- | --- |
| **Test each measure alone, then combine the best ones**<br>A ranking made of the measures that work | *35 quarterly purchases, with the index members of each date*<br>No single measure and no combination passed |
| **Rank inside each sector**<br>Cheap compared with its own kind | *The same purchases*<br>When nothing is sold, luck did as well in 17 of 100 tries. With ten new names every quarter it was 3.2, and 6 once the formula was repaired. The mark was 2.5: two forms of the same idea were tried together, so each got half of the usual 5 |
| **Hold more names**<br>A smaller fall | *The same purchases, several sizes*<br>None passed |
| **Buy one or two months later**<br>Reports that are sure to be known | *The same purchases*<br>None passed |
| **Only cheap companies above their own 200-day average**<br>Cheap, but not still falling | *Against random picks from the same list*<br>Luck did as well in 8 of 100 tries |
| **Buy the ten strongest companies of the past year, new every quarter**<br>Strength does the choosing | *The same purchases*<br>Less than the index fund for each unit of risk, with a deeper fall. Ten names by lot did as well in 13 of 100 tries |
| **Pay in more when a fear index is high**<br>More shares bought cheaply | *Against equal payments*<br>A slightly smaller fall, and a slightly lower result. Both had to get better |
| **Pause the payments in a falling market and catch up later**<br>No buying into a fall | *A small look at names that had survived, against equal payments*<br>Less money in the end, and nearly the same fall |
| **Mix this book into the trend book**<br>A smaller fall for both | *A small look, against a mix with an index fund*<br>The fall got deeper, and the index fund did nearly the same. Our earlier number said the opposite: its backtest used the final holdings for all years |

## Evaluation contracts with a fee

Some firms sell an evaluation: you pay a fee, reach a profit goal twice without touching a daily
or a total loss line, and then keep a part of the profit. The question was whether any design is
worth its fee. This project is not affiliated with any prop firm, and nothing was bought.

The public part of this work is the simulator in `signal_engine.research`, and the coin that it
has to be right about first ([decision 5](decisions/0005-a-coin-first.md)).

| Idea, and what it promised | How it was tested, and why it was rejected |
| --- | --- |
| **A few steady shares, held for weeks**<br>Small swings inside the loss lines | *With all costs, against chance*<br>The overnight charge took about nine tenths of the result. In years not used to choose them, the days beat 38 and the names 50 of 100 random ones |
| **One index, out every evening and in again every morning**<br>No overnight charge, a quick answer | *On minute prices with the spread, against a coin*<br>It passed its marks. So did a coin, which made about two thirds as much, and nearly as much in the careful case |
| **A trend filter inside the evaluation**<br>Fewer lost fees | *One index, with and without it, in four parts of the years*<br>About 80 of 100 first attempts lose the fee either way. Starting only in an upward trend saved fees, and earned no more a month |
| **Spread the attempts over time, or wait for a strong market**<br>Luck shared between many starts | *1,500 rebuilt histories of three years*<br>49 of 100 buyers ended above zero. The mark was 95. Waiting for a strong market did no better than luck |
| **A smaller size once the contract pays**<br>An account that lasts | *The same size, half and a quarter*<br>More attempts were paid, and each cut made less money |
| **Never more than a small fixed share at risk, from the first day on**<br>What a careful trader would do | *Three designs, the careful case: years not used for the choice, or weak ones, three times the costs, half of the market's rise*<br>A loss with each |
| **Another contract, for example without the overnight charge**<br>The same design at a lower cost | *The same simulation, then a coin*<br>Some passed every mark of their plan. A coin did nearly as well, or better |

## What the same marks did to the rules we already had

- **The ranking in use.** On three of four lists without hindsight it did worse than equal parts
  of the same names, and on the fourth it was level. It beat a fair lottery on none of them. On
  our own list it beat 82 of 100 lotteries, and the mark was 95. It still runs in the paper book,
  without the claim that it can choose.
- **The same book without its ranking.** Every name keeps one fixed place, and is held while its
  own model says yes. Since 2018 this was calmer than the book with the ranking, earned less, and
  was a little ahead for each unit of risk. It passed its mark, by one day of 21. More than half
  of that lead came from a larger share of the safe asset. With models that had never seen the
  last four years its lead in those years was smaller, and chance alone could make it. In the
  older years it was level with the plain rule on one list of names and behind it on the others.
  In a made-up crash it lost far more than the plain rule and the book with the ranking. In the
  real crash of 2000 the middle of the 21 days was close for all three: 3 to 10 of 100 lost. Single
  days were not. The plain rule ended between 14 lost and level, the book without its ranking
  between 23 and 1 lost, and the book with it between 46 lost and 35 gained. On the day of the
  month in use they lost 9, 11 and 23. So the choice is still open.
- **The lead over the plain rule.** Once both sides keep their idle money in the same safe
  asset, the book and the plain rule are level in the years since 2018. Most of the lead had been
  the refuge. In the years before, the plain rule was ahead.
- **Our choice of indicators.** Since 2018 the fitted models beat the plain rule on most of our
  names, but they were made and chosen on these years. In the years before, they beat it on 7 of
  19. On thirty other names, taken by a fixed rule from those that were index members in 2018 and
  still are, they were ahead on twelve in the years after the fit.
- **"It protects in a crash."** That sentence rested on one year. It was taken out.
- **A gate that counted how many models agreed.** It is on its way out. Without it the book was
  better on 18 of 21 days, by less than the noise mark. The book is simpler without it and no
  worse.
- **The second book's lead over the index fund.** About 44 of every 100 dollars of it came from
  the list alone: it was enough to know today's members and to buy them all. And about two
  fifths of the final money sat in three companies of one industry.

## What stayed

1. Judge a monthly rule on every day of the month, not on one.
2. Look for hindsight in the list of names first. It was worth more than any rule tested on it.
3. Where the loss is capped at a fee, compare with a coin and not with zero.
4. Say so when a result rests on one year, one asset or three companies.
5. An idea that cannot be tested with the data at hand counts as not accepted.
6. Paper trading shows whether a system does what was calculated, and what that costs. It cannot
   choose between two rules that are close: the best candidate would need about 64 years of paper
   to stand out from luck.

## Read more

Public sources for the ideas that come up again and again on this page.

- **The average of ten months or 200 days.** Mebane T. Faber,
  [A Quantitative Approach to Tactical Asset Allocation](https://doi.org/10.3905/jwm.2007.674809),
  The Journal of Wealth Management, 2007. William Brock, Josef Lakonishok and Blake LeBaron,
  [Simple Technical Trading Rules and the Stochastic Properties of Stock Returns](https://doi.org/10.1111/j.1540-6261.1992.tb04681.x),
  The Journal of Finance, 1992.
- **Momentum.** Narasimhan Jegadeesh and Sheridan Titman,
  [Returns to Buying Winners and Selling Losers](https://doi.org/10.1111/j.1540-6261.1993.tb04702.x),
  The Journal of Finance, 1993. The form that leaves out the most recent month is in Clifford S.
  Asness, Tobias J. Moskowitz and Lasse Heje Pedersen,
  [Value and Momentum Everywhere](https://doi.org/10.1111/jofi.12021), The Journal of Finance,
  2013.
- **The luck of the day on which the names change.** Corey Hoffstein, Justin Sibears and Nathan
  Faber,
  [Rebalance Timing Luck: The Difference between Hired and Fired](https://doi.org/10.3905/jii.2019.1.070),
  The Journal of Index Investing, 2019. It also describes the way out, a book in several
  parts.
- **A test after many tries.** Halbert White,
  [A Reality Check for Data Snooping](https://doi.org/10.1111/1468-0262.00152), Econometrica,
  2000. Ryan Sullivan, Allan Timmermann and Halbert White,
  [Data-Snooping, Technical Trading Rule Performance, and the Bootstrap](https://doi.org/10.1111/0022-1082.00163),
  The Journal of Finance, 1999, repeat the study of Brock, Lakonishok and LeBaron with 7,846
  rules instead of 26.
- **Lists of names that survived.** Stephen J. Brown, William Goetzmann, Roger G. Ibbotson and
  Stephen A. Ross,
  [Survivorship Bias in Performance Studies](https://doi.org/10.1093/rfs/5.4.553), The Review of
  Financial Studies, 1992.
- **The race between a goal and a loss line.** It is known as the gambler's ruin. William Feller,
  An Introduction to Probability Theory and Its Applications, volume 1, third edition, Wiley,
  1968, chapter 14.
