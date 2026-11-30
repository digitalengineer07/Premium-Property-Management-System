"""Exercise real handlers on the clone-only local test server; never production."""
import base64, http.cookiejar, json, re, secrets, urllib.request, urllib.parse, urllib.error
from pathlib import Path

BASE = 'http://127.0.0.1:8091/'
fixture = json.loads((Path(__file__).parent.parent / '.rollout-backups/http-fixture.json').read_text())
checks = 0
def client():
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def request(opener, path, data=None, token=None, as_json=False):
    headers = {}
    if token: headers['Authorization'] = 'Bearer ' + token
    if data is not None:
        if as_json:
            headers['Content-Type'] = 'application/json'
            data = json.dumps(data).encode()
        else: data = urllib.parse.urlencode(data).encode()
    try:
        response = opener.open(urllib.request.Request(BASE + path, data=data, headers=headers), timeout=30)
        return response.status, response.read().decode('utf-8', errors='replace')
    except urllib.error.HTTPError as e: return e.code, e.read().decode('utf-8', errors='replace')
def check(ok, label):
    global checks
    checks += 1
    if not ok: raise AssertionError(label)
def hidden(html, name):
    match = re.search(r'name="'+name+r'"[^>]*value="([^"]*)"', html)
    if not match: raise AssertionError('Missing form field '+name)
    return match.group(1)
def login(opener, path, username):
    _, html = request(opener, path)
    status, html = request(opener, path, {'username':username,'password':fixture['password'],'csrf':hidden(html,'csrf')})
    check(status==200 and 'Invalid admin' not in html and 'Fatal error' not in html, 'Web login '+path)
    return html

admin = client(); login(admin, 'admin/login.php', fixture['admin'])
for path in ['admin/dashboard.php','admin/manage-payments.php','admin/master-ledger.php','admin/reports.php','admin/monthly-report.php','admin/bill-generator.php','admin/electricity-list.php']:
    status, html=request(admin,path)
    check(status==200 and not re.search(r'(Fatal error|Parse error|Warning(?:</b>)?:|Deprecated(?:</b>)?:)',html), 'Admin page '+path)
for endpoint in ['kpi','revenue_chart','distribution_donut','receivables_aging','resident_performance','electricity_insights','electricity_bar','top_defaulters','anomalies','expense_donut','recent_activity','ai_insights']:
    status, body=request(admin,'admin/api_reports_saas.php?endpoint='+endpoint+'&range=all_time')
    result=json.loads(body)
    check(status==200 and not (isinstance(result,dict) and 'error' in result), 'Report '+endpoint)
for endpoint in ['summary','timeseries','aging','delinquent','revenue_split','usage_bar','months']:
    status, body=request(admin,'admin/api_reports.php?endpoint='+endpoint)
    result=json.loads(body)
    check(status==200 and not (isinstance(result,dict) and 'error' in result), 'Shared report '+endpoint)

_, html=request(admin,'admin/bill-generator.php'); csrf=hidden(html,'csrf') if 'name="csrf"' in html else re.search(r"fd.append\('csrf',\s*'([^']+)'",html).group(1)
bills={}
for mode, resident in fixture['residents'].items():
    payload={'csrf':csrf,'user_id':resident['id'],'bill_month':'2026-01','bill_date':'2026-02-03','previous_reading':'0','current_reading':'100','rate_per_unit':'8','rent_amount':'10000','maintenance':'500','dues':'0','extra_charges':'0'}
    status, body=request(admin,'admin/save-bill.php',payload); result=json.loads(body)
    check(result.get('success') is True and float(result['total_amount'])==11300, 'Create '+mode+' monthly invoice: '+body)
    bills[mode]=result['bill_id']
    status, body=request(admin,'admin/save-bill.php',payload)
    check(json.loads(body).get('success') is False, 'Duplicate monthly invoice rejected')
    renter=client(); login(renter,'login.php',resident['username'])
    for path in ['renter/dashboard.php','renter/my-bills.php','renter/my-payments.php','renter/electricity-record.php']:
        status,html=request(renter,path)
        check(status==200 and not re.search(r'(Fatal error|Parse error|Warning(?:</b>)?:|Deprecated(?:</b>)?:)',html), 'Resident page '+path)

