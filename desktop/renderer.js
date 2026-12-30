/* global meow */
const canvas = document.getElementById('stage');
const context = canvas.getContext('2d', { willReadFrequently: true });
const menu = document.getElementById('menu');

// must match main.js; frames are stored at twice the size they are shown
const CAT_X = 220;
const FLOOR_Y = 372;
const CAT_IN_FRAME = 118; // cat centre within a frame, at display size
const FLOOR_IN_FRAME = 172;

const images = new Map();
function image(clip, frame) {
  const src = `frames/${clip}/${String(frame).padStart(3, '0')}.png`;
  if (!images.has(src)) {
    const picture = new Image();
    picture.src = src;
    images.set(src, picture);
  }
  return images.get(src);
}

// load everything up front so no frame is ever blank
const RANGES = { sleep: [1, 48], wake: [1, 24], walk: [1, 36], play: [30, 100], sit: [20, 130] };
for (const [clip, [first, last]] of Object.entries(RANGES)) {
  for (let frame = first; frame <= last; frame++) image(clip, frame);
}

let pose = null;
let drawn = '';

meow.onPose((next) => {
  const changedState = pose && pose.state !== next.state;
  pose = next;
  if (changedState) closeMenu();
  const picture = image(next.clip, next.frame);
  const key = `${picture.src}|${next.flip}`;
  if (!picture.complete || key === drawn) return;
  drawn = key;
  context.setTransform(2, 0, 0, 2, 0, 0);
  context.clearRect(0, 0, 440, 380);
  context.translate(CAT_X, FLOOR_Y - FLOOR_IN_FRAME);
  if (next.flip) context.scale(-1, 1);
  context.drawImage(picture, -CAT_IN_FRAME, 0, picture.width / 2, picture.height / 2);
});

// ---------- menu ----------
let open = false;

function items() {
  if (pose.timing) return [['✖', 'ยกเลิกเวลา', () => meow.command('cancel')]];
  if (pose.state === 'sitDown' || pose.state === 'groom') {
    return [
      ['👌', 'รู้แล้วจ้า', () => meow.command('ok')],
      ['🔁', 'อีกรอบ', () => meow.command('again')],
    ];
  }
  if (pose.state !== 'sleep') return [['💤', 'ไปพัก', () => meow.command('rest')]];
  return [
    ['🧶', 'เล่นบอล', () => meow.command('play')],
    ['⏱️', 'จับเวลา', () => show(timerItems())],
    ['👋', 'ปิดน้อง', () => meow.quit()],
  ];
}

function timerItems() {
  const start = (minutes) => () => meow.command('timer', minutes);
  return [
    ['1', 'นาที', start(1)],
    ['5', 'นาที', start(5)],
    ['15', 'นาที', start(15)],
    ['25', 'นาที', start(25)],
    ['✏️', 'ตั้งเอง', () => stepper(10)],
  ];
}

function stepper(minutes) {
  show([
    ['➖', '', () => stepper(Math.max(1, minutes - (minutes > 10 ? 5 : 1)))],
    ['▶', `${minutes} นาที`, () => meow.command('timer', minutes)],
    ['➕', '', () => stepper(Math.min(180, minutes + (minutes >= 10 ? 5 : 1)))],
  ]);
}

// buttons fan out in a half circle over the cat
function show(list) {
  open = true;
  menu.replaceChildren();
  const spread = Math.min(150, (list.length - 1) * 50);
  const centre = pose.state === 'sleep' ? 320 : 285;
  list.forEach(([icon, label, action], i) => {
    const angle = list.length === 1 ? 0 : -spread / 2 + (spread * i) / (list.length - 1);
    const radians = (angle * Math.PI) / 180;
    const button = document.createElement('button');
    const symbol = document.createElement('b');
    symbol.textContent = icon;
    button.append(symbol, label);
    button.style.left = `${CAT_X + Math.sin(radians) * 165}px`;
    button.style.top = `${centre - Math.cos(radians) * 165}px`;
    button.style.animationDelay = `${i * 45}ms`;
    button.addEventListener('click', (event) => {
      event.stopPropagation();
      const before = menu.firstChild;
      action();
      if (menu.firstChild === before) closeMenu();
    });
    menu.append(button);
  });
}

function closeMenu() {
  open = false;
  menu.replaceChildren();
}

meow.onOpenMenu(() => pose && show(items()));

// ---------- only the cat and its buttons catch the mouse ----------
let solid = false;

function overCat(x, y) {
  return context.getImageData(x * 2, y * 2, 1, 1).data[3] > 40;
}

window.addEventListener('mousemove', (event) => {
  const now = event.target.closest('button') !== null || overCat(event.clientX, event.clientY);
  if (now !== solid) {
    solid = now;
    meow.solid(solid);
    document.body.style.cursor = solid ? 'pointer' : 'default';
  }
});

window.addEventListener('click', (event) => {
  if (!pose || !overCat(event.clientX, event.clientY)) return closeMenu();
  return open ? closeMenu() : show(items());
});
