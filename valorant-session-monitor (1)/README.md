VALORANT Session Monitor

Setup on Windows 11:

1. Install Python 3.11 or newer.
2. Install Tesseract OCR (the UB Mannheim build) to its default folder.
3. Run: py -m pip install -r requirements.txt
4. Run: py main.py

Build an exe: run build.bat. Tesseract must still be installed on the target PC.
Tests: py -m unittest discover -s tests

Notes:
Before the limit only process polling runs, plus one launch screenshot check.
After the limit the app captures adaptively, reads the HUD, predicts the finish and closes the game window
gracefully only after two confident lobby or queue readings and a full countdown.
If frames come back black, set VALORANT Display Mode to Windowed Fullscreen.
OCR regions are in tracker/ocr.py and are tuned for 1920x1080 and scale to other sizes.
Interval settings (iv_normal, iv_near, iv_final, iv_verify) live in the settings table.
