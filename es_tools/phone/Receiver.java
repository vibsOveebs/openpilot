package io.es3x.clips;

import android.app.*;
import android.os.Bundle;
import android.content.Intent;
import android.content.res.Configuration;
import android.graphics.*;
import android.security.keystore.*;
import android.view.*;
import android.widget.*;
import java.io.*;
import java.net.*;
import java.nio.file.Files;
import java.security.*;
import java.util.*;
import java.util.concurrent.*;
import javax.net.ssl.*;

public final class Receiver extends Activity {
  private LinearLayout panel, library;
  private TextView status, code;
  private Button receive, accept, stop;
  private volatile Session current;
  private File export;
  private static final String KEY = "ESClips";
  private static final long GIB = 1024L * 1024 * 1024;

  private int dp(int v) { return (int)(v * getResources().getDisplayMetrics().density); }

  private TextView text(String msg, int size) {
    TextView t = new TextView(this);
    t.setText(msg);
    t.setTextSize(size);
    t.setTextColor(Color.rgb(16, 43, 53));
    t.setPadding(0, dp(8), 0, dp(8));
    panel.addView(t);
    return t;
  }

  private Button button(LinearLayout target, String label, View.OnClickListener action) {
    Button b = new Button(this);
    b.setText(label);
    b.setAllCaps(false);
    b.setTextSize(17);
    b.setOnClickListener(action);
    target.addView(b, -1, -2);
    return b;
  }

  @Override public void onCreate(Bundle state) {
    super.onCreate(state);
    getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
    if (state != null && state.containsKey("export")) export = new File(getNoBackupFilesDir(), state.getString("export"));
    ScrollView scroll = new ScrollView(this);
    panel = new LinearLayout(this);
    panel.setOrientation(LinearLayout.VERTICAL);
    panel.setPadding(dp(24), dp(54), dp(24), dp(50));
    panel.setBackgroundColor(Color.rgb(245, 249, 248));
    scroll.addView(panel);
    setContentView(scroll);
    text("ES Clips", 34).setTypeface(Typeface.DEFAULT_BOLD);
    text("Park and wait for Android Auto to disconnect. Turn on your hotspot and connect the 3X to it. Choose one clip on the 3X.", 17);
    status = text("Ready · No connection", 18);
    code = text("", 23);
    code.setTypeface(Typeface.MONOSPACE, Typeface.BOLD);
    receive = button(panel, "Receive one clip", v -> start());
    accept = button(panel, "Codes match · Accept", v -> {
      Session s = current;
      if (s != null) { accept.setVisibility(View.GONE); s.approved.countDown(); }
    });
    stop = button(panel, "Cancel", v -> cancel());
    stop.setVisibility(View.GONE);
    accept.setVisibility(View.GONE);
    text("Private clips", 23).setTypeface(Typeface.DEFAULT_BOLD);
    text("Only saved copies leave the app. Choose a local folder when exporting. Uninstalling removes private clips.", 15);
    library = new LinearLayout(this);
    library.setOrientation(LinearLayout.VERTICAL);
    panel.addView(library);
    refresh();
  }

