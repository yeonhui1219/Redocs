## setting

```
winget install --id Python.Python.3.11 -e
py -3.11 -m venv venv
.\venv\Scripts\activate
python -m pip install -U pip
python -m pip install -U "mcp>=1.1.0"
python -m pip install -U "fastmcp"
```

## run

### claude desktop

```
C:\Users\SSAFY\AppData\Roaming\Claude\claude_desktop_config.json
```

### powershell

```
& "C:\Users\SSAFY\Documents\redocs\mcp\venv\Scripts\python.exe" -u "C:\Users\SSAFY\Documents\redocs\mcp\server_hwpx.py"
```