package io.orderflow.qa;

import android.app.Activity;
import android.os.Bundle;
import android.graphics.Color;
import android.view.View;
import android.widget.*;
import android.text.InputType;
import org.json.*;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.util.UUID;
import java.util.concurrent.*;
import java.util.regex.Pattern;

/** Native, synthetic local order management application. No proprietary source or data. */
public final class MainActivity extends Activity {
    private final ExecutorService io = Executors.newSingleThreadExecutor();
    private static final Pattern LOCAL = Pattern.compile("http://(?:10\\.0\\.2\\.2|127\\.0\\.0\\.1|localhost):[0-9]{1,5}");
    private String baseUrl = "http://10.0.2.2:8774", token = "", selectedSku = "LAMP";
    private LinearLayout root, orders, controls;
    private TextView message, identity;
    private EditText quantity, customer;
    private Button createButton;
    private String selectedAccount = "alpha-manager";
    private int session = 0;
    private int dp(float value) {return (int)(value * getResources().getDisplayMetrics().density + .5f);}
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        String url = getIntent().getStringExtra("baseUrl");
        if (url != null && LOCAL.matcher(url).matches()) baseUrl = url;
        loginScreen();
    }
    @Override protected void onDestroy() {io.shutdownNow();super.onDestroy();}
    private LinearLayout box() {
        LinearLayout v = new LinearLayout(this);v.setOrientation(LinearLayout.VERTICAL);
        v.setPadding(dp(14),dp(9),dp(14),dp(9));return v;
    }
    private TextView label(String text, String id) {
        TextView v = new TextView(this);v.setText(text);v.setTextSize(15);v.setPadding(dp(5),dp(5),dp(5),dp(5));
        if(id != null)v.setContentDescription(id);return v;
    }
    private TextView heading(String text) {TextView v=label(text,null);v.setTextSize(23);v.setTextColor(Color.rgb(37,30,22));return v;}
    private Button button(String text,String desc,View.OnClickListener listener) {
        Button v=new Button(this);v.setAllCaps(false);v.setText(text);v.setContentDescription(desc);v.setOnClickListener(listener);return v;
    }
    private EditText edit(String hint,String desc,String value,boolean numeric) {
        EditText v=new EditText(this);v.setHint(hint);v.setContentDescription(desc);v.setSingleLine(true);
        v.setInputType(numeric?InputType.TYPE_CLASS_NUMBER:InputType.TYPE_CLASS_TEXT);v.setText(value);return v;
    }
    private void setupRoot() {
        root=box();root.setBackgroundColor(Color.rgb(248,245,237));setContentView(root);
        root.addView(heading("OrderFlow QA"));message=label("", "message");root.addView(message);
    }
    private void loginScreen() {
        token="";session++;setupRoot();selectedAccount="alpha-manager";
        root.addView(label("Choose a synthetic account",null));
        RadioGroup group=new RadioGroup(this);group.setOrientation(RadioGroup.VERTICAL);
        for(String account:new String[]{"alpha-manager","alpha-viewer","beta-manager","beta-viewer"}) {
            RadioButton b=new RadioButton(this);b.setId(View.generateViewId());b.setAllCaps(false);b.setText(account);b.setContentDescription("account-"+account);
            group.addView(b);if(account.equals(selectedAccount))group.check(b.getId());b.setOnClickListener(v->selectedAccount=account);
        }
        root.addView(group);
        root.addView(button("Sign in","login",v->{token=selectedAccount;session++;showOrdersScreen();}));
    }
    private boolean manager(){return token.endsWith("-manager");}
    private void showOrdersScreen() {
        setupRoot();identity=label("Signed in: "+token,"identity");root.addView(identity);
        LinearLayout nav=new LinearLayout(this);nav.addView(button("Sign out","logout",v->loginScreen()));nav.addView(button("Refresh orders","refresh",v->reloadOrders()));root.addView(nav);
        if(manager()){
            controls=box();controls.setPadding(0,0,0,0);controls.addView(label("New order",null));
            RadioGroup products=new RadioGroup(this);products.setOrientation(RadioGroup.HORIZONTAL);selectedSku="LAMP";
            for(String sku:new String[]{"LAMP","MUG","CABLE"}) {
                RadioButton p=new RadioButton(this);p.setId(View.generateViewId());p.setText(sku);p.setContentDescription("product-"+sku);
                products.addView(p);if(sku.equals(selectedSku))products.check(p.getId());p.setOnClickListener(v->selectedSku=sku);
            }
            controls.addView(products);quantity=edit("Quantity","quantity","1",true);customer=edit("Customer","customer","",false);
            controls.addView(quantity);controls.addView(customer);
            createButton=button("Create order","create-order",v->createOrder());controls.addView(createButton);
            root.addView(controls);
        }
        root.addView(label("Orders",null));
        ScrollView scroll=new ScrollView(this);scroll.setContentDescription("orders-scroll");
        orders=box();orders.setPadding(0,0,0,0);scroll.addView(orders);
        root.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
        reloadOrders();
    }
    private static final class Result {int status;JSONObject body;Result(int status, JSONObject body){this.status=status;this.body=body;}}
    private Result request(String method,String path,JSONObject payload,String key,String auth) throws Exception {
        HttpURLConnection c=(HttpURLConnection)new URL(baseUrl+path).openConnection();
        c.setConnectTimeout(6000);c.setReadTimeout(6000);c.setRequestMethod(method);c.setRequestProperty("Authorization","Bearer "+auth);
        if(key!=null)c.setRequestProperty("Idempotency-Key",key);
        try {
            if(payload!=null){c.setDoOutput(true);c.setRequestProperty("Content-Type","application/json");try(OutputStream out=c.getOutputStream()){out.write(payload.toString().getBytes(StandardCharsets.UTF_8));}}
            int status=c.getResponseCode();InputStream stream=status>=400?c.getErrorStream():c.getInputStream();
            ByteArrayOutputStream out=new ByteArrayOutputStream();
            if(stream!=null)try(InputStream in=stream){byte[] b=new byte[4096];int r;while((r=in.read(b))!=-1)out.write(b,0,r);}
            return new Result(status,new JSONObject(out.toString("UTF-8")));
        } finally {c.disconnect();}
    }
    interface Consumer {void accept(Result result) throws Exception;}
    private void runRequest(String method,String path,JSONObject payload,String key,Consumer onSuccess) {
        final String auth=token;final int generation=session;
        io.submit(()->{
            try{
                Result r=request(method,path,payload,key,auth);
                runOnUiThread(()->{
                    if(session!=generation)return;
                    if(createButton!=null && manager())createButton.setEnabled(true);
                    if(r.status>=400){message.setText("Error: "+r.body.optString("error","request failed"));return;}
                    try{onSuccess.accept(r);}catch(Exception ex){message.setText("Error: invalid response");}
                });
            }catch(Exception ex){runOnUiThread(()->{if(session!=generation)return;
                if(createButton!=null&&manager())createButton.setEnabled(true);message.setText("Error: local API unavailable");});}
        });
    }
    private void reloadOrders() {
        runRequest("GET","/api/orders?page=1&limit=10",null,null,r->{
            JSONArray data=r.body.getJSONArray("items");orders.removeAllViews();
            if(data.length()==0)orders.addView(label("No matching orders","empty-state"));
            for(int i=0;i<data.length();i++)renderOrder(data.getJSONObject(i));
        });
    }
    private void createOrder() {
        JSONObject body=new JSONObject();
        try{
            body.put("sku",selectedSku);body.put("quantity",Integer.parseInt(quantity.getText().toString()));body.put("customer",customer.getText().toString());
        }catch(Exception e){message.setText("Error: invalid quantity");return;}
        createButton.setEnabled(false);
        runRequest("POST","/api/orders",body,UUID.randomUUID().toString(),r->{
            message.setText("Created "+r.body.getString("id"));
            customer.setText("");quantity.setText("1");
            ((android.view.inputmethod.InputMethodManager)getSystemService(INPUT_METHOD_SERVICE)).hideSoftInputFromWindow(customer.getWindowToken(),0);
            reloadOrders();
        });
    }
    private void renderOrder(JSONObject order) throws JSONException {
        String id=order.getString("id"),status=order.getString("status");
        LinearLayout row=box();row.setBackgroundColor(Color.WHITE);
        row.addView(label(id,"order-"+id));
        row.addView(label(order.getString("product")+" · "+order.getString("customer"),"details-"+id));
        row.addView(label(status,"status-"+id));
        if(manager() && status.equals("processing")) {
            Button cancel=button("Cancel "+id,"cancel-"+id,v->{});
            cancel.setOnClickListener(v->{
                cancel.setVisibility(View.GONE);
                LinearLayout confirmation=new LinearLayout(this);
                confirmation.addView(button("Confirm cancellation","confirm-cancel",w->{
                    JSONObject payload=new JSONObject();try{payload.put("confirmed",true);}catch(Exception ignored){}
                    runRequest("POST","/api/orders/"+id+"/cancel",payload,null,r->{message.setText("Cancelled "+r.body.getString("id"));reloadOrders();});
                }));
                confirmation.addView(button("Keep order","dismiss-cancel",w->{row.removeView(confirmation);cancel.setVisibility(View.VISIBLE);}));
                row.addView(confirmation);
            });
            row.addView(cancel);
        }
        LinearLayout.LayoutParams params=new LinearLayout.LayoutParams(-1,-2);params.setMargins(0,0,0,dp(6));orders.addView(row,params);
    }
}
