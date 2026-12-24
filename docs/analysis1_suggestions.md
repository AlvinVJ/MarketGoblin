# **Recommended aggregation framework for Market Goblin**

My recommendation is to stop treating an average as a single calculation. For metrics such as delivery percentage, trade worth and volume, we should calculate several versions of the same metric, each answering a different analytical question.

This is particularly important because Market Goblin is trying to detect unusual market behaviour. A stock can look unusual under one aggregation method and completely ordinary under another.

I'd establish **three primary aggregation perspectives**:

1. **Typical session:** What does a normal trading day look like?
2. **Total market activity:** What happened across all trading sessions combined?
3. **Unusual activity:** How different is the recent behaviour from its historical behaviour?

Then add robust statistical measures to prevent a few extreme sessions from distorting the results.

The old project generally calculates daily metrics first and then takes their arithmetic average. That's a reasonable starting point, but it doesn't always represent the same thing as aggregating the underlying data first.&#x20;

Pasted text(1).txt



# **1. Delivery percentage**

The existing formula is:

\\[ DP_d = \frac{DeliveryVolume_d}{TotalVolume_d}\times100 \\]

The old project calculates this daily and takes the arithmetic average over historical periods.

I would retain that calculation, but introduce four different aggregation methods.

## **Method A: Arithmetic average of daily delivery percentage**

\\[ DP\_{arithmetic} = \frac{1}{N}\sum\_{d=1}^{N}DP_d \\]

**What it answers:** What is the average delivery percentage of a trading session?

Example:

| Day | Total volume | Delivery volume | Delivery % |
| --- | ------------ | --------------- | ---------- |
| 1   | 1,000        | 700             | 70%        |
| 2   | 10,000       | 2,000           | 20%        |
| 3   | 2,000        | 1,000           | 50%        |

\\[ DP\_{arithmetic}=\frac{70+20+50}{3}=46.67\\% \\]

This is useful for understanding typical daily delivery behaviour.

**Keep this metric.**

## **Method B: Volume-weighted delivery percentage**

\\[ DP\_{weighted} = \frac{\sum DeliveryVolume_d} {\sum TotalVolume_d}\times100 \\]

Using the same example:

\\[ DP\_{weighted} = \frac{3700}{13000}\times100 =28.46\\% \\]

**What it answers:** What proportion of all shares traded during this period were marked for delivery?

This gives high-volume trading sessions more influence.

**Same data, different interpretations**

# **46.67%**

Arithmetic average

Typical session delivery behaviour.

# **28.46%**

Volume-weighted

Delivery proportion of total traded volume.

The difference is meaningful: the first two low-volume sessions and the high-volume session contribute equally to the first metric, but not the second.

**My recommendation:** Make this the primary delivery percentage for understanding aggregate market activity.

## **Method C: Median daily delivery percentage**

\\[ DP\_{median}=Median(DP_1,\ldots,DP_N) \\]

Using our example:

\\[ Median(70,20,50)=50\\% \\]

**What it answers:** What is the middle or typical observation, without being as sensitive to extreme sessions?

This is useful when a stock occasionally experiences unusual delivery spikes.

For example, a stock with delivery percentages of:

`30%, 32%, 31%, 29%, 95%`

has an arithmetic average of 43.4%, but a median of 31%.

The median tells us that the 95% observation is not representative of the usual behaviour.

## **Method D: Recent versus historical delivery change**

Rather than just calculating historical averages, compare recent activity against the preceding baseline.

\\[ DPChange = DP\_{recent,weighted}-DP\_{baseline,weighted} \\]

For example:

- Previous 20 sessions: 25%.
- Recent 5 sessions: 40%.

\\[ DPChange=40-25=15\text{ percentage points} \\]

Also calculate the relative change:

\\[ DPRatio=\frac{40}{25}=1.6 \\]

This tells us delivery percentage has increased by 60% relative to its baseline.

Both numbers are useful. A 15-percentage-point increase and a 1.6x increase are different ways of describing the same change.

### **My recommended delivery metrics**

| Metric                        | Purpose                      | Priority  |
| ----------------------------- | ---------------------------- | --------- |
| Arithmetic daily average      | Typical session              | High      |
| Volume-weighted average       | Aggregate delivery behaviour | Very high |
| Median daily percentage       | Robust typical session       | Medium    |
| Recent vs baseline difference | Detect changing behaviour    | Very high |
| Recent vs baseline ratio      | Detect relative spike        | Very high |
| Standard deviation / MAD      | Measure variability          | Medium    |

# **2. Trade worth**

The existing formula is:

\\[ TW_d=\frac{TotalVolume_d\times AveragePrice_d}{TotalTraders_d} \\]

Or equivalently:

\\[ TW_d=\frac{Turnover_d}{TotalTraders_d} \\]

This attempts to measure average traded monetary value per reported trader.

