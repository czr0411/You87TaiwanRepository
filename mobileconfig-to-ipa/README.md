# Mobileconfig to IPA

每個 `com.apple.webClip.managed` 會產生一個獨立的 iPhone App（ARM64、iOS 15 以上）。SwiftUI 透過 WKWebView 開啟原始網址。程式只讀取設定檔，忽略其他 payload，不會安裝或封裝描述檔。

## GitHub Actions

1. 工作流程合併到預設分支後，在 Actions 選取 **Mobileconfig to IPA**，按 **Run workflow**。
2. 使用預設範例，或選擇已放入檔案的分支，填入相對於倉庫根目錄的 .mobileconfig 路徑。只使用可公開的測試資料。描述檔可能含有密碼或憑證，私人資料請在本機處理。
3. 填寫反向網域格式的 bundle ID，例如 `tw.example.portal`。若有多個 Web Clip，依檔案順序加上 `.clip1`、`.clip2` 等後綴。
4. 完成後下載 **unsigned-arm64** artifact 並解壓縮。IPA 包含網址、名稱及圖示。實機安裝前須自行使用有效的 Apple 簽章和 provisioning profile。

## 本機執行

在 macOS 安裝完整 Xcode 並選為開發工具，準備 Python 3.10+ 和 Homebrew OpenSSL 3。在此目錄執行

```sh
export PATH="$(brew --prefix openssl@3)/bin:$PATH"
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest -v
python convert.py example.mobileconfig --bundle-id tw.example.portal
```

輸出到 dist/，同名檔案會覆寫。可用 --output 指定其他目錄。Xcode 的 swiftc 使用 iPhoneOS SDK 編譯，lipo 驗證 ARM64。Linux 可執行解析和封裝測試，會跳過 Xcode 測試。

## 格式及限制

- 支援 16 MiB 以內的 XML、binary plist 及內嵌內容的 DER CMS SignedData。OpenSSL 驗證內容簽章，不驗證簽署者信任鏈。請只使用可信來源。不支援加密描述檔。
- Label 為顯示名稱。URL 限無帳密的 HTTP(S)。HTTP 會放寬該 App 的 WebKit 傳輸安全限制，建議使用 HTTPS。
- Icon 接受 PNG 或 JPEG 資料，長寬各不超過 4096 像素，縮放為 120 和 180 像素。缺少圖示時使用系統預設外觀。
- FullScreen 為 true 時隱藏狀態列及導覽按鈕，保留滑動手勢。預設顯示上一頁、重新載入、下一頁。網站仍需網路連線。

依倉庫根目錄的 [Apache License 2.0](../LICENSE) 授權。
