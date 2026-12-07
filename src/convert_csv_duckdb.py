# CSV -> parquet, schema-aware: spot aggTrades = 8 cols (is_best_match
# отсекается), futures = 7. Tier fingerprint по фактическому NF, не по памяти.
import sys
import duckdb
import pandas as pd

src, dst = sys.argv[1], sys.argv[2]
nf = pd.read_csv(src, nrows=1, header=None).shape[1]

base = ("{'agg_trade_id': 'BIGINT', 'price': 'DOUBLE', 'quantity': 'DOUBLE', "
        "'first_trade_id': 'BIGINT', 'last_trade_id': 'BIGINT', "
        "'transact_time': 'BIGINT', 'is_buyer_maker': 'BOOLEAN'")
spec = base + ", 'is_best_match': 'VARCHAR'}" if nf == 8 else base + "}"
select7 = ("agg_trade_id, price, quantity, first_trade_id, last_trade_id, "
           "transact_time, is_buyer_maker")

con = duckdb.connect()
con.execute(f"COPY (SELECT {select7} FROM read_csv('{src}', "
            f"header=false, columns={spec}, sample_size=-1)) "
            f"TO '{dst}' (FORMAT PARQUET)")
print(f"[OK] {nf} cols -> 7-col canon: {dst}")
