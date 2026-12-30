package com.vyperia.ytdlp;

import android.app.Activity;
import android.content.*;
import android.content.pm.*;
import android.net.Uri;
import android.provider.Settings;
import java.util.*;
import java.io.*;
import java.lang.Process;
import org.json.*;

final class AppUpdate {
    private final Activity host;
    private final SharedPreferences prefs;
    volatile JSONObject status=MediaJob.state("idle");
    private volatile Process process;
    private volatile boolean cancelled;
    private boolean running;
    private JSONObject candidate;

    AppUpdate(Activity host,SharedPreferences prefs) {
        this.host=host;
        this.prefs=prefs;
    }

    synchronized void stop(){
        cancelled=true;
        Process p=process;
        if(p!=null)p.destroyForcibly();
    }

    synchronized void action(String name) {
        if(name.equals("updateCancel")){stop();return;}
        if(running)return;
        String state=status.optString("state");
        if(name.equals("autoCheck") && (!state.equals("idle") ||
                System.currentTimeMillis()-prefs.getLong("lastCheck",0)<43200000))return;
        if(name.equals("updateInstall")){
            if(state.equals("ready")&&!MediaJob.running)host.runOnUiThread(this::install);
            return;
        }
        boolean download=name.equals("updateDownload");
        if(download && (!state.equals("available")||candidate==null))return;
        running=true;
        cancelled=false;
        status=MediaJob.state(download?"getting":"checking");
        new Thread(()->run(download),"Update").start();
    }

    private void run(boolean download){
        File dir=host.getCacheDir();
        JSONObject result=MediaJob.state("updateError");
        try {
            Engine engine=Engine.open(host);
            File py=new File(engine.root,"updates.py");
            try(InputStream in=host.getAssets().open("updates.py");OutputStream out=new FileOutputStream(py)){
                Engine.copy(in,out);
            }
            if(cancelled)return;
            List<String> cmd=new ArrayList<>(Arrays.asList(new File(engine.bin,"libpython.so").getPath(),
                    "-u",py.getPath(),"android",download?"download":"check"));
            if(download)cmd.add(candidate.getString("digest"));
            Process p=engine.process(cmd).directory(dir).start();
            process=p;
            if(cancelled){p.destroyForcibly();return;}
            try(BufferedReader in=new BufferedReader(new InputStreamReader(p.getInputStream()))){
                String line;
                while((line=in.readLine())!=null){
                    if(!line.startsWith("{"))continue;
                    JSONObject event=new JSONObject(line);
                    if("getting".equals(event.optString("state")))status=event;
                    else result=event;
                }
            }
            if(p.waitFor()!=0)throw new IOException();
            String state=result.getString("state");
            if(state.equals("available"))candidate=result;
            if(state.equals("current")||state.equals("available"))
                prefs.edit().putLong("lastCheck",System.currentTimeMillis()).apply();
            if(state.equals("ready"))verifyPackage();
        }catch(Exception e){
            result=MediaJob.state("updateError");
        }finally{
            synchronized(this){
                if(process!=null && process.isAlive())process.destroyForcibly();
                process=null;
                new File(dir,"Vyperia-Android-arm64.part").delete();
                if(cancelled)result=candidate!=null?candidate:MediaJob.state("idle");
                if(download&&!"ready".equals(result.optString("state")))UpdateProvider.file(host).delete();
                status=result;
                running=false;
            }
        }
    }

    private void verifyPackage() throws Exception {
        PackageManager pm=host.getPackageManager();
        PackageInfo old=pm.getPackageInfo(host.getPackageName(),PackageManager.GET_SIGNING_CERTIFICATES);
        PackageInfo next=pm.getPackageArchiveInfo(UpdateProvider.file(host).getPath(),PackageManager.GET_SIGNING_CERTIFICATES);
        if(next==null||!old.packageName.equals(next.packageName)||
                next.getLongVersionCode()<=old.getLongVersionCode()||
                !Arrays.equals(old.signingInfo.getApkContentsSigners(),next.signingInfo.getApkContentsSigners()))
            throw new SecurityException();
    }

    private void install(){
        try{
            if(!host.getPackageManager().canRequestPackageInstalls()){
                status=new JSONObject(status.toString()).put("permission",true);
                host.startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                        Uri.parse("package:"+host.getPackageName())));
                return;
            }
            host.startActivity(new Intent(Intent.ACTION_VIEW)
                    .setDataAndType(UpdateProvider.URI,"application/vnd.android.package-archive")
                    .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION));
        }catch(Exception e){status=MediaJob.state("updateError");}
    }
}
