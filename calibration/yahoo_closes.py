"""Yahoo closes for the shadow scripts, with the official scripts' fallback.

Some mornings Yahoo's chart has a row for the last session but no close (NaN).
The official scripts fill it from the Quote API (clean_hist); the shadow scripts
used to drop the row and silently compute on the session before (23 Dec 2026).
Stricter than clean_hist on one point: the quote is used only if it dates from
the empty row's own day, so an empty holiday row never becomes a fake session.
"""
import pandas as pd
import yfinance as yf


def fill_last(close, ticker, info=None):
    """Closes without NaN; an empty last close is first filled from the quote."""
    if len(close) and pd.isna(close.iloc[-1]):
        day = close.index[-1]
        try:
            q = info if info is not None else yf.Ticker(ticker).info
            price, ts = q.get('regularMarketPrice'), q.get('regularMarketTime')
            quote_day = pd.Timestamp(ts, unit='s', tz='UTC').tz_convert(day.tz).date() if ts else None
            if price is not None and quote_day == day.date():
                close = close.copy()
                close.iloc[-1] = float(price)
                print(f'  {ticker}: no close for {day.date()} in the chart, filled from the quote ({price})')
            else:
                print(f'  {ticker}: no close for {day.date()}, quote is from {quote_day}: row dropped')
        except Exception as e:
            print(f'  {ticker}: no close for {day.date()}, quote failed ({e}): row dropped')
    return close.dropna()


def history_closes(ticker, period):
    return fill_last(yf.Ticker(ticker).history(period=period)['Close'], ticker)
