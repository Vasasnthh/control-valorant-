VALORANT Session Monitor

Setup on Windows 11:

1. Install Python 3.11 or newer.
2. Install Tesseract OCR (the UB Mannheim build) to its default folder.
3. Open PowerShell in this project folder.
4. Run: py -m pip install -r requirements.txt
5. Run: py main.py

Tests:

    py -m unittest discover -s tests

To build an executable, run build.bat. Tesseract must also be installed on the target PC.

Closing the dashboard minimizes it when the optional tray dependency is available. Use Quit monitor to stop the application.

Data is stored under LOCALAPPDATA\ValorantSessionMonitor.

DEBUG LOGGING

The app writes a rotating diagnostic log to:

    %LOCALAPPDATA%\ValorantSessionMonitor\logs\monitor.log

Use the Open debug log button on the Dashboard to view it. Five log files are retained, each up to approximately 3 MB.

The log records application startup, relevant VALORANT/Riot process detection, session timer transitions, screenshot window enumeration and capture results, per-region OCR text/confidence, state classification, prediction inputs/results, monitoring intervals, enforcement transitions, countdowns, and any Windows close request/result.

It also records read-only status snapshots for the Vanguard vgc service and vgk driver at application startup, when VALORANT starts/exits, periodically while VALORANT is open, when a VAN 128 screen is recognized, and immediately before any monitor-requested game-window close.

Diagnostics do not stop or modify Vanguard, inspect unrelated process command lines, or save screenshots. OCR text from the selected game HUD regions is written to the local log to help diagnose recognition failures. Review the log before sharing it publicly.

The timer starts from the VALORANT game process creation time, not Riot Client. The dashboard's Last capture and OCR status rows show whether screen analysis is actually running.

After the configured playtime limit, the controller immediately schedules a capture. Before the limit, it performs launch verification and then leaves recurring capture and OCR disabled.

After the limit, screenshots are captured adaptively. The application verifies the lobby or queue twice, waits for the configured countdown, and performs one additional fresh screenshot check immediately before requesting a graceful window close.

If screenshots are black or unavailable, set VALORANT Display Mode to Windowed Fullscreen. OCR regions are defined in tracker/ocr.py and use normalized window coordinates.

A visible Vanguard error screen is classified separately as VANGUARD_ERROR. It is logged for diagnostics and is not treated as a lobby or match state.

The prediction engine is a lightweight estimate, not a guarantee. Its match rules and round-duration assumptions should be checked against the selected game mode. Competitive overtime requires a two-round lead; a tied overtime score is never considered a completed match.
