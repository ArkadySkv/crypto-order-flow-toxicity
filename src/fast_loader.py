#   pd.read_parquet(path)
#   from fast_loader import load
import pyarrow.parquet as pq

def load(path, columns=None):
    return pq.read_table(path, columns=columns, memory_map=True).to_pandas()

def columns_of(path):
    return pq.ParquetFile(path).schema_arrow.names
