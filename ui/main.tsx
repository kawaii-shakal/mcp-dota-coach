import { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import * as charts from "echarts/core";
import { LineChart } from "echarts/charts";
import { TooltipComponent, GridComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import "./style.css";

charts.use([LineChart, TooltipComponent, GridComponent, CanvasRenderer]);
type Row = {
  start: number;
  end: number;
  rate: number;
  before: number;
  after: number;
  median: number | null;
  n: number | null;
  target: number | null;
  difference: number | null;
  deficit: number | null;
};
type Snapshot = {
  source: string;
  hero: string;
  clock: number;
  playing: boolean;
  status: string;
  hits: number | null;
  current: Row | null;
  chart: Row[];
  age: number | null;
  complete: boolean;
};
const clock = (n: number) =>
  (n < 0 ? "−" : "") +
  [Math.floor(Math.abs(n) / 60), Math.abs(n) % 60]
    .map((x) => String(x).padStart(2, "0"))
    .join(":");
const labels: Record<string, string> = {
  below: "Темп снизился",
  on_target: "В пределах цели",
  recovered: "Темп восстановился",
  stale: "Нет свежих данных",
  insufficient_data: "Мало данных",
  insufficient_baseline: "Нет базы сравнения",
};

function Graph({ data, end }: { data: Row[]; end: number }) {
  const el = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const c = charts.init(el.current!);
    const observer = new ResizeObserver(() => c.resize());
    observer.observe(el.current!);
    return () => {
      observer.disconnect();
      c.dispose();
    };
  }, []);
  useEffect(() => {
    const series = (key: "rate" | "median") =>
      data.flatMap((r, i) => [
        ...(i && r.end - data[i - 1].end > 30 ? [[r.end - 1, null]] : []),
        [r.end, r[key]],
      ]);
    charts.getInstanceByDom(el.current!)!.setOption({
      grid: { left: 30, right: 26, bottom: 34, top: 18 },
      tooltip: {
        trigger: "axis",
        backgroundColor: "#18242b",
        textStyle: { color: "white" },
        borderWidth: 0,
      },
      xAxis: {
        type: "value",
        min: Math.max(0, end - 600),
        max: Math.max(end, 600),
        interval: 120,
        axisLabel: { formatter: clock, color: "#91a1ae", margin: 14 },
        axisPointer: {
          label: { formatter: (v: { value: number }) => clock(v.value) },
        },
        axisLine: { show: false },
        axisTick: { show: false },
        splitLine: { show: false },
      },
      yAxis: {
        type: "value",
        min: 0,
        max: (v: { max: number }) => Math.max(10, Math.ceil(v.max)),
        axisLabel: { color: "#91a1ae" },
        splitLine: { lineStyle: { color: "#263139", type: "dashed" } },
      },
      series: [
        {
          type: "line",
          name: "Медиана",
          symbol: "none",
          data: series("median"),
          color: "#eab67a",
          lineStyle: { type: "dashed", width: 2 },
        },
        {
          type: "line",
          name: "Ваш темп",
          showSymbol: false,
          data: series("rate"),
          color: "#46e4bc",
          lineStyle: { width: 3 },
          areaStyle: {
            color: new charts.graphic.LinearGradient(0, 0, 0, 1, [
              { offset: 0, color: "#26d9aa55" },
              { offset: 1, color: "#26d9aa00" },
            ]),
          },
        },
      ],
    });
  }, [data, end]);
  return <div ref={el} className="graph" />;
}
function App() {
  const [s, set] = useState<Snapshot>();
  const [online, connect] = useState(false);
  const [copied, copy] = useState(false);
  const ws = useRef<WebSocket | null>(null);
  useEffect(() => {
    let closed = false,
      t: number;
    function start() {
      const w = (ws.current = new WebSocket("ws://" + location.host + "/ws"));
      w.onmessage = (e) => {
        set(JSON.parse(e.data));
        connect(true);
      };
      w.onclose = () => {
        connect(false);
        if (!closed) t = window.setTimeout(start, 1500);
      };
    }
    start();
    return () => {
      closed = true;
      clearTimeout(t);
      ws.current?.close();
    };
  }, []);
  const send = (x: string) => ws.current?.send(x);
  const demo = s?.source === "synthetic",
    r = s?.current;
  const endpoint = location.origin + "/mcp";
  const stale = !online || s?.status === "stale";
  return (
    <>
      <header>
        <nav>
          <strong>
            <svg width="32" height="32" viewBox="0 0 32 32">
              <path fill="#56e4bc" d="M1 27 12 5h7L8 27zm11 0L23 5h7L19 27z" />
            </svg>
            FARMWATCH
          </strong>
          <span>DOTA 2 &nbsp; / &nbsp; COACH</span>
          <small className={stale ? "warn" : ""}>
            ● &nbsp;
            {!online
              ? "Переподключение"
              : demo
                ? "Синтетический матч"
                : s?.age != null
                  ? "Пакет " + s.age + " с назад"
                  : "Локальный сервер"}
          </small>
        </nav>
      </header>
      <main>
        {!s?.source ? (
          <article>
            <h2>{online ? "Ожидание матча" : "Подключение…"}</h2>Для начала
            анализа нужны данные игрока из Dota 2 GSI.
          </article>
        ) : (
          <>
            <section>
              <div className="portrait">
                <svg viewBox="0 0 80 80" width="70">
                  <path
                    fill="#f0603c"
                    d="M5 4 32 17 42 3 53 18 76 9 65 43 40 77 13 46Z"
                  />
                  <path
                    fill="#ffe3bd"
                    d="M13 16 34 27 40 45 48 27 68 19 58 51 40 70 21 49Z"
                  />
                  <path
                    fill="#301d22"
                    d="m14 29 20 10-2 7-12-7zm51 0L47 39l1 7 12-7zM29 52l12 5 10-6-11 14z"
                  />
                </svg>
              </div>
              <div>
                <small>
                  {demo
                    ? "ДЕМО • ПОВТОР"
                    : s.complete
                      ? "МАТЧ ЗАВЕРШЁН"
                      : "GSI • ИГРОК"}
                </small>
                <h1>{s.hero.replaceAll("_", " ")}</h1>
              </div>
              <b>{clock(s.clock)}</b>
            </section>
            <div className="stats">
              {[
                ["Добито крипов", s.hits],
                ["Темп за 3 мин", r?.rate, " LH/min"],
                ["Медиана", r?.median, " LH/min"],
                [
                  r?.median === 0 ? "Разница с медианой" : "Отставание",
                  !stale && r?.median === 0
                    ? "+" + r.difference + " LH"
                    : stale || r?.deficit == null
                      ? null
                      : Math.max(0, r.deficit) + "%",
                ],
              ].map(([name, v, u], i) => (
                <article key={i}>
                  {name}
                  <h2
                    className={
                      i === 3 && s.status === "below" && !stale
                        ? "warn"
                        : i === 1
                          ? "green"
                          : ""
                    }
                  >
                    {v ?? "—"}
                    <em>{u}</em>
                  </h2>
                </article>
              ))}
            </div>
            <div className="layout">
              <article>
                <h3>
                  Темп фарма <em>LH/min</em>
                </h3>
                <p>
                  <i /> Ваш темп　 <i className="dash" /> Медиана
                </p>
                <Graph data={s.chart} end={s.clock} />
              </article>
              <article>
                <small>{s.complete ? "ИТОГ МАТЧА" : "АНАЛИЗ ФАРМА"}</small>
                <h3
                  className={stale || s.status === "below" ? "warn" : "green"}
                >
                  {stale ? "⚠ Нет свежих данных" : labels[s.status]}
                </h3>
                {r && (
                  <>
                    <p>
                      {clock(r.start)} — {clock(r.end)}
                    </p>
                    <h3>
                      {r.before} → {r.after} <em>добиваний</em>
                    </h3>
                  </>
                )}
                <hr />
                {s.complete
                  ? "Матч завершён. Показаны данные на конец игры."
                  : stale
                    ? "Анализ приостановлен до обновления телеметрии."
                    : !r
                      ? "Нужны 3 минуты непрерывных данных."
                      : s.status === "below"
                        ? "Причина неизвестна. В следующем трёхминутном отрезке попробуйте добить " +
                          r.target +
                          " крипов."
                        : r.median === 0
                          ? "Медиана равна нулю. Разница показана в добиваниях."
                          : r.median != null
                            ? "Удерживайте темп на уровне медианы или выше."
                            : "Нужны 3 завершённых матча с этим героем."}
                <p>
                  {demo
                    ? "Синтетическая медиана • 3 мин"
                    : "Личная медиана • тот же герой • n = " + (r?.n ?? 0)}
                </p>
              </article>
            </div>
            {demo && (
              <article className="controls">
                <button disabled={!online} onClick={() => send("toggle")}>
                  {s.playing ? "Ⅱ　Пауза" : "▶　Старт"}
                </button>
                10×{" "}
                <input
                  aria-label="Время повтора"
                  type="range"
                  min="0"
                  max="1080"
                  step="10"
                  value={s.clock}
                  disabled={!online}
                  onChange={(e) => send(e.target.value)}
                />
                18:00{" "}
                {[
                  [720, "До спада"],
                  [900, "Спад"],
                  [1080, "Восстановление"],
                ].map(([t, label]) => (
                  <button
                    disabled={!online}
                    key={t}
                    onClick={() => send(String(t))}
                  >
                    {label}
                  </button>
                ))}
              </article>
            )}
          </>
        )}
        <footer>
          MCP <code>{endpoint}</code>
          <button
            onClick={async () => {
              await navigator.clipboard.writeText(endpoint);
              copy(true);
              setTimeout(() => copy(false), 2000);
            }}
          >
            {copied ? "Скопировано ✓" : "Копировать"}
          </button>
        </footer>
      </main>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
