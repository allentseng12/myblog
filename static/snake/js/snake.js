(() => {
  'use strict';

  // ---------- DOM ----------
  const canvas = document.getElementById("game");
  const ctx = canvas.getContext("2d");
  const scoreEl = document.getElementById("score");
  const highEl = document.getElementById("highscore");
  const hintEl = document.getElementById("hint");

  // ---------- 設定（沿用原本數值）----------
  const grid = 20;
  const COLS = canvas.width / grid;   // 30
  const ROWS = canvas.height / grid;  // 30
  const TICK_MS = 67;                 // 原本每 4 個 frame 一格，約 15 格/秒
  const QUEUE_MAX = 2;
  const START_X = 8;                  // 原本 160 / 20
  const START_Y = 8;
  const START_LEN = 4;                // 原本 maxCells = 4

  const State = Object.freeze({
    READY: "READY",
    PLAYING: "PLAYING",
    PAUSED: "PAUSED",
    GAME_OVER: "GAME_OVER",
  });

  const DIRS = {
    ArrowUp:    { x: 0,  y: -1 },
    ArrowDown:  { x: 0,  y: 1 },
    ArrowLeft:  { x: -1, y: 0 },
    ArrowRight: { x: 1,  y: 0 },
  };

  const HINTS = {
    [State.READY]: "Press an Arrow Key to Start",
    [State.PLAYING]: "Space / P to Pause",
    [State.PAUSED]: "Paused, Space / P to Resume",
    [State.GAME_OVER]: "Game Over, Press Enter to Restart",
  };

  // ---------- 遊戲資料 ----------
  let state = State.READY;
  let snake = [];                 // 格子座標，snake[0] 為蛇頭
  let dir = DIRS.ArrowRight;      // 目前實際移動方向
  let queue = [];                 // 方向佇列（上限 2）
  let apple = null;
  let score = 0;
  let startHighScore = 0;         // 開局 High Score 快照
  let isNewRecord = false;
  let timer = null;

  // ---------- 工具 ----------
  const isSame = (a, b) => a.x === b.x && a.y === b.y;
  const isOpposite = (a, b) => a.x + b.x === 0 && a.y + b.y === 0;

  function readHighScore() {
    const n = parseInt(highEl.textContent, 10);
    return Number.isFinite(n) && n >= 0 ? n : 0;
  }

  function enqueueDirection(d) {
    if (queue.length >= QUEUE_MAX) return;
    const base = queue.length ? queue[queue.length - 1] : dir;
    if (isSame(d, base) || isOpposite(d, base)) return;
    queue.push(d);
  }

  function placeApple() {
    const occupied = new Set(snake.map(c => c.x + "," + c.y));
    const empty = [];
    for (let y = 0; y < ROWS; y++) {
      for (let x = 0; x < COLS; x++) {
        if (!occupied.has(x + "," + y)) empty.push({ x, y });
      }
    }
    if (!empty.length) return null;
    return empty[Math.floor(Math.random() * empty.length)];
  }

  // ---------- 計時器 ----------
  function stopTimer() {
    if (timer !== null) {
      clearInterval(timer);
      timer = null;
    }
  }

  function startTimer() {
    stopTimer();
    timer = setInterval(tick, TICK_MS);
  }

  // ---------- 狀態轉換 ----------
  function setState(next) {
    state = next;
    updateUI();
    render();
  }

  function reset() {
    stopTimer();
    snake = [];
    for (let i = 0; i < START_LEN; i++) {
      snake.push({ x: START_X - i, y: START_Y });
    }
    dir = DIRS.ArrowRight;
    queue = [];
    score = 0;
    isNewRecord = false;
    apple = placeApple();
    setState(State.READY);
  }

  function startGame(initialDir) {
    dir = initialDir;
    queue = [];
    startHighScore = readHighScore(); // 進入 PLAYING 時快照
    setState(State.PLAYING);
    startTimer();
  }

  function pauseGame() {
    if (state !== State.PLAYING) return;
    stopTimer();
    setState(State.PAUSED);
  }

  function resumeGame() {
    if (state !== State.PAUSED) return;
    setState(State.PLAYING);
    startTimer();
  }

  function gameOver() {
    stopTimer();
    isNewRecord = score > startHighScore;
    setState(State.GAME_OVER);
    submitScore();
  }

  // ---------- 後端提交 ----------
  function submitScore() {
    fetch(canvas.dataset.submitUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ score: score })
    })
      .then(res => res.json())
      .then(data => {
        if (data && data.highscore !== undefined) {
          highEl.innerText = data.highscore;
        }
      })
      .catch(err => console.error("submit_score failed:", err));
  }

  // ---------- 遊戲邏輯 ----------
  function tick() {
    if (state !== State.PLAYING) return;

    if (queue.length) dir = queue.shift();

    const head = snake[0];
    const next = { x: head.x + dir.x, y: head.y + dir.y };

    // 撞牆
    if (next.x < 0 || next.x >= COLS || next.y < 0 || next.y >= ROWS) {
      gameOver();
      return;
    }

    const ate = apple && next.x === apple.x && next.y === apple.y;

    // 撞自己：沒吃到蘋果時，尾巴這一步會移開，不算碰撞
    const body = ate ? snake : snake.slice(0, -1);
    if (body.some(c => c.x === next.x && c.y === next.y)) {
      gameOver();
      return;
    }

    snake.unshift(next);
    if (ate) {
      score++;
      scoreEl.innerText = score;
      apple = placeApple();
      if (!apple) {
        render();
        gameOver();
        return;
      }
    } else {
      snake.pop();
    }

    render();
  }

  // ---------- UI ----------
  function updateUI() {
    scoreEl.innerText = score;
    if (hintEl) hintEl.textContent = HINTS[state];
  }

  function drawOverlay(lines) {
    ctx.fillStyle = "rgba(0, 0, 0, 0.6)";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    const gap = 44;
    const startY = canvas.height / 2 - ((lines.length - 1) * gap) / 2;
    lines.forEach((line, i) => {
      ctx.font = line.font;
      ctx.fillStyle = line.color || "#fff";
      ctx.fillText(line.text, canvas.width / 2, startY + i * gap);
    });
  }

  function render() {
    ctx.clearRect(0, 0, canvas.width, canvas.height);

    if (apple) {
      ctx.fillStyle = "red";
      ctx.fillRect(apple.x * grid, apple.y * grid, grid - 1, grid - 1);
    }

    ctx.fillStyle = "lime";
    snake.forEach(c => {
      ctx.fillRect(c.x * grid, c.y * grid, grid - 1, grid - 1);
    });

    const big = "bold 42px sans-serif";
    const mid = "26px sans-serif";
    const small = "20px sans-serif";

    if (state === State.READY) {
      drawOverlay([
        { text: "Ready", font: big },
        { text: "Press an Arrow Key to Start", font: small },
      ]);
    } else if (state === State.PAUSED) {
      drawOverlay([
        { text: "Paused", font: big },
        { text: "Press Space or P to Resume", font: small },
      ]);
    } else if (state === State.GAME_OVER) {
      const lines = [
        { text: "Game Over", font: big },
        { text: "Score: " + score, font: mid },
      ];
      if (isNewRecord) {
        lines.push({ text: "New Record!", font: mid, color: "#f1c40f" });
      }
      lines.push({ text: "Press Enter to Restart", font: small });
      drawOverlay(lines);
    }
  }

  // ---------- 輸入 ----------
  document.addEventListener("keydown", function (e) {
    if (e.ctrlKey || e.altKey || e.metaKey) return;

    const key = e.key;
    const isArrow = Object.prototype.hasOwnProperty.call(DIRS, key);
    const isSpace = key === " " || e.code === "Space";
    const isP = key === "p" || key === "P";
    const isEnter = key === "Enter";

    // 方向鍵與 Space 不可捲動頁面
    if (isArrow || isSpace) e.preventDefault();

    // 按住不放時不重複處理
    if (e.repeat) return;

    switch (state) {
      case State.READY:
        if (isArrow) {
          const d = DIRS[key];
          if (isOpposite(d, dir)) return; // 與蛇身相反，忽略
          startGame(d);
        }
        break;

      case State.PLAYING:
        if (isSpace || isP) pauseGame();
        else if (isArrow) enqueueDirection(DIRS[key]);
        break;

      case State.PAUSED:
        if (isSpace || isP) resumeGame();
        break;

      case State.GAME_OVER:
        if (isEnter) {
          e.preventDefault();
          reset();
        }
        break;
    }
  });

  // 切走分頁自動暫停；回來不自動繼續
  document.addEventListener("visibilitychange", function () {
    if (document.hidden && state === State.PLAYING) pauseGame();
  });

  // ---------- 啟動 ----------
  reset();
})();
