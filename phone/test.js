// RTG phone test for the Scriptable app.
// Checks that everything the phone version needs works on this iPhone.
// It has no keys in it and doesn't read any health data.

const files = FileManager.local();
const counter = files.joinPath(files.documentsDirectory(), "rtg-test.json");
const opened = files.fileExists(counter) ? JSON.parse(files.readString(counter)).opened + 1 : 1;
files.writeString(counter, JSON.stringify({ opened }));

const PAGE = `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<style>
*{box-sizing:border-box}body{margin:0;background:#7fdcec;color:#1b1030;font:17px/1.4 -apple-system,sans-serif;padding:calc(20px + env(safe-area-inset-top)) 20px calc(30px + env(safe-area-inset-bottom))}
h1{font-size:34px;line-height:1;margin:0 0 6px;font-weight:900}p{margin:0}
ul{list-style:none;margin:20px 0;padding:0;display:grid;gap:8px}
li{background:#fff;border-radius:14px;padding:12px 14px;display:grid;grid-template-columns:1fr auto;gap:2px 12px}
li b{grid-column:1}li span{grid-column:1;font-size:14px;color:#5b5470;overflow-wrap:anywhere}li i{grid-row:1/3;grid-column:2;align-self:center;font-style:normal;font-weight:800}
.ok i{color:#00766a}.bad i{color:#cf2a3c}
label{display:block;background:#1b1030;color:#fff;border-radius:14px;padding:16px;text-align:center;font-weight:700;position:relative}
input{position:absolute;inset:0;opacity:0;width:100%}#info{font-size:13px;margin-top:16px}
</style></head><body>
<h1>RTG phone test 2</h1><p id="sum">The page is showing. Checking...</p>
<ul id="list"></ul>
<label>Pick any screenshot<input id="pic" type="file" accept="image/*"></label>
<p id="info"></p>
<script>
// Questions wait in a line. The page knocks, then the script outside collects them
var line=[],answers={},count=0;
function knock(){if(line.length)location.href="https://rtg.invalid/knock"}
function ask(kind,data){return new Promise(function(done){var id=++count;answers[id]=done;line.push({id:id,kind:kind,data:data});knock()})}
function rtgTake(){var all=JSON.stringify(line);line=[];return all}
function rtgAnswer(id,value){if(answers[id])answers[id](value);delete answers[id]}
setInterval(knock,2000);

var tests=[["bridge","Page and script can talk"],["save","Saving data"],["key","Safe storage for keys"],["google","Reaching Google"],["claude","Reaching Claude"],["pic","Reading a screenshot"],["back","Coming back to the app"]],state={};
function show(){
  document.getElementById("list").innerHTML=tests.map(function(t){var s=state[t[0]];return '<li class="'+(s?(s.ok?"ok":"bad"):"")+'"><b>'+t[1]+'</b><span></span><i>'+(s?(s.ok?"Works":"Failed"):"Waiting")+'</i></li>'}).join("");
  document.querySelectorAll("li span").forEach(function(e,i){var s=state[tests[i][0]];e.textContent=s?s.text:{pic:"Use the button below",back:"Go to your home screen for 10 seconds, then come back here"}[tests[i][0]]||""});
  var good=tests.filter(function(t){return state[t[0]]&&state[t[0]].ok}).length;
  document.getElementById("sum").textContent=good===tests.length?"All 7 work. Take a screenshot of this.":good+" of 7 work so far."}
function test(name,data){
  var late=new Promise(function(done){setTimeout(function(){done({ok:false,text:"No answer after 25 seconds"})},25000)});
  return Promise.race([ask(name,data),late]).then(function(r){state[name]=r;show()})}
show();
(async function(){for(var n of ["bridge","save","key","google","claude"])await test(n)})();

document.getElementById("pic").onchange=async function(e){
  var file=e.target.files[0];if(!file)return;
  try{var url=URL.createObjectURL(file),img=new Image();await new Promise(function(y,n){img.onload=y;img.onerror=n;img.src=url});
    var k=Math.min(1,2000/Math.max(img.width,img.height)),c=document.createElement("canvas");c.width=Math.round(img.width*k);c.height=Math.round(img.height*k);
    c.getContext("2d").drawImage(img,0,0,c.width,c.height);await test("pic",{image:c.toDataURL("image/jpeg",.9).split(",")[1],width:c.width,height:c.height})}
  catch(x){state.pic={ok:false,text:"The page couldn't open the picture"};show()}};

var left=0;
document.addEventListener("visibilitychange",function(){
  if(document.hidden)left=Date.now();
  else if(left){var away=Math.round((Date.now()-left)/1000);left=0;if(away>=5)test("back",away)}});
var probe=document.createElement("div");probe.style.cssText="position:fixed;top:0;height:env(safe-area-inset-top)";document.body.append(probe);
document.getElementById("info").textContent="Screen "+innerWidth+" x "+innerHeight+", top "+probe.offsetHeight+". iOS ${Device.systemVersion()}.";
</script></body></html>`;

