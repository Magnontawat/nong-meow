const { app, BrowserWindow, Menu, Tray, ipcMain, nativeImage, screen } = require('electron');
const fs = require('fs');
const path = require('path');
const { Brain } = require('./brain');

// the window is a small transparent box that travels with the cat
const WIDTH = 440;
const HEIGHT = 380;
const CAT_X = 220; // the cat's centre inside the box
const FLOOR_Y = 372; // and the line its paws stand on

let win;
let tray;
let brain;

// home is a second screen if there is one, visits go to the main screen
function homeDisplay() {
  const primary = screen.getPrimaryDisplay();
  return screen.getAllDisplays().find((d) => d.id !== primary.id) || primary;
}

const centreOf = (d) => Math.round(d.workArea.x + d.workArea.width * 0.5);

function homeX() {
  const area = homeDisplay().workArea;
  return Math.round(area.x + area.width * 0.7);
}

function visitX() {
  return centreOf(screen.getPrimaryDisplay());
}

// the top of the taskbar (bottom of the work area) on whichever screen holds x
function floorAt(x) {
  const displays = screen.getAllDisplays();
  const distance = (d) => Math.max(d.workArea.x - x, 0, x - (d.workArea.x + d.workArea.width));
  const here = displays.reduce((best, d) => (distance(d) < distance(best) ? d : best));
  return here.workArea.y + here.workArea.height;
}

function send(pose) {
  const bounds = {
    x: Math.round(pose.x - CAT_X),
    y: Math.round(pose.y - FLOOR_Y),
    width: WIDTH,
    height: HEIGHT,
  };
  const now = win.getBounds();
  if (['x', 'y', 'width', 'height'].some((k) => now[k] !== bounds[k])) win.setBounds(bounds);
  win.webContents.send('pose', pose);
}

function createWindow() {
  win = new BrowserWindow({
    width: WIDTH,
    height: HEIGHT,
    frame: false,
    transparent: true,
    resizable: false,
    movable: false,
    focusable: false,
    skipTaskbar: true,
    alwaysOnTop: true,
    hasShadow: false,
    webPreferences: { preload: path.join(__dirname, 'preload.js'), backgroundThrottling: false },
  });
  win.setAlwaysOnTop(true, 'screen-saver');
  win.setIgnoreMouseEvents(true, { forward: true }); // clicks pass through until over the cat
  win.loadFile('index.html');
}

function createTray() {
  const icon = nativeImage
    .createFromPath(path.join(__dirname, 'frames', 'sit', '020.png'))
    .crop({ x: 120, y: 30, width: 220, height: 220 })
    .resize({ width: 32, height: 32 });
  tray = new Tray(icon);
  tray.setToolTip('น้องเหมียว');
  tray.setContextMenu(
    Menu.buildFromTemplate([
      { label: 'เล่นลูกบอล', click: () => brain.command('play') },
      { label: 'จับเวลา 5 นาที', click: () => brain.command('timer', 5) },
      { label: 'ไปพัก', click: () => brain.command('rest') },
      { type: 'separator' },
      { label: 'ปิดน้องเหมียว', click: () => app.quit() },
    ]),
  );
}

if (!app.requestSingleInstanceLock()) app.quit();

app.whenReady().then(() => {
  brain = new Brain({ floorAt, homeX, visitX });
  createWindow();
  createTray();

  ipcMain.on('command', (_event, name, value) => brain.command(name, value));
  ipcMain.on('solid', (_event, solid) => win.setIgnoreMouseEvents(!solid, { forward: true }));
  ipcMain.on('quit', () => app.quit());

  // screens plugged, unplugged or rearranged (or the main screen swapped):
  // keep doing the same thing, but on the right screen. Taskbar tweaks are ignored.
  const layout = () =>
    JSON.stringify([screen.getPrimaryDisplay().id, screen.getAllDisplays().map((d) => [d.id, d.bounds])]);
  let known = layout();
  const rehome = () => {
    if (layout() === known) return;
    known = layout();
    brain.relocate();
  };
  screen.on('display-added', rehome);
  screen.on('display-removed', rehome);
  screen.on('display-metrics-changed', rehome);

  win.webContents.once('did-finish-load', () => {
    let last = Date.now();
    setInterval(() => {
      const now = Date.now();
      send(brain.tick(Math.min((now - last) / 1000, 1)));
      last = now;
    }, 33);
    if (process.env.MEOW_SNAPSHOT) snapshot(process.env.MEOW_SNAPSHOT);
  });
});

// used to check the app without photographing the whole desktop: saves only this window
async function snapshot(folder) {
  const wait = (ms) => new Promise((done) => setTimeout(done, ms));
  const save = async (name) => {
    const image = await win.webContents.capturePage();
    fs.writeFileSync(path.join(folder, name), image.toPNG());
    console.log(name, brain.state, JSON.stringify(win.getBounds()));
  };
  console.log('displays', JSON.stringify(screen.getAllDisplays().map((d) => [d.id === screen.getPrimaryDisplay().id, d.workArea, d.scaleFactor])));
  await wait(1500);
  await save('1-sleep.png');
  win.webContents.send('open-menu');
  await wait(900);
  await save('2-menu.png');
  brain.command('timer', 0.1);
  await wait(3500);
  await save('3-play.png');
  await wait(5000);
  await save('4-walk.png');
  const until = Date.now() + 60000;
  while (brain.state !== 'groom' && Date.now() < until) await wait(250);
  await wait(1200);
  await save('5-arrived.png');
  win.webContents.send('open-menu');
  await wait(900);
  await save('6-arrived-menu.png');
  console.log('displays', JSON.stringify(screen.getAllDisplays().map((d) => [d.workArea, d.scaleFactor])));
  app.quit();
}

app.on('window-all-closed', () => app.quit());
