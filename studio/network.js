// Orthographic projection. Geometry is cached while traffic and reply counts change.
function replicaNetwork(canvas, inspect) {
  const cache = document.createElement("canvas"),
    screen = canvas.getContext("2d"),
    base = cache.getContext("2d");
  let pen = base,
    yaw = -17,
    tilt = 36,
    top = false,
    scale = 1,
    ox = 0,
    oy = 0,
    ca,
    sa,
    ct,
    st;
  let frame,
    key = "",
    pressed,
    hover = 0,
    hits = [],
    paths = [],
    incoming;
  const ink = "#132d50",
    blue = "#245be0",
    steel = "#6e88aa";
  const colors = {
    Ready: "#007b73",
    Slow: "#be5909",
    Frozen: "#7454cf",
    Down: "#c63047",
    Restarting: "#b83550",
    Returning: "#7454cf",
  };
  const limit = (n, lo, hi) => Math.min(hi, Math.max(lo, n));
  const project = ([x, z, y]) => [
    ox + scale * (x * ca - z * sa),
    oy + scale * ((x * sa + z * ca) * st - y * ct),
  ];
  function setup() {
    const angle = ((top ? 0 : yaw) * Math.PI) / 180,
      inclination = ((top ? 72 : tilt) * Math.PI) / 180;
    ca = Math.cos(angle);
    sa = Math.sin(angle);
    ct = Math.cos(inclination);
    st = Math.sin(inclination);
    ox = oy = 0;
    scale = 1;
    const points = [
      [-338, -65, 36],
      [-330, 76, 0],
      [-330, -70, 0],
      [-110, 103, 0],
      [74, -232, 79],
      [180, -232, 79],
      [190, 235, 0],
      [305, 175, 5],
      [305, -175, 47],
      [180, 228, 0],
    ].map(project);
    const xs = points.map((p) => p[0]),
      ys = points.map((p) => p[1]);
    scale = Math.min(
      1.16,
      762 / (Math.max(...xs) - Math.min(...xs)),
      367 / (Math.max(...ys) - Math.min(...ys)),
    );
    ox = (canvas.clientWidth < 510 ? 372 : 386) - ((Math.max(...xs) + Math.min(...xs)) * scale) / 2;
    oy = 195 - ((Math.max(...ys) + Math.min(...ys)) * scale) / 2;
  }
  function path(points, color, width = 0, dash = []) {
    pen.beginPath();
    points.forEach(([x, y], i) => (i ? pen.lineTo(x, y) : pen.moveTo(x, y)));
    if (width) {
      pen.strokeStyle = color;
      pen.lineWidth = width;
      pen.setLineDash(dash);
      pen.stroke();
      pen.setLineDash([]);
    } else {
      pen.closePath();
      pen.fillStyle = color;
      pen.fill();
    }
  }
  const line = (v, ...p) => path(v.map(project), ...p);
  function disc(p, r, color) {
    pen.beginPath();
    pen.arc(...p, r, 0, Math.PI * 2);
    pen.fillStyle = color;
    pen.fill();
  }
  function name(s, x, y, size, color, weight = 600, align = "left") {
    pen.font = weight + " " + size + 'px "Segoe UI",sans-serif';
    pen.textAlign = align;
    pen.fillStyle = color;
    pen.fillText(s, x, y);
  }
  function block(x, z, y, w, d, h, cap, face, side) {
    const a = x - w / 2,
      b = x + w / 2,
      l = z - d / 2,
      r = z + d / 2,
      v = y + h,
      k = sa <= 0 ? a : b;
    line(
      [
        [k, l, y],
        [k, r, y],
        [k, r, v],
        [k, l, v],
      ],
      side,
    );
    line(
      [
        [a, r, y],
        [b, r, y],
        [b, r, v],
        [a, r, v],
      ],
      face,
    );
    line(
      [
        [a, l, v],
        [b, l, v],
        [b, r, v],
        [a, r, v],
      ],
      cap,
    );
    line(
      [
        [a, r, v],
        [b, r, v],
      ],
      "#ffffffb0",
      1,
    );
  }
  function shadow(x, z, w, d) {
    pen.save();
    pen.shadowBlur = (12 * canvas.width) / 780;
    pen.shadowColor = "#34486a51";
    pen.shadowOffsetY = (7 * canvas.width) / 780;
    block(x, z, 0, w, d, 1, "#849aba57", "#a4b1c6", "#a4b1c6");
    pen.restore();
  }
  function ring(x, z, y, r, color, width) {
    const pts = [];
    for (let i = 0; i <= 32; i++) {
      const a = (Math.PI * i) / 16;
      pts.push([x + r * Math.cos(a), z + r * Math.sin(a), y]);
    }
    line(pts, color, width);
  }
  function rack(x, z, num, status, focus, shade) {
    const color = colors[status],
      down = ["Down", "Restarting", "Returning"].includes(status);
    if (focus) ring(x, z, 0, 71, color, 2);
    shadow(x, z, 121, 97);
    block(x, z, 1, 117, 92, 5, "#dce7f6", "#7796c0", "#96b2d7");
    block(x, z, 6, 105, 78, 6, ink, ink, "#354c69");
    for (let tier = 0; tier < 3; tier++) {
      const y = 12 + tier * 17;
      block(
        x,
        z,
        y,
        102,
        76,
        16,
        down ? "#dee3e9" : "#f7fbff",
        down ? "#b6bfcf" : "#b9cfe8",
        down ? "#8d99b0" : "#84a2c9",
      );
      block(x, z, y + 2, 102, 76, 1, "#849abc", "#647f9f", "#5d789b");
      line(
        [
          [x - 45, z + 38, y + 5],
          [x + 44, z + 38, y + 5],
          [x + 44, z + 38, y + 14],
          [x - 45, z + 38, y + 14],
        ],
        down ? "#758197" : "#233c5e",
      );
      for (let i = -39; i <= 9; i += 5)
        line(
          [
            [x + i, z + 38, y + 6],
            [x + i, z + 38, y + 13],
          ],
          "#98b0c2",
          1.15,
        );
      for (let i = 0; i < 3; i++)
        disc(
          project([x + 21 + 8 * i, z + 38, y + 9]),
          1.65,
          down ? "#acb6c7" : i === 0 ? "white" : shade,
        );
      for (let j = -25; j <= 25; j += 6)
        line(
          [
            [x + (sa <= 0 ? -51 : 51), z + j, y + 5],
            [x + (sa <= 0 ? -51 : 51), z + j, y + 13],
          ],
          "#617da2",
          1.4,
        );
    }
    block(x, z, 63, 106, 79, 5, down ? "#d6dfec" : "#fefeff", color, "#7291b8");
    block(x, z, 68, 99, 72, 1, down ? "#c7d2df" : "#dbe8f8", color, color);
    // Vent and status stripe on the cabinet lid.
    for (let i = -22; i < 20; i += 5)
      line(
        [
          [x + 13, z + i, 70],
          [x + 38, z + i, 70],
        ],
        steel,
        1.6,
      );
    ring(x - 19, z, 70, 19, color, 2.2);
    ring(x - 19, z, 70, 13, color, 1.2);
    if (down) {
      line(
        [
          [x - 28, z - 9, 71],
          [x - 10, z + 9, 71],
        ],
        color,
        3,
      );
      line(
        [
          [x - 28, z + 9, 71],
          [x - 10, z - 9, 71],
        ],
        color,
        3,
      );
    } else
      for (let i = 0; i < 5; i++) {
        let a = (i * 2 * Math.PI) / 5;
        line(
          [
            [x - 19, z, 71],
            [x - 19 + 10 * Math.cos(a), z + 10 * Math.sin(a), 71],
          ],
          color,
          3,
        );
      }
    const [cx, cy] = project([x, z, 34]),
      [tx, ty] = project([x + 58, z, 50]);
    const lx = Math.min(655, Math.max(cx + 74 * scale, tx + 17)),
      ly = ty + 6;
    hits.push({ num, cx, cy, lx, ly, color, status });
  }
  function router() {
    shadow(-97, 0, 116, 115);
    block(-97, 0, 1, 118, 112, 7, "#a9c0e4", "#6b85aa", "#6886b0");
    for (let n = -40; n < 45; n += 10) {
      block(-97 + n, 53, 8, 5, 15, 4, "#dbe7f8", "#6d8eb2", "#45658b");
      block(-149, n, 8, 15, 5, 4, "#dbe7f8", "#6d8eb2", "#45658b");
    }
    block(-97, 0, 9, 103, 95, 16, "#113a82", "#152e56", "#214787");
    block(-97, 0, 25, 104, 96, 4, "#4074de", "#41b5ff", "#80b3f1");
    block(-97, 0, 29, 95, 87, 10, blue, "#133e9a", "#2250aa");
    for (const z of [-19, 0, 19]) {
      line(
        [
          [-121, 0, 40],
          [-103, 0, 40],
          [-89, z, 40],
          [-72, z, 40],
        ],
        "#e7f7ff",
        3,
      );
      disc(project([-72, z, 40]), 3.4, "#d0efff");
    }
    disc(project([-121, 0, 40]), 4.7, "white");
    let [x, y] = project([-97, 75, 1]);
    name("Router", x, y + 17, canvas.clientWidth < 510 ? 19 : 16, ink, 650, "center");
    for (let z of [-42, 0, 42]) {
      shadow(-292, z, 65, 28);
      block(-292, z, 0, 64, 27, 9, "#b8ceed", "#7995bf", "#89a4ca");
      block(-292, z, 9, 64, 27, 3, "white", "#d1def3", "#acbfe3");
      for (let i = 0; i < 3; i++) disc(project([-312 + i * 8, z, 13]), 2.2, blue);
      line(
        [
          [-283, z, 13],
          [-267, z, 13],
        ],
        steel,
        2,
      );
    }
    [x, y] = project([-292, 72, 1]);
    name("Callers", x, y + 17, canvas.clientWidth < 510 ? 19 : 16, ink, 650, "center");
  }
  function cable(v, color, broken = false) {
    const points = v.map(project);
    path(points, "#cbd9ed", 7);
    path(points, "#fff", 5);
    path(points, color, 2.6, broken ? [5, 6] : []);
    return points;
  }
  function draw(f) {
    pen = base;
    setup();
    pen.clearRect(0, 0, 780, 398);
    pen.lineCap = pen.lineJoin = "round";
    pen.save();
    for (let i = -510; i < 510; i += 34) {
      line(
        [
          [i, -500, 0],
          [i, 500, 0],
        ],
        "#4875a117",
        1,
      );
      line(
        [
          [-560, i, 0],
          [560, i, 0],
        ],
        "#4875a117",
        1,
      );
    }
    const glow = pen.createRadialGradient(390, 200, 45, 390, 200, 402);
    glow.addColorStop(0, "#fff");
    glow.addColorStop(1, "#fff0");
    pen.globalCompositeOperation = "destination-in";
    pen.fillStyle = glow;
    pen.fillRect(0, 0, 780, 398);
    pen.restore();
    paths = [];
    hits = [];
    const zz = f.size === 1 ? [0] : [-171, 0, 171];
    for (const z of [-42, 0, 42])
      cable(
        [
          [-275, z, 2],
          [-230, z, 2],
          [-196, 0, 2],
          [-120, 0, 2],
        ],
        blue,
      );
    incoming = [
      [-268, 0, 2],
      [-137, 0, 2],
    ].map(project);
    for (const [i, z] of zz.entries()) {
      const status = i ? "Ready" : f.status,
        color = colors[status];
      const muted = f.focus && f.focus !== i + 1;
      let pathline = [
        [-90, z * 0.15, 3],
        [-22, z * 0.15, 3],
        [23, z, 3],
        [93, z, 3],
      ];
      if (!z)
        pathline = [
          [-90, 0, 3],
          [93, 0, 3],
        ];
      const disabled = !i && f.status !== "Ready" && f.status !== "Slow";
      paths.push(cable(pathline, muted ? "#8b9eb5" : color, disabled));
      if (disabled) {
        const [x, y] = project([43, z, 3]);
        disc([x, y], 10, color);
        path(
          [
            [x - 4, y],
            [x + 4, y],
          ],
          "white",
          2.5,
        );
      }
    }
    router();
    zz.forEach((z, i) => {
      const status = i ? "Ready" : f.status;
      pen.save();
      if (f.focus && f.focus !== i + 1) pen.globalAlpha = 0.61;
      rack(
        130,
        z,
        i + 1,
        status,
        f.focus === i + 1 || hover === i + 1,
        status === "Slow" ? "#ffc56e" : status === "Frozen" ? "#c8bbff" : "#70ffe5",
      );
      pen.restore();
    });
  }
  function packet(points, fraction, color) {
    const d = points.slice(1).map(([x, y], i) => Math.hypot(x - points[i][0], y - points[i][1]));
    let remain = d.reduce((a, b) => a + b, 0) * fraction;
    for (let i = 0; i < d.length; i++) {
      if (remain > d[i]) {
        remain -= d[i];
        continue;
      }
      const t = remain / d[i];
      const p = points[i].map((v, j) => v + (points[i + 1][j] - v) * t);
      disc(p, 7, color + "25");
      disc(p, 4.3, color);
      disc(p, 2, "white");
      break;
    }
  }
  function render(f) {
    frame = f;
    const ratio = Math.min(2, devicePixelRatio || 1);
    const w = Math.round(canvas.clientWidth * ratio);
    if (!w) return;
    const next = [
      w,
      canvas.clientWidth < 510,
      yaw,
      tilt,
      top,
      hover,
      f.size,
      f.focus,
      f.status,
    ].join("/");
    if (key !== next) {
      if (cache.width !== w) {
        cache.width = canvas.width = w;
        cache.height = canvas.height = Math.round((w * 398) / 780);
        screen.setTransform(w / 780, 0, 0, w / 780, 0, 0);
        base.setTransform(w / 780, 0, 0, w / 780, 0, 0);
      }
      key = next;
      draw(f);
    }
    pen = screen;
    pen.clearRect(0, 0, 780, 398);
    pen.drawImage(cache, 0, 0, 780, 398);
    if (f.time > 0) packet(incoming, (f.time % 700) / 700, blue);
    for (const [i, { lx, ly, color, status, num }] of hits.entries()) {
      const count = f.counts[i];
      if (count && ["Ready", "Slow"].includes(status) && (!f.focus || f.focus === num)) {
        const duration = status === "Slow" ? 1450 : 640;
        packet(paths[i], (f.time / duration + 0.23 * i) % 1, color);
        if (count > 18) packet(paths[i], (f.time / duration + 0.23 * i + 0.5) % 1, color);
      }
      const compact = canvas.clientWidth < 510;
      const badge = compact && status === "Restarting" ? "Offline" : status;
      name("R" + num + "  " + badge, lx, ly, compact ? 21 : 17, color, 680);
      name(
        count + (count === 1 ? " reply" : " replies"),
        lx,
        ly + (compact ? 26 : 21),
        compact ? 19 : 15,
        ink,
        500,
      );
    }
  }
  const move = (a, t) => {
    yaw = limit(a, -30, 22);
    tilt = limit(t, 28, 57);
    if (frame) render(frame);
  };
  function over(e) {
    const r = canvas.getBoundingClientRect(),
      x = ((e.clientX - r.left) * 780) / r.width,
      y = ((e.clientY - r.top) * 398) / r.height;
    return (
      hits.find(
        (h) =>
          Math.hypot((h.cx - x) / 63, (h.cy - y) / 51) < 1 ||
          (x > h.lx - 8 && x < h.lx + 123 && y > h.ly - 23 && y < h.ly + 30),
      )?.num || 0
    );
  }
  canvas.onpointerdown = (e) => {
    if (e.button || pressed) return;
    pressed = { id: e.pointerId, x: e.clientX, y: e.clientY, a: yaw, t: tilt };
    canvas.setPointerCapture(e.pointerId);
  };
  canvas.onpointermove = (e) => {
    if (!frame) return;
    if (pressed && pressed.id === e.pointerId) {
      const dx = e.clientX - pressed.x,
        dy = e.clientY - pressed.y;
      if (Math.hypot(dx, dy) > 5) pressed.drag = true;
      if (pressed.drag && !top) move(pressed.a + dx * 0.22, pressed.t - dy * 0.2);
    } else {
      const n = over(e);
      if (hover !== n) {
        hover = n;
        canvas.style.cursor = n ? "pointer" : top ? "default" : "grab";
        render(frame);
      }
    }
  };
  canvas.onpointerup = (e) => {
    if (pressed?.id !== e.pointerId) return;
    const n = over(e);
    if (!pressed.drag && n) inspect(n);
    pressed = null;
  };
  canvas.onpointercancel = canvas.onlostpointercapture = () => (pressed = null);
  canvas.onpointerleave = () => {
    if (hover) {
      hover = 0;
      render(frame);
    }
  };
  canvas.onkeydown = (e) => {
    if (/^[1-3]$/.test(e.key) && Number(e.key) <= frame.size) inspect(Number(e.key));
    const deltas = {
      ArrowLeft: [-4, 0],
      ArrowRight: [4, 0],
      ArrowUp: [0, 4],
      ArrowDown: [0, -4],
      Home: [-17 - yaw, 36 - tilt],
    }[e.key];
    if (!top && deltas) {
      e.preventDefault();
      move(yaw + deltas[0], tilt + deltas[1]);
    }
  };
  new ResizeObserver(() => {
    if (frame) render(frame);
  }).observe(canvas);
  return {
    render,
    view(value) {
      top = value;
      canvas.style.cursor = top ? "default" : "grab";
      move(-17, 36);
    },
  };
}
