package com.vyperia.ytdlp;
import android.content.Context;
import java.io.*;
import java.util.*;
import java.util.zip.*;
import android.net.Uri;
import java.util.regex.*;

public final class Engine {
 final File bin,root,python,ffmpeg,ytdlp;
 static synchronized Engine open(Context c) throws IOException { return new Engine(c); }
 private Engine(Context c)throws IOException{
  bin=new File(c.getApplicationInfo().nativeLibraryDir);root=new File(c.getNoBackupFilesDir(),"engine-20261212-r2");python=new File(root,"python");ffmpeg=new File(root,"ffmpeg");ytdlp=new File(root,"yt-dlp");
  if(!root.mkdirs()&&!root.isDirectory())throw new IOException("Storage unavailable");
  unpack(new File(bin,"libpython.zip.so"),python,c.getAssets().open("python.links"));unpack(new File(bin,"libffmpeg.zip.so"),ffmpeg,c.getAssets().open("ffmpeg.links"));
  if(!ytdlp.isFile()){File temp=new File(root,"yt.tmp");try(InputStream in=c.getAssets().open("yt-dlp");OutputStream out=new FileOutputStream(temp)){copy(in,out);}if(!temp.renameTo(ytdlp))throw new IOException("Engine initialization failed");}
 }
 static void copy(InputStream i,OutputStream o)throws IOException{byte[] b=new byte[65536];int n;while((n=i.read(b))!=-1)o.write(b,0,n);}
 static void unpack(File z,File dest,InputStream links)throws IOException{
  File marker=new File(dest,".ready");if(marker.isFile()){links.close();return;}
  if(!dest.mkdirs()&&!dest.isDirectory())throw new IOException("Package storage unavailable");
  String prefix=dest.getCanonicalPath()+File.separator;
  try(ZipInputStream in=new ZipInputStream(new BufferedInputStream(new FileInputStream(z)))){ZipEntry e;while((e=in.getNextEntry())!=null){File f=new File(dest,e.getName());if(!f.getCanonicalPath().startsWith(prefix))throw new IOException("Bad package path");if(e.isDirectory()){f.mkdirs();}else{f.getParentFile().mkdirs();try(OutputStream out=new FileOutputStream(f)){copy(in,out);}}}}
  try(BufferedReader br=new BufferedReader(new InputStreamReader(links))){String s;while((s=br.readLine())!=null){if(s.isEmpty())continue;String[] x=s.split("\t",2);if(x.length!=2||x[1].startsWith("/"))throw new IOException("Invalid package link");File f=new File(dest,x[0]);File target=new File(f.getParentFile(),x[1]);if(!f.getCanonicalPath().startsWith(prefix)||!target.getCanonicalPath().startsWith(prefix))throw new IOException("Invalid package link path");if(!f.delete())throw new IOException("Could not replace package link");try{android.system.Os.symlink(x[1],f.getAbsolutePath());}catch(android.system.ErrnoException e){throw new IOException(e);}}}
  if(!marker.createNewFile()&&!marker.isFile())throw new IOException("Could not initialize");
 }
 ProcessBuilder process(List<String> args){ProcessBuilder b=new ProcessBuilder(args).redirectErrorStream(true);Map<String,String> env=b.environment();env.put("LD_LIBRARY_PATH",new File(python,"usr/lib")+":"+new File(ffmpeg,"usr/lib"));env.put("PYTHONHOME",new File(python,"usr").getAbsolutePath());env.put("SSL_CERT_FILE",new File(python,"usr/etc/tls/cert.pem").getAbsolutePath());env.put("HOME",root.getAbsolutePath());env.put("TMPDIR",root.getAbsolutePath());env.put("PATH","/system/bin:"+bin.getAbsolutePath());return b;}

 ProcessBuilder worker(Context c,File cwd)throws Exception{
  File tools=new File(root,"bin");tools.mkdirs();
  for(String name:new String[]{"ffmpeg","ffprobe","qjs"}){
   File link=new File(tools,name);
   link.delete();
   android.system.Os.symlink(new File(bin,"lib"+name+".so").getPath(),link.getPath());
  }
  File script=new File(root,"worker.py");
  try(InputStream in=c.getAssets().open("worker.py");OutputStream out=new FileOutputStream(script)){copy(in,out);}
  ProcessBuilder b=process(Arrays.asList(new File(bin,"libpython.so").getPath(),"-u",script.getPath()));
  b.environment().put("VYP_ENGINE",ytdlp.getPath());
  b.environment().put("VYP_TOOLS",tools.getPath());
  b.environment().put("PYTHONUTF8","1");
  b.directory(cwd);
  return b;
 }
}
