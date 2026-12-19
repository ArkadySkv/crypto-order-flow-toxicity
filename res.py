import pandas as pd

for m in ["2023-10", "2023-12"]:
    df = pd.read_parquet(
        f"data/processed/BTCUSDT_toxicity_features_{m}_v2.parquet",
        columns=["transact_time", "session", "ofi", "ofi_10s"],
    )
    print(f"\n=== {m}")
    print("transact_time dtype:", df["transact_time"].dtype)
    print("transact_time head:", df["transact_time"].head(3).tolist())
    print("session NaN share:", round(df["session"].isna().mean(), 4))
    print("session nunique:", df["session"].nunique(dropna=True))
    print("session head:", df["session"].head(3).tolist())