The important distinction here is that there are multiple valid ways to aggregate this metric.

## **Method A: Arithmetic average of daily trade worth**

\\[ TW\_{arithmetic} = \frac{1}{N}\sum\_{d=1}^{N} \frac{Turnover_d}{Traders_d} \\]

This gives every trading session equal importance.

**Interpretation:** How much turnover does a reported trader account for on an average day?

This is useful for detecting whether typical daily trading activity per participant is increasing.

## **Method B: Aggregate turnover / aggregate trader-days**

\\[ TW\_{pooled} = \frac{\sum Turnover_d}{\sum Traders_d} \\]

Consider:

| Day | Turnover   | Traders | Trade worth |
| --- | ---------- | ------- | ----------- |
| 1   | ₹10 crore  | 100     | ₹10 lakh    |
| 2   | ₹100 crore | 1,000   | ₹10 lakh    |
| 3   | ₹20 crore  | 100     | ₹20 lakh    |

Arithmetic average:

\\[ TW\_{arithmetic}=\frac{10+10+20}{3} =₹13.33\text{ lakh} \\]

Pooled calculation:

\\[ TW\_{pooled}=\frac{130}{1200} =₹10.83\text{ lakh} \\]

**Why does this matter?**

The arithmetic average treats a day with 100 reported traders the same as a day with 1,000.

The pooled calculation gives more influence to days with greater reported participation.

However, there is an important naming distinction:

The pooled result is turnover per reported trader-day, not turnover per unique trader over the entire period.

The same trader can appear in multiple sessions. Also, if NSE and BSE trader counts overlap, adding them doesn't produce unique participants.

## **Method C: Median daily trade worth**

\\[ TW\_{median}=Median(TW_1,\ldots,TW_N) \\]

This reduces the influence of exceptional trading sessions.

Suppose daily trade worth is:

`₹10L, ₹11L, ₹10L, ₹12L, ₹100L`

Arithmetic average = ₹28.6 lakh.

Median = ₹11 lakh.

The median provides a much better representation of normal daily behaviour in this example.

## **Method D: Weighted recent trade worth**

I'd also compare recent trade worth with the previous historical period.

\\[ TWChange = \frac{TW\_{recent,pooled}} {TW\_{baseline,pooled}} \\]

For example:

- Recent five sessions: ₹18 lakh.
- Previous 20 sessions: ₹12 lakh.

\\[ TWChange=1.5 \\]

This indicates a 50% increase in turnover per reported trader-day.

### **One additional improvement: Separate participation from trade worth**

Trade worth alone can be misleading.

Consider:

| Metric      | Previous period | Recent period |
| ----------- | --------------- | ------------- |
| Traders     | 100             | 200           |
| Turnover    | ₹10 crore       | ₹30 crore     |
| Trade worth | ₹10 lakh        | ₹15 lakh      |

There are two simultaneous changes:

- Participation doubled.
- Turnover per reported trader increased by 50%.

These are different signals.

I would always calculate trader-count growth alongside trade-worth growth.

### **My recommended trade-worth metrics**

| Metric                         | Purpose                                  | Priority  |
| ------------------------------ | ---------------------------------------- | --------- |
| Arithmetic daily average       | Typical daily trade worth                | High      |
| Pooled trade worth             | Participation-weighted trade worth       | Very high |
| Median daily trade worth       | Resistant to extreme sessions            | Medium    |
| Recent / baseline pooled ratio | Detect increased activity per trader-day | Very high |
| Trader-count ratio             | Detect participation growth              | Very high |
| Trade-worth standard deviation | Detect unstable activity                 | Medium    |

# **3. Volume**

Volume is slightly different from delivery percentage and trade worth.

Volume is an additive metric. We should not treat it exactly like a ratio.

The old project calculates historical average volume indirectly from turnover divided by today's closing price. I'd replace that with actual historical volume data.&#x20;

Pasted text(1).txt



I recommend five aggregation methods.

## **Method A: Arithmetic average daily volume**

\\[ V\_{avg}=\frac{\sum\_{d=1}^{N}V_d}{N} \\]

This is the average number of shares traded per session.

**Interpretation:** How much does this stock normally trade on a daily basis?

This should be the primary historical volume baseline.

## **Method B: Median daily volume**

\\[ V\_{median}=Median(V_1,\ldots,V_N) \\]

Useful when a stock has occasional enormous volume spikes.

Example:

`10K, 12K, 11K, 9K, 100K`

| Method             | Result |
| ------------------ | ------ |
| Arithmetic average | 28,400 |
| Median             | 11,000 |

The average is heavily distorted by the exceptional session.

The median provides a better indication of normal activity.

## **Method C: Total volume**

\\[ V\_{total}=\sum\_{d=1}^{N}V_d \\]

This is useful for measuring total market activity over the entire period.

