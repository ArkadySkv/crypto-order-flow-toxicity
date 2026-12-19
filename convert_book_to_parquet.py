import pandas as pd
import os
import argparse

def convert_csv_to_parquet(symbol, month):
    # Formiruem puti
    csv_path = f'data/tmp_monthly/{symbol}-bookTicker-{month}.csv'
    parquet_path = f'data/raw/{symbol}_bookTicker_{month}.parquet'
    
    if not os.path.exists(csv_path):
        print(f"Oshibka: fayl {csv_path} ne nayden")
        return
    
    try:
        # Chitaem CSV
        print(f"Chtenie fayla {csv_path}")
        df = pd.read_csv(csv_path)
        
        # Sokhranyaem v Parquet
        print(f"Sokhranenie v {parquet_path}")
        df.to_parquet(parquet_path, compression='SNAPPY')
        
        print(f"Konvertatsiya {month} zavershena uspeshno")
        
    except Exception as e:
        print(f"Oshibka pri konvertatsii {month}: {str(e)}")

def main():
    parser = argparse.ArgumentParser(description="Konvertatsiya bookTicker CSV v Parquet")
    parser.add_argument('--symbol', required=True, help='Simvol (naprimer, DOGEUSDT)')
    parser.add_argument('--months', nargs='+', required=True, help='Spisok mesyatsev dlya konvertatsii')
    
    args = parser.parse_args()
    
    for month in args.months:
        convert_csv_to_parquet(args.symbol, month)

if __name__ == "__main__":
    main()
