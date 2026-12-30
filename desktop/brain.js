// What น้องเหมียว does and where. Pure logic, no Electron, so it can be tested with node.
//
// Positions are the cat's centre (x) and the floor under it (y), in screen coordinates.

// first/last frame of each stretch of animation, in the numbering of the rendered files
const CLIPS = {
  sleep: { clip: 'sleep', from: 1, to: 48, fps: 12 },
  wake: { clip: 'wake', from: 1, to: 24, fps: 24 },
  lieDown: { clip: 'wake', from: 24, to: 1, fps: 24 },
  walk: { clip: 'walk', from: 1, to: 36, fps: 30 },
  play: { clip: 'play', from: 30, to: 100, fps: 30 },
  sitDown: { clip: 'sit', from: 20, to: 80, fps: 30 },
  groom: { clip: 'sit', from: 82, to: 130, fps: 20 },
  standUp: { clip: 'sit', from: 80, to: 20, fps: 40 },
};

const WALK_SPEED = 80; // px per second
const PIXELS_PER_CYCLE = 57; // ground one walk cycle covers, so paws do not slide

class Brain {
  /** floorAt(x) -> floor height there; homeX()/visitX() -> where to sleep and where to call us */
  constructor({ floorAt, homeX, visitX }) {
    this.floorAt = floorAt;
    this.homeX = homeX;
    this.visitX = visitX;
    this.x = homeX();
    this.y = floorAt(this.x);
    this.facing = 1; // 1 = right, -1 = left
    this.timer = null; // seconds left
    this.minutes = 5;
    this.queue = [];
    this.fall = 0;
    this.begin({ state: 'sleep' });
  }

  begin(step) {
    this.step = step;
    this.state = step.state;
    this.time = 0;
    this.walked = 0;
  }

  /** Replace whatever is queued with a new list of steps. */
  plan(...steps) {
    this.queue = steps.slice(1);
    this.begin(steps[0]);
  }

  next() {
    if (this.queue.length) this.begin(this.queue.shift());
    else this.begin({ state: 'sleep' });
  }

  walkTo(target) {
    return { state: 'walk', target };
  }

  /** The screens changed: jump to where the current activity belongs. */
  relocate() {
    if (this.state !== 'walk') {
      const visiting = this.state === 'sitDown' || this.state === 'groom';
      this.x = visiting ? this.visitX() : this.homeX();
    }
    this.y = this.floorAt(this.x);
    this.fall = 0;
  }

  command(name, value) {
    const asleep = this.state === 'sleep';
    const sitting = this.state === 'sitDown' || this.state === 'groom';
    if (name === 'timer') {
      this.minutes = value;
      this.timer = value * 60;
      const play = { state: 'play', loop: true };
      if (sitting) this.plan({ state: 'standUp' }, this.walkTo(this.homeX), play);
      else if (asleep) this.plan({ state: 'wake' }, play);
      else this.plan(this.walkTo(this.homeX), play);
    } else if (name === 'again') {
      this.command('timer', this.minutes);
    } else if (name === 'ok' || name === 'cancel' || name === 'rest') {
      this.timer = null;
      const home = [this.walkTo(this.homeX), { state: 'lieDown' }, { state: 'sleep' }];
      if (sitting) this.plan({ state: 'standUp' }, ...home);
      else if (!asleep) this.plan(...home);
    } else if (name === 'play' && asleep) {
      this.plan({ state: 'wake' }, { state: 'play' }, { state: 'lieDown' }, { state: 'sleep' });
    }
  }

  /** Move time forward by dt seconds and return what to draw. */
  tick(dt) {
    if (this.timer !== null) {
      this.timer -= dt;
      if (this.timer <= 0) {
        this.timer = null;
        this.plan(this.walkTo(this.visitX), { state: 'sitDown' }, { state: 'groom', loop: true });
      }
    }

    const clip = CLIPS[this.state];
    const length = Math.abs(clip.to - clip.from) + 1;
    const direction = clip.to >= clip.from ? 1 : -1;
    this.time += dt;
    let index = Math.floor(this.time * clip.fps);

    if (this.state === 'walk') {
      const target = this.step.target();
      const distance = target - this.x;
      const stride = Math.min(Math.abs(distance), WALK_SPEED * dt);
      if (distance) this.facing = Math.sign(distance);
      this.x += stride * this.facing;
      this.walked += stride;
      index = Math.floor((this.walked / PIXELS_PER_CYCLE) * length) % length;
      if (Math.abs(target - this.x) < 0.5) this.next();
    } else if (this.state === 'sleep' || this.step.loop) {
      index %= length;
    } else if (index >= length) {
      index = length - 1;
      this.next();
      return this.tick(0);
    }

    // step up or hop down where two screens have different floors
    const floor = this.floorAt(this.x);
    if (this.y < floor) {
      this.fall += 2400 * dt;
      this.y = Math.min(floor, this.y + this.fall * dt);
    } else {
      this.fall = 0;
      this.y = Math.max(floor, this.y - 600 * dt);
    }

    const now = CLIPS[this.state];
    const frame = this.state === clipState(clip) ? clip.from + direction * index : now.from;
    return {
      x: this.x,
      y: this.y,
      clip: now.clip,
      frame,
      flip: this.facing < 0,
      state: this.state,
      timing: this.timer !== null,
    };
  }
}

function clipState(clip) {
  return Object.keys(CLIPS).find((key) => CLIPS[key] === clip);
}

module.exports = { Brain, CLIPS };