_, html=request(admin,'admin/electricity-list.php')
payment={'csrf':hidden(html,'csrf'),'payment_request_id':hidden(html,'payment_request_id'),'type':'electricity','id':bills['arrears'],'paid_amount':'500.01','payment_mode':'Cash','ajax':'1'}
status,body=request(admin,'admin/mark-paid.php',payment)
check(status==200 and json.loads(body).get('success') is True,'AJAX partial payment returns JSON')
status,body=request(admin,'admin/mark-paid.php',payment)
check(status==200 and 'already recorded' in json.loads(body)['message'],'Double submission does not duplicate cash receipt')

# Security coverage uses the two real renter sessions and the bills generated above.
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

anonymous = urllib.request.build_opener(NoRedirect())
target = fixture['residents']['arrears']
source = fixture['residents']['advance']
status, body = request(anonymous, 'onboarding-guide.php?id=' + str(target['id']))
check(status in (401, 403) and target['username'] not in body, 'Anonymous onboarding does not disclose resident data')
security_jar = http.cookiejar.CookieJar()
web_resident = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(security_jar))
login(web_resident, 'login.php', source['username'])
security_client = urllib.request.build_opener(NoRedirect(), urllib.request.HTTPCookieProcessor(security_jar))
for path in ('admin/save-bill.php', 'admin/payment-verifications.php', 'admin/add-renter.php'):
    status, _ = request(security_client, path, {'csrf':csrf})
    check(status in (302, 303, 401, 403), 'Renter cookie denied on ' + path)
status, _ = request(security_client, 'renter/invoice.php?id=' + str(bills['arrears']))
check(status == 404, 'Other renter invoice denied')
status, _ = request(security_client, 'renter/receipt.php?month=January+2026&bill_id=' + str(bills['arrears']))
check(status == 404, 'Other renter receipt denied')
status, _ = request(security_client, 'renter/profile.php?user_id=' + str(target['id']))
check(status == 404, 'Other renter profile denied')
status, _ = request(security_client, 'onboarding-guide.php?id=' + str(target['id']))
check(status == 404, 'Other renter onboarding denied')
download = 'view_document.php?folder=profiles&file=' + fixture['security']['profile']
check(request(security_client, download)[0] == 404, 'Other renter profile download denied')
owner_client = client()
login(owner_client, 'login.php', target['username'])
check(request(owner_client, download)[0] == 200, 'Owner can download their profile image')
direct_download = 'uploads/profiles/' + fixture['security']['profile']
check(request(security_client, direct_download)[0] == 404, 'Other renter direct upload URL denied')
check(request(owner_client, direct_download)[0] == 200, 'Owner can use protected upload URL')
_, profile_html = request(web_resident, 'renter/profile.php')
resident_csrf = hidden(profile_html, 'csrf')
for path in ('dashboard.php', 'my-bills.php', 'my-payments.php', 'payment-history.php'):
    form = {'dismiss_rejection':'1', 'dismiss_id':fixture['security']['dismiss_id']}
    check(request(security_client, 'renter/' + path, form)[0] == 403, 'Missing dismissal CSRF denied on ' + path)
    check(request(security_client, 'renter/' + path, {**form, 'csrf':resident_csrf})[0] == 404, 'Other renter dismissal denied on ' + path)
opener=client()
status,body=request(opener,'api/auth/login.php',{'username':fixture['admin'],'password':fixture['password'],'role':'admin'},as_json=True)
token=json.loads(body)['token']; check(status==200 and len(token)==64,'Opaque API token issued')
for path in ['api/admin/dashboard_stats.php','api/admin/get_all_pending.php','api/admin/get_all_electricity.php','api/admin/get_renters_for_billing.php','api/logs/visitor_logs.php']:
    status,body=request(opener,path,token=token); result=json.loads(body)
    check(status==200 and 'error' not in result, 'Authenticated API '+path)
