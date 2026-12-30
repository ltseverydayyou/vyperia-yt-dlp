package com.vyperia.ytdlp;

import android.app.*;
import android.content.*;
import android.net.Uri;
import android.os.*;
import android.provider.MediaStore;
import android.provider.DocumentsContract;
import android.system.Os;
import java.io.*;
import java.lang.Process;
import org.json.*;

public class MediaJob extends Service {
    static volatile boolean running, cancelled;
    static volatile Process process;
    static volatile JSONObject event;
    private static final String CHANNEL="downloads";
    private boolean bg;
    private int count;
    private NotificationManager manager;

    static JSONObject state(String key) {
        try { return new JSONObject().put("state",key); }
        catch(JSONException e) { throw new IllegalStateException(e); }
    }

    static void cancel() {
        cancelled=true;
        Process p=process;
        if(p!=null && p.isAlive()){
            try { Os.kill(-Math.toIntExact(p.pid()),9); }
            catch(Throwable ignored) { p.destroyForcibly(); }
        }
    }

    public IBinder onBind(Intent intent) { return null; }

    private Notification notification() {
        PendingIntent open=PendingIntent.getActivity(this,0,new Intent(this,MainActivity.class),PendingIntent.FLAG_IMMUTABLE);
        PendingIntent stop=PendingIntent.getService(this,1,new Intent(this,MediaJob.class).setAction("stop"),PendingIntent.FLAG_IMMUTABLE);
        String stage=event.optString("state");
        int pct=event.optInt("percent",-1);
        String text=stage.equals("convert") ? (bg?"Преобразуване":"Converting") :
                stage.equals("download") ? (bg?"Сваляне":"Downloading") : (bg?"Подготовка":"Preparing");
        return new Notification.Builder(this,CHANNEL).setSmallIcon(android.R.drawable.stat_sys_download)
                .setContentTitle("Vyperia yt-dlp").setContentIntent(open).setOngoing(true)
                .setContentText(text+(pct>=0?" "+pct+"%":"")).setProgress(100,Math.max(pct,0),pct<0)
                .addAction(0,bg?"Отказ":"Cancel",stop).build();
    }

    @Override public int onStartCommand(Intent intent,int flags,int id) {
        if(intent==null || "stop".equals(intent.getAction())){
            cancel();
            if(!running)stopSelf();
            return START_NOT_STICKY;
        }
        manager=getSystemService(NotificationManager.class);
        bg=getSharedPreferences("settings",0).getInt("bg",java.util.Locale.getDefault().getLanguage().equals("bg")?1:0)==1;
        manager.createNotificationChannel(new NotificationChannel(CHANNEL,bg?"Сваляния":"Downloads",NotificationManager.IMPORTANCE_LOW));
        startForeground(23,notification());
        new Thread(()->job(intent,id),"Vyperia").start();
        return START_NOT_STICKY;
    }

    private void job(Intent intent,int id) {
        File dir=new File(getCacheDir(),"download");
        count=0;
        try {
            delete(dir);
            if(!dir.mkdir())throw new IOException();
            JSONObject cfg=new JSONObject(intent.getStringExtra("job"));
            if(intent.getData()!=null){
                File file=new File(dir,"input.txt");
                try(InputStream in=getContentResolver().openInputStream(intent.getData());
                    OutputStream out=new FileOutputStream(file)){
                    byte[] buf=new byte[8192];
                    int n,total=0;
                    while(in!=null && (n=in.read(buf))!=-1) {
                        if((total+=n)>2097152)break;
                        out.write(buf,0,n);
                    }
                    if(total>2097152)throw new IOException();
                }
                cfg.put("cookies",file.getPath());
            }
            Engine engine=Engine.open(this);
            if(cancelled)return;
            Process p=engine.worker(this,dir).start();
            process=p;
            if(cancelled){cancel();return;}
            boolean finished=false;
            try(BufferedReader in=new BufferedReader(new InputStreamReader(p.getInputStream()));
                PrintWriter out=new PrintWriter(p.getOutputStream(),true)){
                out.println(cfg.toString());
                String line;
                while((line=in.readLine())!=null && !cancelled){
                    if(!line.startsWith("{")) continue;
                    JSONObject msg=new JSONObject(line);
                    String stage=msg.getString("state");
                    if(stage.equals("file")){
                        File src=new File(msg.getString("path"));
                        String name=msg.getString("name");
                        if(!src.getCanonicalFile().getParentFile().equals(dir.getCanonicalFile()) ||
                                !new File(name).getName().equals(name))throw new IOException();
                        publish(src,name,intent.getParcelableExtra("folder"));
                        count++;
                        out.println("ok");
                    } else {
                        event=msg;
                        if(stage.equals("download") || stage.equals("convert") || stage.equals("prepare")){
                            manager.notify(23,notification());
                        } else finished=true;
                    }
                }
            }
            if(!cancelled && (p.waitFor()!=0 || !finished)) event=state("failed");
        } catch(Exception e) {
            android.util.Log.e("Vyperia","Download job: "+e.getClass().getSimpleName());
            event=state(e instanceof IOException?"storage":"failed");
        } finally {
            if(process!=null && process.isAlive())process.destroyForcibly();
            process=null;
            delete(dir);
            if(cancelled)event=state("cancel");
            try { event=new JSONObject(event.toString()).put("saved",count); } catch(JSONException ignored){}
            stopForeground(STOP_FOREGROUND_REMOVE);
            stopSelf(id);
            running=false;
        }
    }

    private void publish(File src,String name,Uri tree)throws IOException {
        String ext=name.substring(name.lastIndexOf('.')+1);
        String mime=android.webkit.MimeTypeMap.getSingleton().getMimeTypeFromExtension(ext);
        if("mkv".equals(ext))mime="video/x-matroska";
        if("opus".equals(ext))mime="audio/ogg";
        if("ogg".equals(ext))mime="audio/ogg";
        if("m4a".equals(ext))mime="audio/mp4";
        ContentValues values=new ContentValues();
        values.put(MediaStore.Downloads.DISPLAY_NAME,name);
        values.put(MediaStore.Downloads.MIME_TYPE,mime!=null?mime:"audio/"+ext);
        values.put(MediaStore.Downloads.RELATIVE_PATH,Environment.DIRECTORY_DOWNLOADS+"/Vyperia/");
        values.put(MediaStore.Downloads.IS_PENDING,1);
        ContentResolver cr=getContentResolver();
        Uri uri;
        if(tree!=null){
            Uri dir=DocumentsContract.buildDocumentUriUsingTree(tree,DocumentsContract.getTreeDocumentId(tree));
            uri=DocumentsContract.createDocument(cr,dir,mime!=null?mime:"audio/"+ext,name);
        }else uri=cr.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI,values);
        if(uri==null)throw new IOException();
        try {
            try(InputStream in=new FileInputStream(src);OutputStream out=cr.openOutputStream(uri)){
                if(out==null)throw new IOException();
                byte[] buf=new byte[131072];int n;
                while((n=in.read(buf))!=-1){
                    if(cancelled)throw new IOException();
                    out.write(buf,0,n);
                }
            }
            values.clear();
            values.put(MediaStore.Downloads.IS_PENDING,0);
            if(tree==null && cr.update(uri,values,null,null)!=1)throw new IOException();
        }catch(Exception e){
            if(tree==null)cr.delete(uri,null,null);else DocumentsContract.deleteDocument(cr,uri);
            throw new IOException(e);
        }
    }
    private static void delete(File f){
        File[] entries=f.listFiles();
        if(entries!=null)for(File file:entries)delete(file);
        f.delete();
    }
}
