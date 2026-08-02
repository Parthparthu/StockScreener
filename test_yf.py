import yfinance as yf
import logging

yf.enable_debug_mode()

print("Testing single info:")
t = yf.Ticker("RELIANCE.NS")
try:
    print(t.info)
except Exception as e:
    print("Error:", e)

print("\nTesting single download:")
try:
    df = yf.download("RELIANCE.NS", period="1mo")
    print(df.head())
except Exception as e:
    print("Error:", e)
