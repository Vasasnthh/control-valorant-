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

Data is stored in the ValorantSessionMonitor folder under LOCALAPPDATA.

The timer starts from the VALORANT game process creation time, not Riot Client. The dashboard's Last capture and OCR status rows show whether screen analysis is actually running.

After the configured playtime limit, the controller immediately schedules a capture. Before the limit, it performs launch verification and then leaves recurring capture and OCR disabled.

After the limit, screenshots are captured adaptively. The application verifies the lobby or queue twice, waits for the configured countdown, and performs one additional fresh screenshot check immediately before requesting a graceful window close.

If screenshots are black or unavailable, set VALORANT Display Mode to Windowed Fullscreen. OCR regions are defined in tracker/ocr.py and use normalized window coordinates.

The prediction engine is a lightweight estimate, not a guarantee. Its match rules and round-duration assumptions should be checked against the selected game mode. Competitive overtime requires a two-round lead; a tied overtime score is never considered a completed match.