I would expose this separately from average daily volume.

For example, when investigating a sustained accumulation-like pattern, knowing that 5 million shares traded over 20 sessions can be useful independently of knowing that average daily volume was 250,000.

## **Method D: Recent volume versus baseline**

This is one of the most useful metrics for Market Goblin.

\\[ VolumeRatio = \frac{AverageVolume\_{recent}} {AverageVolume\_{baseline}} \\]

For example:

- Recent five sessions: 500,000 shares/day.
- Previous 20 sessions: 200,000 shares/day.

\\[ VolumeRatio=2.5 \\]

The stock is trading at 2.5 times its preceding baseline.

I would calculate this using both arithmetic averages and medians.

## **Method E: Volume normalized by free-float shares**

This is an additional metric I'd introduce.

\\[ TurnoverRatio = \frac{TradedVolume}{FreeFloatShares}\times100 \\]

This is different from monetary turnover.

It tells us what percentage of the available free-float shares changed hands.

For example:

| Stock | Daily volume | Free float  | Free-float turnover |
| ----- | ------------ | ----------- | ------------------- |
| A     | 1 million    | 10 million  | 10%                 |
| B     | 1 million    | 100 million | 1%                  |

Both stocks have identical trading volume, but their relative activity is very different.

This can be particularly useful when comparing stocks of different sizes.

### **My recommended volume metrics**

| Metric                          | Purpose                        | Priority  |
| ------------------------------- | ------------------------------ | --------- |
| Average daily volume            | Normal activity                | Very high |
| Median daily volume             | Robust normal activity         | High      |
| Total period volume             | Cumulative activity            | Medium    |
| Recent / baseline volume ratio  | Detect unusual volume          | Very high |
| Free-float turnover             | Normalize across stocks        | High      |
| Volume standard deviation / MAD | Measure volatility of activity | Medium    |

# **4. Combining NSE and BSE correctly**

Since the old project combines exchange data, we should establish common aggregation rules before calculating historical metrics.

The important principle is:

**Aggregate the underlying numerators and denominators before calculating ratios.**

Consider a stock listed on both exchanges.

| Metric          | NSE      | BSE      |
| --------------- | -------- | -------- |
| Total volume    | 100,000  | 10,000   |
| Delivery volume | 40,000   | 8,000    |
| Turnover        | ₹1 crore | ₹12 lakh |
| Traders         | 1,000    | 200      |

The correct combined calculations are:

**Combined delivery percentage**

\\[ \frac{40,000+8,000}{100,000+10,000}\times100 =43.64\\% \\]

**Combined VWAP**

\\[ \frac{1,00,00,000+12,00,000}{110,000} =₹101.82 \\]

**Combined trade worth**

\\[ \frac{1,12,00,000}{1,000+200} =₹93,333.33 \\]

The last calculation is turnover per combined reported trader count, with the caveat that the same participant could appear on both exchanges.

Do not calculate the arithmetic average of NSE and BSE delivery percentages or trade worth.

For volume, add the quantities. For turnover, add the monetary values. For ratios, aggregate their underlying components first.

This should apply consistently to every historical period too.

# **5. My proposed aggregation architecture**

I would implement the following aggregation methods centrally rather than allowing each report to decide how to calculate an average.

**Aggregation methods**

Method 1

**Arithmetic aggregation**

Equal importance to every trading session.

Used for typical daily behaviour.

Method 2

**Ratio of sums / pooled aggregation**

Aggregate numerators and denominators before division.

Used for total-period proportions and trader-day-weighted metrics.

Method 3

**Median aggregation**

Resistant to exceptional observations.

Used for typical behaviour in irregular datasets.

Method 4

**Recent versus baseline**

Compare recent sessions against preceding sessions.

Used for detecting changes in behaviour.

Method 5

**Statistical aggregation**

Standard deviation, MAD and percentiles.

Used for identifying unusual observations and consistency.

## **Recommended metric catalogue**

Here is the actual set I'd implement.

| Base metric  | Arithmetic | Pooled / ratio of sums | Median | Recent vs baseline |
| ------------ | ---------- | ---------------------- | ------ | ------------------ |
| Delivery %   | Yes        | Yes                    | Yes    | Yes                |
| Trade worth  | Yes        | Yes                    | Yes    | Yes                |
| Volume       | Yes        | Sum                    | Yes    | Yes                |
| Turnover     | Yes        | Sum                    | Yes    | Yes                |
| Trader count | Yes        | Sum                    | Yes    | Yes                |

I'd additionally calculate standard deviation and MAD for delivery percentage, trade worth, volume and turnover.

Note that for volume and turnover, the pooled calculation is a sum, not a weighted average. We should distinguish these operations in the implementation.

# **6. How should we handle historical windows?**

I would standardize all historical periods around trading sessions rather than calendar dates.

