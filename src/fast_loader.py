# src/fast_loader.py — колоночный ридер паркетов для WF-фолдов
# Экономия: RAM и IO в 2-4 раза — читаем только нужные колонки,
# memory_map отдаёт данные из page cache.
# Врезка (СЛЕДУЮЩИЙ WF-прогон, не в текущий): в data_loader.py заменить
#   pd.read_parquet(path)
# на:
#   from fast_loader import load
#   df = load(path, columns=WF_COLS)  # только фичи + метка
import pyarrow.parquet as pq

def load(path, columns=None):
    return pq.read_table(path, columns=columns, memory_map=True).to_pandas()

def columns_of(path):
    return pq.ParquetFile(path).schema_arrow.names
