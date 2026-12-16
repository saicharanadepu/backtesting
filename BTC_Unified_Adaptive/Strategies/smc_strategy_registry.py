"""Stable research identities. Planned models must not emit signals."""
STRATEGIES = {
    "SMC01": ("Strict", "implemented"),
    "SMC02": ("Early reversal", "implemented"),
    "SMC03": ("Momentum", "implemented"),
    "SMC04": ("FVG retest", "implemented"),
    "SMC05": ("OB retest", "implemented"),
    "SMC06": ("Sequential retest", "implemented"),
    "SMC07": ("Continuation", "implemented"),
    "SMC08": ("External structure reversal", "implemented"),
    "SMC09": ("Internal structure continuation", "implemented"),
    "SMC10": ("Equal highs/lows liquidity sweep", "implemented"),
    "SMC11": ("Inducement and protected swing", "implemented"),
    "SMC12": ("Breaker block retest", "implemented"),
    "SMC13": ("Mitigation block retest", "implemented"),
    "SMC14": ("Inverse FVG reversal", "implemented"),
    "SMC15": ("Premium discount OTE", "implemented"),
    "SMC16": ("Session liquidity sweep", "implemented"),
    "SMC17": ("CISD reversal", "implemented"),
    "SMC18": ("Balanced price range retest", "implemented"),
    "DOW01": ("Dow primary trend", "implemented"),
    "DOW02": ("Dow trend reversal", "implemented"),
    "DOW03": ("Dow trend continuation", "implemented"),
    "DOW04": ("Dow volume confirmation", "implemented"),
    "DOW05": ("Dow secondary pullback", "implemented"),
    "DOW06": ("Dow multi-timeframe alignment", "implemented"),
    "DOW07": ("Dow accumulation breakout", "implemented"),
    "DOW08": ("Dow distribution breakdown", "implemented"),
    "DOW09": ("Dow intermarket confirmation (disabled: external peer required)", "planned"),
    "DOW10": ("Dow liquidity sweep hybrid", "implemented"),
}
def strategy_id(name):
    return next(k for k,(n,status) in STRATEGIES.items() if n==name and status=="implemented")

from adaptive_smc_rsi import VARIANTS

def configuration_ids():
    fixed = {sid if v=="Baseline" else sid+":"+v for sid,(_,status) in STRATEGIES.items() if status=="implemented" for v in ("Baseline",*VARIANTS)}

    return fixed | {x+":LIQ" for x in fixed if ":" in x}
