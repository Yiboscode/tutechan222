package ltd.liyunzp.mall.preview;

import android.app.Activity;
import android.content.res.AssetManager;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.view.Gravity;
import android.view.WindowInsets;
import android.webkit.*;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.util.Collections;

/** A separate, offline review APK. No payment bridge, external navigation or remote resources. */
public final class MainActivity extends Activity {
    private static final String HOST = "appassets.androidplatform.net";
    private WebView shop;

    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        if (Build.VERSION.SDK_INT >= 35) {
            root.setOnApplyWindowInsetsListener((v, w) -> {
                android.graphics.Insets inset = w.getInsets(WindowInsets.Type.systemBars()
                        | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                v.setPadding(inset.left, inset.top, inset.right, inset.bottom);
                return WindowInsets.CONSUMED;
            });
        }
        TextView banner = new TextView(this);
        banner.setGravity(Gravity.CENTER);
        banner.setText("离线体验版   ·   模拟订单不扣款、不发货");
        banner.setTextSize(12);
        banner.setTextColor(Color.WHITE);
        banner.setBackgroundColor(0xff0c5446);
        int pad = Math.round(getResources().getDisplayMetrics().density * 5);
        banner.setPadding(pad,pad,pad,pad);
        root.addView(banner, new LinearLayout.LayoutParams(-1, -2));
        shop = new WebView(this);
        root.addView(shop, new LinearLayout.LayoutParams(-1, 0, 1));
        setContentView(root);
        WebSettings options = shop.getSettings();
        options.setAllowFileAccess(false);
        options.setAllowContentAccess(false);
        options.setGeolocationEnabled(false);
        options.setBlockNetworkLoads(true);
        options.setDomStorageEnabled(true);
        options.setJavaScriptEnabled(true);
        options.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        shop.setWebChromeClient(new WebChromeClient());
        shop.setWebViewClient(new LocalPages(getAssets()));
        if (saved == null || shop.restoreState(saved) == null)
            shop.loadUrl("https://" + HOST + "/");
    }

    @Override protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        shop.saveState(out);
    }
    @Override public void onBackPressed() {
        if (shop.canGoBack()) shop.goBack();
        else super.onBackPressed();
    }
    @Override protected void onPause() { shop.onPause(); super.onPause(); }
    @Override protected void onResume() { super.onResume(); shop.onResume(); }
    @Override protected void onDestroy() { shop.destroy(); super.onDestroy(); }

    private static final class LocalPages extends WebViewClient {
        private final AssetManager assets;
        LocalPages(AssetManager assets) { this.assets = assets; }
        private static boolean local(Uri uri) {
            return "https".equals(uri.getScheme()) && HOST.equals(uri.getAuthority());
        }
        @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest req) {
            return !local(req.getUrl());
        }
        private static WebResourceResponse missing() {
            return new WebResourceResponse("text/plain", "UTF-8", 404, "Not Found",
                    Collections.emptyMap(), new ByteArrayInputStream(new byte[0]));
        }
        private static String type(String path) {
            if (path.endsWith(".js")) return "application/javascript";
            if (path.endsWith(".css")) return "text/css";
            if (path.endsWith(".svg")) return "image/svg+xml";
            if (path.endsWith(".ttf")) return "font/ttf";
            if (path.endsWith(".json")) return "application/json";
            if (path.endsWith(".html")) return "text/html";
            return MimeTypeMap.getSingleton().getMimeTypeFromExtension(path.substring(path.lastIndexOf('.')+1));
        }
        @Override public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest req) {
            Uri uri = req.getUrl();
            String path = uri.getPath();
            if (!local(uri) || !"GET".equals(req.getMethod()) || path == null ||
                    !path.startsWith("/") || path.contains("..") || path.contains("\\")) return missing();
            if (path.equals("/") || (req.isForMainFrame() && path.startsWith("/pages/") && !path.contains(".")))
                path = "/index.html";
            String mime = type(path);
            if (mime == null) return missing();
            try {
                return new WebResourceResponse(mime, null, assets.open("site" + path, AssetManager.ACCESS_STREAMING));
            } catch (IOException failure) {
                return missing();
            }
        }
    }
}