for role in ['admin','resident']:
    forged=base64.b64encode(json.dumps({'id':1,'role':role}).encode()).decode()
    path='api/'+role+'/dashboard_stats.php'
    check(request(opener,path,token=forged)[0]==401,'Forged identity rejected '+role)
    check(request(opener,path)[0]==401,'Anonymous request rejected '+role)
resident=fixture['residents']['arrears']
status,body=request(opener,'api/auth/login.php',{'username':resident['username'],'password':fixture['password'],'role':'resident'},as_json=True)
resident_token=json.loads(body)['token']
thread = 'renter/messages.php'
admin_thread = 'admin/messages.php'
resident_id = target['id']
message = 'Meter note: <January> & February'
admin_form = {'renter_id':resident_id, 'message_body':message}
check(request(admin, admin_thread, admin_form)[0] == 403, 'Admin message requires form token')
check(request(admin, admin_thread, {**admin_form, 'csrf':csrf})[0] == 201, 'Admin cookie sends message')
check(request(security_client, thread + '?renter_id=' + str(resident_id))[0] == 404, 'Other renter cannot read thread')
check(request(security_client, thread, {**admin_form, 'csrf':resident_csrf})[0] == 404, 'Other renter cannot send in thread')
check(request(owner_client, thread, {'message_body':'Unsigned form'})[0] == 403, 'Renter web reply requires form token')
status, body = request(owner_client, thread)
check(status == 200 and [m['message_body'] for m in json.loads(body)['messages']] == [message], 'Owner reads private message as JSON')
_, owner_profile = request(owner_client, 'renter/profile.php')
check(request(owner_client, thread, {'csrf':hidden(owner_profile,'csrf'), 'message_body':'Received'})[0] == 201, 'Renter sends scoped web reply')
check(request(opener, 'api/admin/messages.php', admin_form, resident_token, True)[0] == 401, 'Renter token denied admin messaging')
check(request(security_client, admin_thread, {**admin_form, 'csrf':resident_csrf})[0] == 403, 'Renter cookie denied admin messaging')
check(request(opener, 'api/admin/messages.php', admin_form, token, True)[0] == 201, 'Admin token sends to owned workspace')
api_thread = 'api/resident/messages.php'
check(request(opener, api_thread, {'message_body':'Confirmed'}, resident_token, True)[0] == 201, 'Renter token replies to workspace admin')
for data in (None, {'renter_id':source['id'], 'message_body':'Wrong thread'}):
    path = api_thread if data else api_thread + '?renter_id=' + str(source['id'])
    check(request(opener, path, data, resident_token, True)[0] == 404, 'Renter token cannot select another thread')
status, body = request(opener, 'api/admin/messages.php?renter_id=' + str(resident_id), token=token)
entries = json.loads(body)['messages']
check(status == 200 and [m['message_body'] for m in entries] == [message, 'Received', message, 'Confirmed']
      and [m['sender_role'] for m in entries] == ['admin','renter','admin','renter'],
      'Ordered shared thread contains only authorized writes')
