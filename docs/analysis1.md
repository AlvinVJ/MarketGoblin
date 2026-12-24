I've gone through the calculations and report definitions in the attached analysis. My overall impression is that the old application has some genuinely interesting detection ideas. It is trying to identify accumulation-like activity, unusual participation, sustained buying interest and volume contraction.

However, there are some mathematical and conceptual problems worth fixing before carrying these ideas into Market Goblin.

The most important thing I want to highlight is that there are two different kinds of problems:
1. Calculation problems: The formula doesn't accurately measure what its name or interpretation suggests.
2. Analytical problems: The formula is mathematically valid, but the metric may not be particularly useful for identifying the market behaviour we're interested in.
I'll go through both.
1. First, the unusual averaging methods
This is probably the most important part of the old project's calculations.

There are several places where the application deliberately avoids simple arithmetic averages. That is actually a good thing.
A. Average price across NSE and BSE
The old application calculates:
\[
P_{combined} =
\frac{T_{NSE}+T_{BSE}}
{V_{NSE}+V_{BSE}}
\]

Where:
- \(T\) = turnover
- \(V\) = traded volume
This is effectively a combined volume-weighted average price (VWAP).

Why is this significant?

Consider this example:
Exchange	Volume	Average price	Turnover
NSE	10,000	₹100	₹10,00,000
BSE	1,000	₹110	₹1,10,000
A simple arithmetic average gives:
\[
\frac{100+110}{2} = ₹105
\]

But the old application calculates:
\[
\frac{10,00,000+1,10,000}{10,000+1,000}
= ₹100.91
\]

Why the difference matters
Simple average
₹105.00

Volume-weighted average
₹100.91


NSE accounts for approximately 91% of the combined traded quantity. It should therefore have significantly more influence on the combined price.

An arithmetic average gives both exchanges equal importance, regardless of how much trading actually happened on each exchange.

The weighted approach answers a more meaningful question:

At what average price did the combined quantity of shares actually trade?

This is useful because the application subsequently uses this price to calculate:
- Delivery turnover.
- Total turnover.
- Average trade worth.
- Other derived metrics.
If the combined price is inaccurate, it can propagate errors into several downstream metrics.

I would absolutely preserve this calculation.

There is one condition: both exchanges' turnover and volume must use consistent units and definitions.
B. The same issue exists when averaging delivery percentage
The old application calculates daily delivery percentage:
\[
DP_d = \frac{DeliveryVolume_d}{TotalVolume_d}\times100
\]

It then averages these daily percentages over historical periods.

For example:
Day	Total volume	Delivery volume	Delivery %
Day 1	100	90	90%
Day 2	10,000	2,000	20%
The arithmetic average is:
\[
\frac{90+20}{2}=55\%
\]

But the delivery percentage across the combined trading volume is:
\[
\frac{90+2000}{100+10000}\times100
=20.69\%
\]

That's a massive difference.
Two different interpretations
55%
Average daily delivery %

Each trading session gets equal importance.

20.69%
Volume-weighted delivery %

High-volume sessions have proportionately greater importance.



Neither calculation is universally wrong. They measure different things.
- Arithmetic average: What does a typical trading session's delivery percentage look like?
- Volume-weighted average: What proportion of all shares traded during this period were delivered?
For Market Goblin, I would calculate and retain both.

Why? Because they can reveal different behaviour.

Imagine a stock has low-volume days with unusually high delivery percentages. The arithmetic average might reveal that pattern, even though those sessions contribute very little to total traded quantity.

That might itself be interesting.
C. Average trade worth
The old application calculates:
\[
TW_d = \frac{Turnover_d}{Traders_d}
\]

And then averages this daily value over the historical period.

This measures average turnover per reported trader per session.

However, there are two possible ways to calculate the historical average.

Method 1: Arithmetic average of daily trade worth
\[
TW_{avg} = \frac{1}{N}\sum_{d=1}^{N}
\frac{Turnover_d}{Traders_d}
\]

Method 2: Aggregate turnover divided by aggregate trader-days
\[
TW_{weighted} =
\frac{\sum Turnover_d}{\sum Traders_d}
\]

These are not necessarily equal.

Method 1 treats every trading day equally.

Method 2 gives more influence to sessions with more reported traders.

There is another important limitation: the sum of daily trader counts represents trader-days, not unique traders across the entire historical period.

If a trader participates on 20 different days, they are counted 20 times.

Also, when combining NSE and BSE, summing trader counts does not necessarily produce unique participants. The same participant may trade on both exchanges.

My recommendation: Keep daily trade worth as a metric, but be careful about calling it average trader behaviour. It is average reported turnover per exchange-reported trader, not necessarily average investment per unique investor.
2. Logical flaws in the existing metrics
Now let's examine the actual formulas.