  private void refresh() {
    library.removeAllViews();
    File[] clips = getNoBackupFilesDir().listFiles((d,n) -> n.endsWith(".mp4"));
    if (clips == null) return;
    Arrays.sort(clips, Collections.reverseOrder());
    for (File f : clips) {
      TextView title = new TextView(this);
      title.setText(f.getName());
      title.setTextSize(16);
      title.setPadding(0, dp(18), 0, dp(6));
      library.addView(title);
      button(library, "Save a copy…", v -> {
        export = f;
        startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
          .setType("video/mp4").putExtra(Intent.EXTRA_TITLE, f.getName()), 1);
      });
      button(library, "Delete private clip", v -> new AlertDialog.Builder(this).setMessage("Delete " + f.getName() + "?")
        .setNegativeButton("Keep", null).setPositiveButton("Delete", (dlg, which) -> { f.delete(); refresh(); }).show());
    }
  }

  @Override protected void onSaveInstanceState(Bundle out) {
    if (export != null) out.putString("export", export.getName());
    super.onSaveInstanceState(out);
  }

  @Override protected void onActivityResult(int request, int result, Intent intent) {
    super.onActivityResult(request, result, intent);
    File source = export;
    if (request != 1 || result != RESULT_OK || source == null || intent == null || intent.getData() == null) return;
    new Thread(() -> {
      try (OutputStream out = getContentResolver().openOutputStream(intent.getData())) {
        if (out == null) throw new IOException();
        Files.copy(source.toPath(), out);
      } catch (IOException | SecurityException e) {
        runOnUiThread(() -> status.setText("Could not export. Private clip retained."));
        return;
      }
      runOnUiThread(() -> status.setText("Copy saved"));
    }).start();
  }

  private boolean carMode() {
    return ((UiModeManager)getSystemService(UI_MODE_SERVICE)).getCurrentModeType() == Configuration.UI_MODE_TYPE_CAR;
  }

  private void start() {
    if (current != null) return;
    if (carMode()) { status.setText("Disconnect Android Auto first"); return; }
    Session s = new Session();
    current = s;
    status.setText("Tap Connect on the 3X within 90 seconds.");
    receive.setVisibility(View.GONE);
    library.setVisibility(View.GONE);
    stop.setVisibility(View.VISIBLE);
    panel.setKeepScreenOn(true);
    panel.postDelayed(() -> { if (current == s) cancel(); }, 180000);
    new Thread(s).start();
  }

  private void cancel() {
    Session s = current;
    if (s != null) {
      s.cancelled = true;
      s.approved.countDown();
      new Thread(s::close).start();
      status.setText("Stopping…");
    }
  }

  @Override protected void onPause() { cancel(); super.onPause(); }

  private final class Session implements Runnable {
    volatile ServerSocket server;
    volatile SSLSocket peer;
    volatile boolean cancelled;
    final CountDownLatch approved = new CountDownLatch(1);

    void close() {
      try { if (server != null) server.close(); } catch (IOException ignored) {}
      try { if (peer != null) peer.close(); } catch (IOException ignored) {}
    }

    void check() throws IOException {
      if (cancelled || current != this || carMode()) throw new IOException();
    }

    void listen() throws Exception {
      KeyStore store = KeyStore.getInstance("AndroidKeyStore");
      store.load(null);
      if (!store.containsAlias(KEY)) {
        KeyPairGenerator gen = KeyPairGenerator.getInstance("EC", "AndroidKeyStore");
        gen.initialize(new KeyGenParameterSpec.Builder(KEY, KeyProperties.PURPOSE_SIGN | KeyProperties.PURPOSE_VERIFY)
          .setDigests(KeyProperties.DIGEST_SHA256).setKeySize(256).build());
        gen.generateKeyPair();
      }
      KeyManagerFactory km = KeyManagerFactory.getInstance(KeyManagerFactory.getDefaultAlgorithm());
      km.init(store, null);
      SSLContext tls = SSLContext.getInstance("TLS");
      tls.init(km.getKeyManagers(), null, null);
      check();
      server = tls.getServerSocketFactory().createServerSocket(42183, 1);
      server.setSoTimeout(90000);
      check();
      peer = (SSLSocket)server.accept();
      server.close();
      if (!peer.getInetAddress().isSiteLocalAddress()) throw new IOException();
      peer.setEnabledProtocols(new String[]{"TLSv1.3"});
      peer.setSoTimeout(45000);
      peer.startHandshake();
      OutputStream out = peer.getOutputStream();
      byte[] nonce = new byte[32];
      new SecureRandom().nextBytes(nonce);
      MessageDigest sha = MessageDigest.getInstance("SHA-256");
      sha.update(peer.getSession().getLocalCertificates()[0].getEncoded());
      byte[] fingerprint = sha.digest(nonce);
      StringBuilder shown = new StringBuilder();
      for (int i = 0; i < 8; ++i) {
        if (i > 0 && i%2 == 0) shown.append(' ');
        shown.append(String.format(Locale.US, "%02X", fingerprint[i]));
      }
      out.write(nonce);
      out.flush();
      check();
      runOnUiThread(() -> {
        if (current != this || cancelled) return;
        status.setText("Only accept if both screens show this code.");
        code.setText(shown);
        accept.setVisibility(View.VISIBLE);
      });
      if (!approved.await(60, TimeUnit.SECONDS)) throw new IOException();
      check();
      File dir = getNoBackupFilesDir();
      long used = 0;
      File[] files = dir.listFiles();
      if (files == null) throw new IOException();
      for (File f : files) used += f.length();
      if (used > 4*GIB - 192*1024*1024 || dir.getUsableSpace() < 5*GIB + 192*1024*1024) throw new IOException();
      out.write('Y');
      out.flush();
      DataInputStream in = new DataInputStream(peer.getInputStream());
      int view = in.readUnsignedByte();
      if (view > 2) throw new IOException();
      String camera = new String[]{"Road", "Wide", "Cabin"}[view];
      String stamp = new java.text.SimpleDateFormat("yyyyMMdd-HHmmss-SSS", Locale.US).format(new Date());
      File dest = new File(dir, stamp + "-" + camera + ".mp4");
      File temp = new File(dir, "incoming.part");
      byte[] block = new byte[65536];
      int total = 0;
      try {
        try (OutputStream sink = new BufferedOutputStream(new FileOutputStream(temp))) {
          while (true) {
            check();
            int count = in.readInt();
            if (count == 0) break;
            if (count < 0 || count > block.length || total + count > 192*1024*1024) throw new IOException();
            in.readFully(block, 0, count);
            if (total == 0 && (count < 8 || new DataInputStream(new ByteArrayInputStream(block,4,4)).readInt() != 0x66747970))
              throw new IOException();
            sink.write(block, 0, count);
            sha.update(block, 0, count);
            total += count;
          }
        }
        byte[] hash = new byte[32];
        in.readFully(hash);
        check();
        if (total == 0 || !MessageDigest.isEqual(hash, sha.digest()) || dest.exists() || !temp.renameTo(dest)) throw new IOException();
      } finally { temp.delete(); }
      out.write('K');
      out.flush();
    }

    public void run() {
      boolean saved = false;
      try { listen(); saved = true; } catch (Exception ignored) {} finally { close(); }
      final String message = saved ? "Saved privately. You can turn off the hotspot." :
        cancelled ? "Cancelled" : "Stopped. Check hotspot, codes and available space.";
      runOnUiThread(() -> {
        current = null;
        panel.setKeepScreenOn(false);
        code.setText("");
        status.setText(message);
        accept.setVisibility(View.GONE);
        stop.setVisibility(View.GONE);
        receive.setVisibility(View.VISIBLE);
        library.setVisibility(View.VISIBLE);
        refresh();
      });
    }
  }
}