check(json.loads(request(security_client, thread)[1])['messages'] == [], 'Second resident still has an empty thread')
check(request(opener,'api/admin/mobile_save_bill.php',{},resident_token,True)[0]==401,'Resident cannot create bills')
status,body=request(opener,'api/resident/dashboard_stats.php',token=resident_token)
check(status==200 and json.loads(body).get('status')=='success','Resident API balance')
check(json.loads(body)['data']['kpis']['total_due']==10799.99,'Resident API agrees with partial-payment ledger')
mobile_bill = {'user_id':resident['id'],'bill_month':'2026-02','previous_reading':100,'current_reading':200,'rate_per_unit':8,'rent_amount':10000,'maintenance':500,'dues':0}
status,body=request(opener,'api/admin/mobile_save_bill.php',mobile_bill,token,True)
check(status==200 and json.loads(body)['status']=='success','Admin mobile generates bill: '+body)
ledger='api/resident/ledger.php'
status,body=request(opener,ledger,token=resident_token)
check(status==200 and len(json.loads(body)['bills'])==2 and json.loads(body)['due']=='22099.99','Mobile ledger lists owned bills and exact balance')
claim={'amount':'100.01','utr':str(100000000000 + secrets.randbelow(900000000000))}
status,body=request(opener,ledger,claim,resident_token,True)
check(status==200,'Mobile claim accepted: '+body)
ref=json.loads(body)['reference']
status,body=request(opener,ledger,claim,resident_token,True)
check(status==200 and json.loads(body)['reference']==ref,'Mobile claim retry is idempotent')
_,body=request(opener,ledger,token=resident_token)
state=json.loads(body)
entry=next(row for row in state['claims'] if row['sys_tx_id']==ref)
check(entry['status']=='Pending' and state['due']=='22099.99','Unverified claim does not change balance')
_,html=request(admin,'admin/payment-verifications.php')
request(admin,'admin/payment-verifications.php',{'csrf':hidden(html,'csrf'),'id':entry['id'],'action':'approve'})
_,body=request(opener,ledger,token=resident_token)
state=json.loads(body)
check(state['due']=='21999.98' and state['claims'][0]['status']=='Approved','Web approval posts exact mobile payment: '+body)
# The declared image type and filename cannot make plain text an identity document.
boundary = secrets.token_hex(16)
body = (f'--{boundary}\r\nContent-Disposition: form-data; name="document"; filename="fixture.jpg"\r\n'
        f'Content-Type: image/jpeg\r\n\r\nPlain text fixture\r\n--{boundary}--\r\n').encode()
upload = urllib.request.Request(BASE + 'api/resident/upload_aadhar.php', data=body, headers={
    'Authorization':'Bearer ' + resident_token, 'Content-Type':'multipart/form-data; boundary=' + boundary})
try:
    with opener.open(upload, timeout=8):
        raise AssertionError('Identity upload accepted text as an image')
except urllib.error.HTTPError as error:
    check(error.code == 400 and 'Invalid file format' in error.read().decode(), 'Identity upload checks actual file contents')
with admin.open(BASE + 'admin/download.php?type=electricity&user_id=' + str(resident_id), timeout=8) as download:
    check(download.headers['Content-Type'] == 'image/png' and download.read().startswith(b'\x89PNG'),
          'Download detects and serves the fixture image')
    check(download.headers['Content-Disposition'].startswith('attachment;')
          and download.headers['X-Content-Type-Options'] == 'nosniff'
          and download.headers['Cache-Control'] == 'private, no-store', 'Download is a private non-sniffable attachment')
request(opener,'api/auth/logout.php',{},resident_token,True)
check(request(opener,'api/resident/dashboard_stats.php',token=resident_token)[0]==401,'Logged-out token revoked')
# Hold a real payment transaction open until InnoDB reports the delete handler waiting behind it.
from concurrent.futures import ThreadPoolExecutor
from html import unescape
import os, subprocess, time

payer = fixture['payment_resident']
_, raw = request(admin, 'admin/save-bill.php', dict(payload, csrf=csrf, user_id=payer['id'],
                current_reading='0', rent_amount='100.00', maintenance='0.00'))