The old project uses previous calendar weeks and months for several calculations, which can make comparisons inconsistent.&#x20;

Pasted text(1).txt



My suggested windows:

| Window   | Sessions | Purpose                         |
| -------- | -------- | ------------------------------- |
| Short    | 5        | Immediate activity              |
| Medium   | 20       | Approximately one trading month |
| Long     | 60       | Approximately one quarter       |
| Extended | 252      | Approximately one trading year  |

For every metric, calculate the aggregation methods over these windows.

There is one important additional rule:

**Never include the current session in its own historical baseline.**

For example, if we're evaluating today's volume:

- Recent volume: today's volume.
- Short-term baseline: preceding 5 completed sessions.
- Medium-term baseline: preceding 20 completed sessions.
- Long-term baseline: preceding 252 completed sessions.

For a five-session recent average, compare against the preceding 20 sessions, excluding those five recent sessions.

This avoids overlapping comparison periods.

# **7. Example: How multiple aggregation methods improve detection**

Let's imagine a stock has the following recent behaviour.

**Historical versus recent activity**

| Metric                   | Previous 20 sessions | Recent 5 sessions |
| ------------------------ | -------------------- | ----------------- |
| Delivery % (arithmetic)  | 28%                  | 42%               |
| Delivery % (weighted)    | 25%                  | 30%               |
| Delivery % (median)      | 27%                  | 41%               |
| Trade worth (arithmetic) | ₹10L                 | ₹18L              |
| Trade worth (pooled)     | ₹9L                  | ₹13L              |
| Volume (average)         | 200K                 | 350K              |
| Volume (median)          | 190K                 | 320K              |

**What do we learn?**

Delivery percentage (arithmetic)

+50%

Delivery percentage (weighted)

+20%

Trade worth (arithmetic)

+80%

Trade worth (pooled)

+44.4%

Volume (average)

+75%

This reveals something interesting.

The arithmetic delivery percentage has increased considerably more than the volume-weighted percentage.

That suggests some sessions may have experienced particularly high delivery percentages without accounting for most of the traded volume.

Meanwhile, trade worth and volume have increased substantially.

This is a much richer picture than simply saying:

*Delivery percentage increased by 50%.*

It lets us investigate whether the change is:

- Broadly sustained across sessions.
- Concentrated in a few sessions.
- Associated with higher overall trading activity.
- Associated with increased activity per reported trader.

That's exactly the kind of distinction Market Goblin should be capable of making.

# **8. Concrete implementation recommendation**

I'd create a reusable aggregation function rather than implementing these calculations separately in every report.

For example, conceptually:

```python
aggregate_metric(
    metric="delivery_percentage",
    window=20,
    methods=[
        "arithmetic_mean",
        "weighted_mean",
        "median",
        "standard_deviation",
        "mad",
    ],
)
```

The underlying metric definitions would specify their numerators and denominators.

For example:

```python
METRICS = {
    "delivery_percentage": {
        "numerator": "delivery_volume",
        "denominator": "total_volume",
        "unit": "percentage",
    },
    "trade_worth": {
        "numerator": "turnover",
        "denominator": "trader_count",
        "unit": "currency_per_trader_day",
    },
    "volume": {
        "numerator": "total_volume",
        "unit": "shares",
    },
}
```

The actual implementation should also specify which aggregation methods are valid for each metric, rather than blindly applying every method to everything.

For example, weighted delivery percentage uses total volume as its weight, whereas pooled trade worth uses trader count as its denominator.

Additional safeguards:

- Exclude missing observations rather than treating them as zero.
- Handle zero denominators explicitly.
- Require a minimum number of valid sessions.
- Keep exchange-level and combined-market calculations distinguishable.
- Adjust historical price/volume series for stock splits and similar corporate actions where appropriate.
- Keep raw daily observations available for backtesting.
- Record the exact sessions included in every historical calculation.

## **Final recommendation: What I would actually build first**

Recommended implementation order

| Priority | Implementation                                     |
| -------- | -------------------------------------------------- |
| 1        | Arithmetic and volume-weighted delivery percentage |
| 2        | Arithmetic and pooled trade worth                  |
| 3        | Average and median daily volume                    |
| 4        | Recent-versus-preceding-period ratios              |
| 5        | Median and MAD for anomaly detection               |
| 6        | Free-float-normalized volume                       |
| 7        | Statistical scoring across multiple metrics        |

One final design decision: **don't collapse these aggregation methods into one composite number immediately.**

For example, if delivery percentage is elevated according to its arithmetic mean but not its volume-weighted mean, that disagreement is itself useful information.

I would preserve all the underlying measurements and let the detection engine decide how much importance to give each one.

That gives Market Goblin the flexibility to discover patterns we haven't explicitly anticipated, rather than forcing every stock into a single predefined interpretation.