py -m pip install -r requirements.txt pyinstaller
py -m PyInstaller --onefile --noconsole --name ValorantSessionMonitor --hidden-import pystray._win32 main.py
