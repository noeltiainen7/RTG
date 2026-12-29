// RTG widget for the free Scriptable app on iPhone.
// Copy it from the app (Goals > iPhone widget): that fills in the two lines below.
// The key opens your health data, so don't share the filled-in version.
const ADDRESS = "ADDRESS_GOES_HERE";
const KEY = "KEY_GOES_HERE";

const LOOKS = {
  sunrise: { day: "#7fdcec", dusk: "#ffa97f", night: "#231a66", sun: "#ffd11f", far: "#6a4be0", near: "#ff5468", road: "#1f1440", clock: "#1b1030" },
  aurora: { day: "#a9f0c9", dusk: "#5fcfc0", night: "#0b2740", sun: "#fff06b", far: "#1b8f86", near: "#0f5a63", road: "#071e29", clock: "#ffffff" },
  arcade: { day: "#ffb3e1", dusk: "#ff8a5c", night: "#2a0a5e", sun: "#ffe14d", far: "#8a2be2", near: "#2f6bff", road: "#190640", clock: "#ffffff" },
};

const files = FileManager.local();
const saved = files.joinPath(files.documentsDirectory(), "rtg-widget.json");

// Ask the server. If it can't be reached, show the last numbers with their time.
async function getNumbers() {
  try {
    const request = new Request(ADDRESS + "/api/widget");
    request.headers = { Authorization: "Bearer " + KEY };
    request.timeoutInterval = 12;
    request.allowInsecureRequest = ADDRESS.startsWith("http://"); // home Wi-Fi has no encryption
    const numbers = await request.loadJSON();
    if (!numbers.updated) throw new Error(numbers.error);
    files.writeString(saved, JSON.stringify(numbers));
    return numbers;
  } catch (error) {
    if (config.runsInApp) console.error(String(error));
    return files.fileExists(saved) ? JSON.parse(files.readString(saved)) : null;
  }
}

function skyOf(numbers) {
  const power = numbers.power;
  return power === null || power >= 55 ? "day" : power >= 28 ? "dusk" : "night";
}

// The same picture as in the app: the sun sinks as the power level drops.
function landscape(numbers, width, height) {
  const look = LOOKS[numbers.look] || LOOKS.sunrise;
  const draw = new DrawContext();
  draw.size = new Size(width, height);
  draw.respectScreenScale = true;
  draw.opaque = true;
  const shape = (color, build) => {
    const path = new Path();
    build(path);
    draw.addPath(path);
    draw.setFillColor(new Color(color));
    draw.fillPath();
  };
  const at = (x, y) => new Point(x * width, y * height);

  draw.setFillColor(new Color(look[skyOf(numbers)]));
  draw.fillRect(new Rect(0, 0, width, height));

  const size = height * 0.27;
  const power = numbers.power === null ? 50 : numbers.power;
  draw.setFillColor(new Color(look.sun));
  draw.fillEllipse(new Rect(width - size - height * 0.1, height * (0.62 - power * 0.0053), size, size));

  shape(look.far, (p) => {
    p.move(at(0, 0.8));
    for (const [x, y] of [[0.17, 0.66], [0.34, 0.78], [0.56, 0.6], [0.74, 0.76], [0.9, 0.67], [1, 0.75], [1, 1], [0, 1]]) p.addLine(at(x, y));
    p.closeSubpath();
  });
  shape(look.near, (p) => {
    p.move(at(0, 0.84));
    p.addQuadCurve(at(1, 0.82), at(0.5, 0.76));
    p.addLine(at(1, 1));
    p.addLine(at(0, 1));
    p.closeSubpath();
  });
  shape(look.road, (p) => {
    p.move(at(0.7, 0.795));
    p.addCurve(at(0.6, 1), at(0.78, 0.87), at(0.58, 0.88));
    p.addLine(at(0.86, 1));
    p.addCurve(at(0.715, 0.795), at(0.76, 0.92), at(0.84, 0.86));
    p.closeSubpath();
  });
  return draw.getImage();
}