These are the issues I would prioritize.
A. VINOD 3M and VINOD 13M
Current formula:
\[
VINOD_{3M} =
\frac{DT_{1D}\times TW_{1D}}
{DT_{3M}\times TW_{3M}}
\]

The problem is that this multiplies two ratios of different underlying concepts.

Delivery turnover measures delivered quantity multiplied by price.

Trade worth measures turnover per reported trader.

Consequently, both metrics are related to overall trading activity.

Multiplying them can amplify the same underlying activity twice.

For example:
Metric	Historical	Today	Ratio
Delivery turnover	10	20	2x
Trade worth	100	200	2x
VINOD becomes:
\[
2\times2=4
\]

The result is 4x, even though each individual metric increased by 2x.

This isn't necessarily mathematically wrong, but it creates an exaggerated-looking signal.

Suggested improvement:

Keep the individual ratios:
\[
R_{DT}=\frac{DT_{today}}{DT_{baseline}}
\]

\[
R_{TW}=\frac{TW_{today}}{TW_{baseline}}
\]

Then, if you want a combined score, experiment with:
\[
Score=\sqrt{R_{DT}\times R_{TW}}
\]

This geometric mean is easier to interpret.

If both metrics increase 2x, the score is 2x rather than 4x.

I would also retain the individual components so we can understand why a stock scored highly.
B. 13M AVG VOL
Current calculation:
\[
Volume_{13M} =
\frac{AverageTurnover_{13M}\times10^7}
{CurrentClose}
\]

This is an estimated historical average volume expressed at today's price.

It is not actual historical average volume.

Consider a stock whose historical average turnover was ₹10 crore.

If today's price is ₹100:
\[
Volume = \frac{10\times10^7}{100}
=10,00,000
\]

If today's price is ₹200:
\[
Volume = 5,00,000
\]

The historical turnover hasn't changed. Only today's price has changed.

This makes the resulting volume estimate sensitive to price appreciation.

Improvement: Calculate actual historical average volume directly from historical volume records.

If you want to compare monetary activity, use turnover instead.

Don't convert historical turnover into historical volume using today's closing price unless you explicitly want a price-normalized estimate.
C. PERCENT SPIKE
Current calculation:
\[
PercentSpike =
\frac{Delivery\%_{today}}
{AverageDelivery\%_{13M}}
\]

This is reasonable as a relative measure.

However, there are two limitations.
1. A stock with a historically low delivery percentage can generate an enormous spike from a relatively small absolute change.
2. A stock with an already high delivery percentage may never generate a particularly impressive spike.
Example:
Stock	Historical	Today	Spike
A	5%	15%	3x
B	50%	65%	1.3x
Stock A looks much more unusual according to this metric.

But Stock B has a much higher absolute delivery percentage.

Improvement: Retain both:
- Relative delivery spike.
- Absolute delivery percentage.
Potentially also calculate the difference in percentage points.
\[
\Delta DP=DP_{today}-DP_{baseline}
\]

