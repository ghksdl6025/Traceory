from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

datas = collect_data_files("webview", includes=["js/*", "lib/Microsoft.Web.WebView2.WinForms.dll"])
binaries = collect_dynamic_libs("webview")