// A wrong or missing login is the right answer here: it shows that the service was reached
async function reach(url, expected, body) {
  const request = new Request(url);
  request.timeoutInterval = 8;
  if (body) {
    request.method = "POST";
    request.headers = { "Content-Type": "application/x-www-form-urlencoded" };
    request.body = body;
  }
  await request.loadString();
  const code = request.response.statusCode;
  return { ok: code === expected, text: `Answered with ${code}` };
}

const checks = {
  bridge: async () => ({ ok: true, text: knocks ? "The page called the script" : "The script had to check on the page" }),
  save: async () => {
    const same = JSON.parse(files.readString(counter)).opened === opened;
    return { ok: same, text: opened === 1 ? "Opened once. Run the test again to see if it remembers" : `Remembers that you opened this ${opened} times` };
  },
  key: async () => {
    Keychain.set("rtg-test", "hello");
    const same = Keychain.get("rtg-test") === "hello";
    Keychain.remove("rtg-test");
    return { ok: same && !Keychain.contains("rtg-test"), text: "Saved, read and removed a test word" };
  },
  google: async () => {
    const data = await reach("https://health.googleapis.com/v4/users/me/dataTypes/steps/dataPoints?pageSize=1", 401);
    const login = await reach("https://oauth2.googleapis.com/token", 400, "grant_type=refresh_token");
    return { ok: data.ok && login.ok, text: `Health data: ${data.text}. Login: ${login.text}` };
  },
  claude: () => reach("https://api.anthropic.com/v1/models", 401),
  pic: async ({ image, width, height }) => {
    const picture = Image.fromData(Data.fromBase64String(image));
    const ok = Boolean(picture) && picture.size.width > 0;
    return { ok, text: `${width} x ${height}, ${Math.round((image.length * 0.75) / 1024)} kB received` };
  },
  back: async (seconds) => ({ ok: true, text: `Still working after ${seconds} seconds away` }),
};

function after(milliseconds, action, repeats = false) {
  const timer = new Timer();
  timer.timeInterval = milliseconds;
  timer.repeats = repeats;
  timer.schedule(action);
  return timer;
}

const view = new WebView();
let ready = false;
let busy = false;
let knocks = 0;

// Talking to the page while it opens can leave the screen black, so nothing
// is sent to it until it has been on screen for a moment.
async function collect() {
  if (!ready || busy) return;
  busy = true;
  try {
    const questions = JSON.parse(await view.evaluateJavaScript("rtgTake()"));
    for (const { id, kind, data } of questions) {
      let result;
      try {
        result = await checks[kind](data);
      } catch (error) {
        result = { ok: false, text: String(error) };
      }
      await view.evaluateJavaScript(`rtgAnswer(${id}, ${JSON.stringify(result)}); 0`);
    }
  } catch (error) {
    console.error(String(error));
  }
  busy = false;
}

view.shouldAllowRequest = (request) => {
  if (!request.url.startsWith("https://rtg.invalid")) return true;
  knocks += 1;
  collect();
  return false;
};

const hello = new Alert();
hello.title = "RTG test 2 started";
hello.message = `iOS ${Device.systemVersion()}. Press OK to open the page. If it stays black, wait 40 seconds.`;
hello.addAction("OK");
await hello.present();

// Open the page even if Scriptable never says that it finished loading
await new Promise((done) => {
  const limit = after(10000, done);
  view.loadHTML(PAGE).then(() => {
    limit.invalidate();
    done();
  });
});

const start = after(1500, () => (ready = true));
// If the page can't call the script, the script checks on the page instead
let checking;
const backup = after(8000, () => {
  if (!knocks) checking = after(1000, collect, true);
});
await view.present(true);
for (const timer of [start, backup, checking]) if (timer) timer.invalidate();
Script.complete();