This prevents relative ratios from becoming the only indicator.
D. SHRINK VOLUME
Current calculation:
\[
ShrinkVolume =
\frac{13M\ AverageVolume}{Today'sVolume}
\]

A value above 1 means today's volume is below the historical average.

The problem is the name and interpretation.

This isn't really measuring volume contraction as a pattern.

It's measuring how much lower today's volume is compared with the estimated historical average.

Furthermore, the report requires:
- Delivery spike count greater than 15.
- Shrink volume greater than 2.5 times its preceding 20-day average.
- Today's shrink volume being the maximum within the 20-day window.
There are two problems.

First: The metric is based on a long-term average, but its selection compares that ratio against a short-term average.

This can make the results difficult to interpret.

Second: High delivery spike count and shrinking volume are not necessarily contradictory or meaningless, but their relationship needs to be understood.

A stock with low trading volume and high delivery percentage could indicate relatively concentrated delivery activity.

However, it doesn't establish accumulation by itself.

I'd separate this into two independent signals:
- Volume contraction: Is total trading volume declining?
- Delivery intensity: Is delivery becoming a larger proportion of traded volume?
Then look for stocks satisfying both.
3. Problems with the report selection logic
These are arguably more important than the individual formulas.
A. Volume Spike
Current condition:
\[
\frac{VP_{today}+VP_{yesterday}}{2}
\geq 2\times VP_{3M}
\]

Where VP means volume per trader.

The issue is that today's and yesterday's values are averaged before comparison.

Suppose:
- Today = 5x historical average.
- Yesterday = 1x historical average.
The result is only 3x.

That's fine if the objective is to identify two-day elevated activity.

But if the objective is to identify today's unusual activity, the averaging hides the spike.

Improvement: Calculate separate signals:
- Today's volume per trader relative to baseline.
- Yesterday's volume per trader relative to baseline.
- Two-day average relative to baseline.
This allows us to distinguish a sudden spike from sustained activity.
B. TradeWorth Movement
Current conditions:
- 5D delivery turnover greater than 1M.
- 1M delivery turnover greater than 3M.
- Similar conditions for trade worth.
- Price appreciation between 5% and 10%.
The problem is that these windows overlap.

The five-day period is part of the one-month period, which is part of the three-month period.

Therefore, the comparison isn't between independent periods.

It is comparing a shorter period against a longer period that includes the shorter period.

This dilutes the difference.

Improvement: Compare the recent period against the preceding period.

For example:
\[
R_{DT} =
\frac{AverageDT_{last5sessions}}
{AverageDT_{previous20sessions}}
\]

This answers a much clearer question:

Has delivery turnover increased recently compared with the period immediately before it?

You can still retain 3M and 13M baselines for broader context.
C. Trending
This report requires all six conditions to be satisfied:
- D0 3M ratio greater than 1.5.
- D0 13M ratio greater than 1.5.
- D1 3M ratio greater than 1.5.
- D1 13M ratio greater than 1.5.
- D2 3M ratio greater than 1.5.
- D2 13M ratio greater than 1.5.
Additionally:
- Delivery percentage spike greater than 1.1.
- Price above 50-day average.
The problem is that this is extremely restrictive.

It also combines multiple highly correlated conditions.

For example, delivery turnover and trade worth can both rise because of increased trading activity.

Requiring both to independently cross the same threshold doesn't necessarily provide two independent confirmations.

Improvement: Divide conditions into categories:
Category	Example
Activity	Delivery turnover elevated
Participation	Trade worth elevated
Delivery	Delivery percentage elevated
Persistence	Activity sustained for 3 sessions
Price confirmation	Price above moving average
Then build a score rather than requiring every condition to pass.

This would allow us to identify different strengths of activity rather than only stocks satisfying every condition.
D. Trial
This report is conceptually interesting.

It looks for:
- Increased delivery turnover.
- Increased delivery percentage.
- Increased trade worth.
- 5–10% price appreciation.
- Increased trader participation.
However, it has a significant weakness.

The price condition only accepts stocks appreciating between 5% and 10% over five sessions.

A stock appreciating 11% is rejected.

A stock appreciating 4.9% is also rejected.

This is an arbitrary boundary unless there's a specific trading hypothesis behind it.

I'd retain price appreciation as a continuous metric instead of making it an absolute inclusion condition.

For example:
- Price change over 5 sessions.
- Price change over 10 sessions.
- Price change relative to sector/index.
- Price relative to moving averages.
Then use these to rank or classify stocks.
4. Other technical and logical issues
These are problems identified in the attached analysis that deserve attention.
Issue	Why it matters	Suggested improvement
Calendar days vs trading sessions	A 50-calendar-day average isn't a 50-session average.	Use trading-session windows.
Historical averages	Different metrics use different averaging semantics.	Explicitly define each aggregation.
Future records in spike count	Historical reports can be influenced by future data.	Enforce an upper date boundary.
Inner joins	Stocks missing one historical window can disappear entirely.	Use appropriate left joins and missing-data handling.
Rerun-dependent spike counts	Reprocessing can change historical counts.	Make calculations deterministic and idempotent.
V.PRICE	Current close is compared with the preceding four available dates.	Clearly define the reference window.
DEL SPIKE COUNT	Depends on previously persisted spike values.	Derive from canonical historical observations.
Fixed thresholds	1.5x may mean different things for different stocks.	Experiment with stock-relative thresholds.
Pasted text(1).txt
One additional issue worth emphasizing is the difference between calendar-month averages and fixed-session averages.

A three-calendar-month period doesn't necessarily contain the same number of trading sessions for every observation.

For a system intended to detect unusual market activity, I would standardize historical windows using trading sessions.

For example:
- 5 sessions.
- 20 sessions.
- 60 sessions.
- 252 sessions.
This gives more predictable comparisons.
5. Improvements I'd introduce to the calculation engine
Rather than simply fixing individual reports, I'd change how the underlying calculations are organized.

I would separate the system into four layers.
1. Raw market data

NSE/BSE prices, volume, turnover, delivery volume, traders

2. Canonical metrics

VWAP, turnover, delivery %, trade worth, volume per trader

3. Historical comparisons

5D, 20D, 60D, 252D averages, ratios, deviations, trends

4. Detection patterns

Accumulation-like activity, volume spikes, participation changes, contraction


The key idea is that reports shouldn't implement their own calculations independently.

For example, if five reports need three-month average delivery turnover, all five should consume the same canonical metric.

This avoids inconsistencies.
A. Introduce multiple aggregation methods
For every metric, define how it should be aggregated.
Metric	Recommended aggregation
Average price	Total turnover / total volume
Delivery percentage	Both arithmetic and volume-weighted
Delivery turnover	Daily average and period total
Total turnover	Daily average and period total
Trade worth	Daily average and aggregate turnover / trader-days
Volume per trader	Daily average and aggregate volume / trader-days
Closing price	Session-based average
Trader count	Daily average, maximum and trend
This is especially important because the word average alone doesn't describe a calculation sufficiently.

A metric should specify whether it represents:
- Average trading session.
- Average traded quantity.
- Average monetary value.
- Weighted average.
- Period total.
B. Introduce relative comparisons
Instead of relying entirely on absolute values, calculate ratios.

For example:
\[
ActivityRatio =
\frac{AverageTurnover_{last5}}
{AverageTurnover_{previous20}}
\]

\[
DeliveryRatio =
\frac{AverageDeliveryTurnover_{last5}}
{AverageDeliveryTurnover_{previous20}}
\]

\[
ParticipationRatio =
\frac{AverageTraders_{last5}}
{AverageTraders_{previous20}}
\]

These help identify changes relative to a stock's own behaviour.

A ₹100 crore turnover might be completely ordinary for one stock and extraordinary for another.
C. Introduce statistical deviation
This is one improvement I'd seriously consider.

Instead of only comparing current values against historical averages, calculate standard deviations.
\[
Z =
\frac{Today'sValue-HistoricalMean}
{HistoricalStandardDeviation}
\]

For example:
Stock	Historical mean	Standard deviation	Today	Z-score
A	100	10	150	5
B	100	40	150	1.25
Both stocks have increased by 50%.

But Stock A's behaviour is much more unusual relative to its own history.

This is a potentially powerful addition to Market Goblin.

For financial activity data, I'd also experiment with log transformations and robust statistics such as median and median absolute deviation (MAD). They can reduce the influence of extreme historical spikes.
6. What I would retain, modify and reconsider
Here's my assessment of the six existing reports.
Legacy report	My assessment	Direction
Main	Keep	Retain as the central metrics dashboard.
Volume Spike	Modify	Separate single-day spikes from sustained activity.
TradeWorth Movement	Modify	Use non-overlapping comparison windows.
Trending	Modify	Replace rigid conditions with persistence and scoring.
Trial	Modify	Make price appreciation a ranking signal.
Shrink Volume	Rework	Separate volume contraction from delivery intensity.
7. My biggest recommendation: Don't confuse activity with accumulation
This is a conceptual point I think Market Goblin should be built around.

The old application frequently treats:
- Increased delivery turnover.
- Increased delivery percentage.
- Increased trade worth.
- Increased trader participation.
- Price appreciation.
As evidence of accumulation.

But these are not necessarily the same thing.

Consider four scenarios:
Scenario	What the data shows	Possible interpretation
1	High delivery %, high turnover, rising price	Potential accumulation-like activity
2	High delivery %, falling price	Potential distribution, selling pressure or absorption
3	Low delivery %, high turnover, rising price	Speculative or intraday-heavy activity
4	Low volume, high delivery %	Concentrated delivery activity, but potentially insignificant in absolute terms
Delivery data doesn't tell us whether the buyer is accumulating or the seller is distributing.

Every transaction has both sides.

What we can identify is unusual market behaviour and patterns consistent with particular hypotheses.

That distinction will make Market Goblin considerably more useful.
8. What I'd prioritize implementing
If I were rebuilding the old calculation system, this would be my order:
P0
Correctness of existing calculations

- Correct historical date boundaries.
- Eliminate future-data leakage.
- Fix calendar-day versus trading-session windows.
- Standardize aggregation semantics.
- Make historical calculations deterministic.
P1
Improve metric quality

- Volume-weighted delivery percentage.
- Actual historical average volume.
- Better trade-worth aggregation.
- Non-overlapping historical comparisons.
- Median and standard deviation.
P2
New detection capabilities

- Sustained activity detection.
- Volume contraction detection.
- Unusual delivery activity.
- Participation anomalies.
- Price/activity divergence.
P3
Validation

- Historical backtesting.
- Compare detection thresholds.
- Measure false positives.
- Track what happens to identified stocks over subsequent sessions.

Final thought
I think the old application has a good foundation, particularly in its attempt to combine delivery activity, monetary activity, trader participation and price movement.

But I'd be careful about preserving its custom formulas simply because they were used previously.

The most valuable thing to preserve is the market hypothesis behind each calculation, not necessarily the calculation itself.

For Market Goblin, I'd build a reusable metric engine and a separate detection engine. Then we can experiment with different formulas, thresholds and combinations without rewriting the underlying system.

One particularly worthwhile next step would be to create a mathematical specification for every legacy metric, including its aggregation method, units, interpretation, edge cases and replacement formula. That would give us a reliable foundation before implementing the detection patterns.


