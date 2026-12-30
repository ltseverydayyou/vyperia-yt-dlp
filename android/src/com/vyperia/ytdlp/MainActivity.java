package com.vyperia.ytdlp;

import android.app.*;
import android.content.*;
import android.net.Uri;
import android.os.*;
import android.view.*;
import android.webkit.*;
import org.json.*;
import java.util.Locale;
import java.io.*;

public class MainActivity extends Activity {
    private WebView ui;
    private AppUpdate update;
    private SharedPreferences prefs;
    private volatile Uri cookies, destination;
    private volatile String shared;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        prefs = getSharedPreferences("settings", 0);
        update=new AppUpdate(this,prefs);
        String saved=prefs.getString("folder",null);
        if(saved!=null) {
            for(UriPermission permission:getContentResolver().getPersistedUriPermissions()) {
                if(permission.isWritePermission() && saved.equals(permission.getUri().toString()))
                    destination=permission.getUri();
            }
        }
        ui = new WebView(this);
        ui.setBackgroundColor(0xff101012);
        android.widget.FrameLayout container = new android.widget.FrameLayout(this);
        container.setBackgroundColor(0xff101012);
        container.addView(ui);
        container.setOnApplyWindowInsetsListener((v, insets) -> {
            v.setPadding(insets.getSystemWindowInsetLeft(), insets.getSystemWindowInsetTop(),
                    insets.getSystemWindowInsetRight(), insets.getSystemWindowInsetBottom());
            return insets;
        });
        setContentView(container);
        WebSettings settings = ui.getSettings();
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setBlockNetworkLoads(true);
        settings.setJavaScriptEnabled(true);
        ui.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView w, WebResourceRequest r) { return true; }
        });
        ui.addJavascriptInterface(new Bridge(), "Vyperia");
        if(state==null && (getIntent().getFlags() & Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY)==0) accept(getIntent());
        try (InputStream in = getAssets().open("index.html")) {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            Engine.copy(in, out);
            ui.loadDataWithBaseURL("https://vyperia.invalid/", out.toString("UTF-8"), "text/html", "utf-8", null);
        } catch (IOException e) { finish(); }
    }

    private void accept(Intent i) {
        String link = Intent.ACTION_SEND.equals(i.getAction()) ? i.getStringExtra(Intent.EXTRA_TEXT) :
                Intent.ACTION_VIEW.equals(i.getAction()) ? i.getDataString() : null;
        if (link != null) shared = link.substring(0, Math.min(8192,link.length()));
    }

    @Override protected void onNewIntent(Intent i) { super.onNewIntent(i); accept(i); }
    @Override protected void onDestroy() {
        update.stop();
        ui.removeJavascriptInterface("Vyperia");
        ui.destroy();
        super.onDestroy();
    }
    private void saveFolder(Uri uri) {
        Uri old=destination;
        int flags=Intent.FLAG_GRANT_READ_URI_PERMISSION|Intent.FLAG_GRANT_WRITE_URI_PERMISSION;
        destination=uri;
        prefs.edit().remove("folder").apply();
        if(old!=null && !old.equals(uri)) {
            try { getContentResolver().releasePersistableUriPermission(old,flags); }
            catch(SecurityException ignored) {}
        }
        if(uri!=null) {
            try {
                getContentResolver().takePersistableUriPermission(uri,flags);
                prefs.edit().putString("folder",uri.toString()).apply();
            } catch(SecurityException ignored) {}
        }
    }

    @Override protected void onActivityResult(int request,int result,Intent i) {
        super.onActivityResult(request,result,i);
        if (request==13 && result==RESULT_OK && i!=null && i.getData()!=null &&
                "content".equals(i.getData().getScheme())) saveFolder(i.getData());
        if (request==12 && result==RESULT_OK && i!=null && i.getData()!=null &&
                "content".equals(i.getData().getScheme())) cookies=i.getData();
    }

    private final class Bridge {
        @JavascriptInterface public String call(String raw) throws JSONException {
            JSONObject data = new JSONObject(raw), out = new JSONObject();
            switch (data.getString("action")) {
                case "init":
                    out.put("prefs",new JSONObject(prefs.getString("prefs","{}")));
                    out.put("bg", prefs.getInt("bg", "bg".equals(Locale.getDefault().getLanguage()) ? 1 : 0));
                    break;
                case "prefs":
                    JSONObject settings=new JSONObject();
                    for(String key:new String[]{"mode","audio","video","all"})
                        settings.put(key,data.get(key));
                    prefs.edit().putString("prefs",settings.toString()).apply();
                    break;
                case "autoCheck": case "checkUpdate": case "updateDownload":
                case "updateCancel": case "updateInstall":
                    update.action(data.getString("action"));
                    break;
                case "lang":
                    prefs.edit().putInt("bg",data.getInt("bg")).apply();
                    break;
                case "status":
                    Uri folder=destination;
                    out.put("busy", MediaJob.running).put("custom",folder!=null)
                            .put("folder",folder==null?"Downloads / Vyperia":android.provider.DocumentsContract.getTreeDocumentId(folder)).put("cookie", cookies!=null);
                    out.put("event",MediaJob.event).put("update",update.status);
                    if (shared!=null && !MediaJob.running) { out.put("url",shared); shared=null; }
                    break;
                case "paste":
                    ClipData clip = getSystemService(ClipboardManager.class).getPrimaryClip();
                    if(clip!=null && clip.getItemCount()>0) out.put("text",clip.getItemAt(0).getText());
                    break;
                case "choose":
                    if (destination!=null) saveFolder(null);
                    else runOnUiThread(() -> startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE)
                            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION|Intent.FLAG_GRANT_WRITE_URI_PERMISSION|Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION),13));
                    break;
                case "open":
                    runOnUiThread(() -> {
                        try { startActivity(new Intent(android.app.DownloadManager.ACTION_VIEW_DOWNLOADS)); }
                        catch (ActivityNotFoundException ignored) {}
                    });
                    break;
                case "cookies":
                    if (cookies!=null) cookies=null;
                    else runOnUiThread(() -> startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT)
                            .addCategory(Intent.CATEGORY_OPENABLE).setType("*/*"),12));
                    break;
                case "cancel":
                    MediaJob.cancel();
                    break;
                case "start":
                    if (!MediaJob.running) {
                        data.remove("cookies");
                        MediaJob.running=true;
                        MediaJob.cancelled=false;
                        MediaJob.event=MediaJob.state("prepare");
                        try {
                            startForegroundService(new Intent(MainActivity.this, MediaJob.class)
                                    .putExtra("job",data.toString()).putExtra("folder",destination).setData(cookies));
                        } catch(Exception e) {
                            MediaJob.event=MediaJob.state("failed");
                            MediaJob.running=false;
                        }
                    }
                    break;
            }
            return out.toString();
        }
    }
}
