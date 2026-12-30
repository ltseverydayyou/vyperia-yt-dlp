package com.vyperia.ytdlp;

import android.content.*;
import android.database.*;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;
import java.io.*;

public final class UpdateProvider extends ContentProvider {
    static final Uri URI=Uri.parse("content://com.vyperia.ytdlp.update/Vyperia.apk");
    static final String APK="Vyperia-Android-arm64.apk";
    static File file(Context context){return new File(context.getCacheDir(), APK);}
    public boolean onCreate(){return true;}
    public String getType(Uri uri){return "application/vnd.android.package-archive";}
    public ParcelFileDescriptor openFile(Uri uri,String mode)throws FileNotFoundException{
        if(!URI.equals(uri)||!"r".equals(mode))throw new FileNotFoundException();
        return ParcelFileDescriptor.open(file(getContext()),ParcelFileDescriptor.MODE_READ_ONLY);
    }
    public Cursor query(Uri uri,String[] fields,String filter,String[] args,String sort){
        if(!URI.equals(uri))return null;
        if(fields==null)fields=new String[]{OpenableColumns.DISPLAY_NAME,OpenableColumns.SIZE};
        MatrixCursor cursor=new MatrixCursor(fields);
        MatrixCursor.RowBuilder row=cursor.newRow();
        for(String key:fields) {
            if(OpenableColumns.SIZE.equals(key))row.add(file(getContext()).length());
            else row.add(OpenableColumns.DISPLAY_NAME.equals(key)?APK:null);
        }
        return cursor;
    }
    public int delete(Uri uri,String filter,String[] args){throw new UnsupportedOperationException();}
    public Uri insert(Uri uri,ContentValues v){throw new UnsupportedOperationException();}
    public int update(Uri uri,ContentValues v,String filter,String[] args){throw new UnsupportedOperationException();}
}
