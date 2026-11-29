# MT5 History Exporter

A Windows desktop utility for exporting historical market data from a running MetaTrader 5 terminal to CSV.

## Features

- Loads available symbols from the connected MetaTrader 5 terminal.
- Editable symbol search with suggestions matching the beginning or any part of a symbol name, including broker prefixes and suffixes.
- Date selection through a built-in calendar or direct entry in `DD.MM.YYYY`, `DD-MM-YYYY`, `DD/MM/YYYY`, or `YYYY-MM-DD` format.
- Exports tick data, OHLC bars, open prices, or close prices.
- Supports MT5 timeframes from M1 through MN1.
- Selects an output directory and optional CSV filename.
- Writes UTF-8 with BOM and reports timestamps returned by the terminal in UTC.
- Shows progress for long exports and supports safe cancellation between MT5 requests.
- Writes to a temporary file and publishes the CSV only after a successful export.
- Processes history in chunks to avoid loading the entire export into memory.

## Download

Download the latest **MT5_History_Exporter.exe** from the [GitHub Releases](https://github.com/DSL-21/MT5-History-Exporter/releases) page.

The EXE is built for **64-bit Windows** and bundles the Python interpreter and Python dependencies. A separate Python installation is not required.

## Requirements

- Windows 10 or Windows 11, 64-bit.
- MetaTrader 5 desktop terminal installed, running, and logged in to the intended trading account.
- A broker connection and the historical data made available by that terminal.

The MetaTrader 5 terminal itself is not bundled with this application. This tool reads data exposed by the user's local terminal; it does not connect directly to a broker independently.

## Run

1. Download `MT5_History_Exporter.exe` from the latest release.
2. Save it to a regular folder and run it.
3. Wait for the application to connect to MetaTrader 5 and load the available symbols.
4. Select the symbol, UTC date range, data type and timeframe.
5. Choose the output folder and click **Export data**.

If the first connection fails, make sure MetaTrader 5 is open and logged in, then use **Refresh symbols**.

## Build from source

Python 3.12 (64-bit) is used by the automated Windows build. Python 3.12 is recommended for local development because the MetaTrader5 package is distributed as a Windows-specific binary extension.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python mt5_history_exporter.py
```

To create a standalone executable locally:

```powershell
python -m pip install pyinstaller
pyinstaller --clean --noconfirm MT5_History_Exporter.spec
```

The executable will be written to `dist/MT5_History_Exporter.exe`.

## Important notes

- Data comes from the history available in the selected MT5 terminal and broker.
- For bars, available history may be affected by **Tools → Options → Charts → Max. bars in chart**.
- Empty 31-day chunks in bar exports and days without ticks are reported as possible history gaps. They are hints, not proof: normal market closures, weekends, and instrument-specific sessions must be considered.
- The exporter does not claim to perform a complete market-history gap audit.
- The application does not request, store, or transmit your MT5 account password. Login is handled by the MetaTrader 5 terminal.

## License

This project is distributed under the MIT License. See [LICENSE](LICENSE).