result = json.loads(raw)
check(result.get('success') is True and result['total_amount'] in (100, '100.00'), 'Create isolated 100 rupee invoice: ' + raw)
invoice_id = int(result['bill_id'])
php = os.getenv('PHP_BINARY', r'C:\xampp\php\php.exe' if os.name == 'nt' else 'php')
mysql = os.getenv('MYSQL_BINARY', r'C:\xampp\mysql\bin\mysql.exe' if os.name == 'nt' else 'mysql')
port = os.getenv('RMS_DB_PORT', '3306')
worker_code = '''
require 'website/db.php';
require 'website/admin/allocate_payment.php';
if ($conn->query('SELECT DATABASE()')->fetch_row()[0] !== 'renter_rollout_test') exit(2);
$conn->begin_transaction();
$reference = 'accept-' . bin2hex(random_bytes(10));
accounting_specific_payment($conn,(int)$argv[1],'electricity',(int)$argv[2],'60.00','Cash',$reference,$reference);
echo $conn->thread_id, PHP_EOL;
fflush(STDOUT);
if (trim((string)fgets(STDIN)) !== 'commit') exit(3);
$conn->commit();
'''
worker_env = dict(os.environ, RMS_ENV='development', RMS_DB_NAME='renter_rollout_test',
                  RMS_DB_HOST='127.0.0.1', RMS_DB_PORT=port, RMS_DB_USER='root', RMS_DB_PASSWORD='')
with subprocess.Popen([php, '-r', worker_code, str(payer['id']), str(invoice_id)],
                      stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=worker_env,
                      cwd=Path(__file__).resolve().parents[1]) as worker, ThreadPoolExecutor(1) as pool:
    try:
        thread_id = int(worker.stdout.readline())
        deletion = pool.submit(request, admin, 'admin/delete-bill.php', dict(csrf=csrf, type='electricity', id=invoice_id))
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            waiting = subprocess.check_output([mysql, '--protocol=TCP', '-h127.0.0.1', '-P'+port, '-uroot', '-BN',
                '-e', 'SELECT COUNT(*) FROM information_schema.innodb_lock_waits w JOIN information_schema.innodb_trx t '
                'ON w.blocking_trx_id=t.trx_id WHERE t.trx_mysql_thread_id='+str(thread_id)], text=True)
            if int(waiting) > 0:
                break
            time.sleep(0.1)
        else:
            raise AssertionError('Delete handler did not wait for the fixture payment lock')
        worker.stdin.write('commit\n')
        worker.stdin.flush()
        check(worker.wait(timeout=8) == 0, 'Concurrent receipt committed')
        status, body = deletion.result(timeout=8)
        check(status == 409 and 'payment history' in body, 'Concurrent payment blocks deletion')
    finally:
        if worker.poll() is None:
            worker.kill()
            worker.wait()
resident = client()
login(resident, 'login.php', payer['username'])
invoice_path = 'renter/invoice.php?id=' + str(invoice_id)
status, invoice = request(resident, invoice_path)
check(status == 200 and 'data-upi="' in invoice, 'Partially paid invoice survives deletion')
link = unescape(re.search(r'data-upi="([^"]+)"', invoice)[1])
qr = unescape(re.search(r'<img src="(https://api\.qrserver\.com/[^"]+)"', invoice)[1])
def query(uri):
    return urllib.parse.parse_qs(urllib.parse.urlsplit(uri).query)
check(query(link)['am'] == ['40.00'] and query(qr)['data'] == [link], 'QR and mobile link both request exactly 40.00')
_, html = request(admin, 'admin/electricity-list.php')
status, body = request(admin, 'admin/mark-paid.php', dict(payment, id=invoice_id, paid_amount='40.00',
                       csrf=hidden(html,'csrf'), payment_request_id=hidden(html,'payment_request_id')))
check(status == 200 and json.loads(body).get('success') is True, 'Settle remaining 40.00')
status, invoice = request(resident, invoice_path)
check(status == 200 and 'Total Billed' in invoice and all(part not in invoice for part in
      ('data-upi="', 'id="payment-qr-section"', 'upi://pay', '> Pay Now', 'api.qrserver.com')),
      'Settled invoice has no payment controls or payment URLs')
print(f'{checks} HTTP checks passed')