function write(place, text, font, color) {
  const line = place.addText(String(text));
  line.font = font;
  line.textColor = color;
  line.lineLimit = 1;
  line.minimumScaleFactor = 0.6;
  return line;
}

const thousands = (n) => String(n).replace(/\B(?=(\d{3})+$)/g, ",");
const orDash = (n) => (n === null ? "–" : n);

function lockScreen(widget, numbers, family) {
  const white = Color.white();
  if (family === "accessoryInline") {
    widget.addText(`Power ${orDash(numbers.power)}, sleep ${orDash(numbers.sleep)}`);
  } else if (family === "accessoryCircular") {
    widget.addAccessoryWidgetBackground = true;
    write(widget, orDash(numbers.power), Font.blackSystemFont(26), white).centerAlignText();
    write(widget, "Power", Font.semiboldSystemFont(10), white).centerAlignText();
  } else {
    write(widget, `Power level ${orDash(numbers.power)}`, Font.heavySystemFont(17), white);
    write(widget, `Sleep score ${orDash(numbers.sleep)}`, Font.semiboldSystemFont(13), white);
    write(widget, `${thousands(numbers.steps)} steps`, Font.semiboldSystemFont(13), white);
  }
}

function homeScreen(widget, numbers, family) {
  const wide = family !== "small";
  const ink = new Color(skyOf(numbers) === "night" ? "#ffffff" : "#1b1030");
  widget.backgroundImage = landscape(numbers, wide ? 364 : 170, family === "large" ? 382 : 170);
  widget.setPadding(14, 16, 12, 16);

  const row = widget.addStack();
  const left = row.addStack();
  left.layoutVertically();
  write(left, "Power level", Font.boldSystemFont(13), ink);
  write(left, orDash(numbers.power), Font.blackSystemFont(48), ink);
  if (wide) {
    row.addSpacer(22);
    const right = row.addStack();
    right.layoutVertically();
    right.spacing = 3;
    write(right, `Sleep score ${orDash(numbers.sleep)}`, Font.boldSystemFont(13), ink);
    write(right, `${thousands(numbers.steps)} steps`, Font.boldSystemFont(13), ink);
    write(right, `Gym ${numbers.gym} of ${numbers.gymGoal} days`, Font.boldSystemFont(13), ink);
  }
  row.addSpacer();
  widget.addSpacer();

  // The app's numbers stop when the computer is off, so always say how old they are
  const time = new Date(numbers.updated);
  const today = time.toDateString() === new Date().toDateString();
  const clock = String(time.getHours()).padStart(2, "0") + ":" + String(time.getMinutes()).padStart(2, "0");
  write(widget, today ? `At ${clock}` : `${time.getDate()}.${time.getMonth() + 1}. at ${clock}`, Font.boldSystemFont(11), new Color((LOOKS[numbers.look] || LOOKS.sunrise).clock));
}

const family = config.widgetFamily || "medium"; // medium is the preview inside Scriptable
const numbers = await getNumbers();
const widget = new ListWidget();
if (!numbers) {
  widget.backgroundColor = new Color("#231a66");
  write(widget, "Can’t reach RTG", Font.boldSystemFont(15), Color.white());
  const help = widget.addText("Start it on your computer and use the same Wi-Fi.");
  help.font = Font.systemFont(12);
  help.textColor = Color.white();
} else if (family.startsWith("accessory")) {
  lockScreen(widget, numbers, family);
} else {
  homeScreen(widget, numbers, family);
}
widget.url = ADDRESS + "/?key=" + KEY; // a tap opens the app
widget.refreshAfterDate = new Date(Date.now() + 15 * 60 * 1000); // iOS decides the exact moment

if (config.runsInApp) await widget.presentMedium();
Script.setWidget(widget);
Script.complete();
